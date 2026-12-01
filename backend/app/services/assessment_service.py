"""Trusted assessment execution. All writes commit once or roll back together."""
from collections import defaultdict
from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError

from app.models import intelligence as m
from app.schemas import intelligence as s


def questions_for(db, assessment_id):
    return db.query(m.AssessmentQuestion).filter_by(assessment_id=assessment_id).order_by(
        m.AssessmentQuestion.created_at, m.AssessmentQuestion.id
    ).all()


def validate_questions(questions):
    if not questions:
        raise HTTPException(409, 'Assessment has no questions')
    for question in questions:
        if question.question_type not in ('single_choice', 'true_false'):
            raise HTTPException(409, 'Assessment contains an unsupported question type')
        # Also reject malformed trusted content without disclosing the answer key.
        try:
            s.QuestionWrite.model_validate(question)
        except ValueError:
            raise HTTPException(409, 'Assessment contains an invalid question') from None


def owned_attempt(db, attempt_id, user_id, *, lock=False):
    query = db.query(m.AssessmentAttempt).filter_by(id=attempt_id, user_id=user_id)
    if lock:
        # Refresh even if authentication or other code has populated the identity map.
        query = query.populate_existing().with_for_update()
    attempt = query.first()
    if attempt is None:
        raise HTTPException(404, 'Record not found')
    return attempt


def execution(db, attempt):
    draft = db.get(m.AssessmentDraft, attempt.id)
    return s.AttemptExecution(
        **s.AttemptDetail.model_validate(attempt).model_dump(),
        questions=[s.QuestionPublic.model_validate(q) for q in questions_for(db, attempt.assessment_id)],
        draft_answers=draft.answers if draft else [],
        draft_revision=draft.revision if draft else 0,
    )


def result(db, attempt):
    if attempt.status != 'completed':
        raise HTTPException(409, 'Attempt is not completed')
    evidence = db.query(m.StudentSkillEvidence).filter_by(assessment_attempt_id=attempt.id).order_by(m.StudentSkillEvidence.skill_id).all()
    questions = questions_for(db, attempt.assessment_id)
    skill_ids = {q.skill_id for q in questions} | {e.skill_id for e in evidence}
    names = {skill.id: skill.name for skill in db.query(m.Skill).filter(m.Skill.id.in_(skill_ids))} if skill_ids else {}
    responses = {r.question_id: r for r in attempt.responses}
    # Answers and explanations are revealed only after submission, so the student learns from
    # each question; unanswered questions are shown as incorrect with no submitted answer.
    review = [s.QuestionReview(
        question_id=q.id, question_text=q.question_text, question_type=q.question_type, options=q.options,
        skill_name=names.get(q.skill_id, 'Skill'),
        submitted_answer=responses[q.id].submitted_answer if q.id in responses else None,
        correct_answer=q.correct_answer, is_correct=bool(q.id in responses and responses[q.id].is_correct),
        explanation=q.explanation) for q in questions]
    return s.AttemptResult(
        **s.AttemptDetail.model_validate(attempt).model_dump(),
        evidence=[s.EvidenceRead.model_validate(item) for item in evidence],
        skill_names=names, review=review,
    )


def start(db, assessment_id, user_id):
    try:
        # Same parent lock as Phase 3 question editors: question set becomes immutable.
        assessment = db.query(m.Assessment).filter_by(id=assessment_id).populate_existing().with_for_update().first()
        if assessment is None or not assessment.is_active:
            raise HTTPException(404, 'Active assessment not found')
        questions = questions_for(db, assessment_id)
        validate_questions(questions)
        attempt = m.AssessmentAttempt(user_id=user_id, assessment_id=assessment_id,
                                      rubric_version=2, difficulty_snapshot=assessment.difficulty,
                                      max_score=sum(q.points for q in questions))
        db.add(attempt)
        db.flush()
        output = execution(db, attempt)
        db.commit()
        return output
    except Exception:
        db.rollback()
        raise


def evidence_level(count, score, maximum, *, version=1, difficulty='beginner'):
    """Conservative, provisional rubric; missing evidence is not level zero."""
    if count < 3 or maximum <= 0:
        return None
    if score * 100 < maximum * 40:
        return 0
    if version == 2:
        if difficulty not in ('beginner', 'intermediate'):
            return None  # Advanced evidence supports levels 3-5; it cannot replace foundations.
        threshold = 70 if difficulty == 'intermediate' else 80
        return 2 if count >= 5 and score * 100 >= maximum * threshold else 1
    if score * 100 < maximum * 80:
        return 1
    return 2


def save_draft(db, attempt_id, user_id, payload):
    try:
        attempt = owned_attempt(db, attempt_id, user_id, lock=True)
        if attempt.status != 'in_progress':
            raise HTTPException(409, 'Attempt is already closed')
        draft = db.get(m.AssessmentDraft, attempt.id, populate_existing=True)
        if payload.revision != (draft.revision if draft else 0):
            raise HTTPException(409, 'Draft changed in another session. Reload before saving again.')
        questions = {q.id: q for q in questions_for(db, attempt.assessment_id)}
        seen = set()
        for answer in payload.answers:
            question = questions.get(answer.question_id)
            if question is None or answer.question_id in seen:
                raise HTTPException(422, 'Draft contains unknown or duplicate question IDs')
            seen.add(answer.question_id)
            value = answer.submitted_answer
            valid = (type(value) is bool if question.question_type == 'true_false' else
                     type(value) is str and value in question.options)
            if not valid:
                raise HTTPException(422, 'Answer does not match the question type or options')
        if draft is None:
            draft = m.AssessmentDraft(attempt_id=attempt.id, revision=0)
            db.add(draft)
        draft.answers = [answer.model_dump(mode='json') for answer in payload.answers]
        draft.revision += 1
        db.flush()
        output = execution(db, attempt)
        db.commit()
        return output
    except Exception:
        db.rollback()
        raise


def submit(db, attempt_id, user_id, payload):
    try:
        attempt = owned_attempt(db, attempt_id, user_id, lock=True)
        if attempt.status != 'in_progress':
            raise HTTPException(409, 'Attempt is already closed')
        questions = questions_for(db, attempt.assessment_id)
        validate_questions(questions)
        answers = {answer.question_id: answer.submitted_answer for answer in payload.answers}
        if len(answers) != len(payload.answers):
            raise HTTPException(422, 'Duplicate question IDs')
        if set(answers) != {q.id for q in questions}:
            raise HTTPException(422, 'Submit exactly one answer for every assessment question')

        responses = []
        skills = defaultdict(lambda: [0, 0, 0])
        for question in questions:
            answer = answers[question.id]
            if question.question_type == 'single_choice':
                valid = type(answer) is str and answer in question.options
            else:
                valid = type(answer) is bool
            if not valid:
                raise HTTPException(422, 'Answer does not match the question type or options')
            correct = type(answer) is type(question.correct_answer) and answer == question.correct_answer
            points = question.points if correct else 0
            responses.append(m.AssessmentResponse(
                attempt_id=attempt.id, assessment_id=attempt.assessment_id, question_id=question.id,
                submitted_answer=answer, awarded_points=points, is_correct=correct,
            ))
            stats = skills[question.skill_id]
            stats[0] += 1
            stats[1] += points
            stats[2] += question.points

        completed_at = datetime.now(timezone.utc)
        attempt.score = sum(response.awarded_points for response in responses)
        attempt.max_score = sum(q.points for q in questions)
        attempt.status = 'completed'
        attempt.completed_at = completed_at
        db.query(m.AssessmentDraft).filter_by(attempt_id=attempt.id).delete()
        db.add_all(responses)
        for skill_id, stats in skills.items():
            level = evidence_level(*stats, version=attempt.rubric_version,
                                   difficulty=attempt.difficulty_snapshot or attempt.assessment.difficulty)
            if level is not None:
                db.add(m.StudentSkillEvidence(
                    user_id=user_id, skill_id=skill_id, assessment_attempt_id=attempt.id,
                    measured_level=level, evidence_source='assessment', recorded_at=completed_at,
                    rubric_version=attempt.rubric_version,
                ))
        db.flush()
        db.expire(attempt, ['responses'])
        output = result(db, attempt)
        db.commit()
        return output
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, 'Assessment submission conflicts with stored records') from None
    except Exception:
        db.rollback()
        raise
