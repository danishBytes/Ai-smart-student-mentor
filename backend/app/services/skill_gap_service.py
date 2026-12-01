"""Deterministic rules; no inferred mastery, history pooling, or ML."""
import re
from collections import defaultdict
from datetime import datetime, timedelta, timezone

from sqlalchemy import and_

from app.models import intelligence as m
from app.models.student_profile import StudentProfile
from app.schemas.intelligence import CareerRead
from app.schemas.skill_gaps import SkillGapReport, SkillGapRead, SampleRead
from app.services.assessment_service import evidence_level
from app.services import proficiency_service
from app.models.skill_practice import SkillPracticeEvidence

MAX_AGE_DAYS = 180


def career_key(value):
    """Catalog slug normalization: lower case, runs of spaces/underscores/hyphens become one hyphen."""
    key = re.sub(r'[\s_-]+', '-', (value or '').strip().lower())
    return key if re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', key) else None


def match_career(careers, target):
    """The active career whose slug or display name normalizes exactly to the target role.

    "Python Backend Developer" therefore maps to the career named so (slug backend-developer).
    There are no synonyms, substring or fuzzy matches: an unmatched role stays unmapped."""
    key = career_key(target)
    if key is None:
        return None
    return next((c for c in careers if c.slug == key), None) or next(
        (c for c in careers if career_key(c.name) == key), None)


def analyze(db, user_id, *, now=None):
    now = now or datetime.now(timezone.utc)
    profile = db.query(StudentProfile).filter_by(user_id=user_id).first()
    if profile is None:
        return SkillGapReport(status='missing_profile')
    target = profile.target_role
    report = SkillGapReport(status='missing_target_role', target_role=target)
    if not target or not target.strip():
        return report
    career = match_career(db.query(m.CareerRole).filter_by(is_active=True).all(), target)
    if career is None:
        report.status = 'unmapped_career'
        return report
    report.career = CareerRead.model_validate(career)
    requirements = db.query(m.CareerSkillRequirement, m.Skill).join(m.Skill).filter(
        m.CareerSkillRequirement.career_role_id == career.id, m.Skill.is_active.is_(True)
    ).order_by(m.Skill.slug, m.Skill.id).all()
    report.status = 'ready' if requirements else 'no_active_requirements'
    if not requirements:
        return report
    evaluated = evaluate_requirements(db, user_id, requirements, now=now)
    report.skills = evaluated.skills
    report.summary = evaluated.summary
    return report


def evaluate_requirements(db, user_id, requirements, *, now):
    """Shared evidence policy for explicit catalog requirements; never infer skills."""
    report = SkillGapReport(status='ready' if requirements else 'no_active_requirements')
    if not requirements:
        return report
    skill_ids = [skill.id for _, skill in requirements]

    # Include completed samples that emitted no evidence (Phase 4's <3 case).
    samples = defaultdict(dict)
    rows = db.query(m.AssessmentAttempt, m.AssessmentQuestion, m.AssessmentResponse).join(
        m.AssessmentQuestion, m.AssessmentQuestion.assessment_id == m.AssessmentAttempt.assessment_id
    ).outerjoin(m.AssessmentResponse, and_(
        m.AssessmentResponse.attempt_id == m.AssessmentAttempt.id,
        m.AssessmentResponse.question_id == m.AssessmentQuestion.id,
    )).filter(m.AssessmentAttempt.user_id == user_id,
              m.AssessmentAttempt.status == 'completed',
              m.AssessmentQuestion.skill_id.in_(skill_ids)).all()
    for attempt, question, response in rows:
        sample = samples[question.skill_id].setdefault(attempt.id, [attempt, [], None])
        sample[1].append((question, response))
    evidence_rows = db.query(m.StudentSkillEvidence, m.AssessmentAttempt).join(
        m.AssessmentAttempt, and_(m.AssessmentAttempt.id == m.StudentSkillEvidence.assessment_attempt_id,
                                 m.AssessmentAttempt.user_id == m.StudentSkillEvidence.user_id)
    ).filter(m.StudentSkillEvidence.user_id == user_id, m.AssessmentAttempt.user_id == user_id,
             m.StudentSkillEvidence.skill_id.in_(skill_ids)).all()
    for evidence, attempt in evidence_rows:
        samples[evidence.skill_id].setdefault(attempt.id, [attempt, [], None])[2] = evidence

    for requirement, skill in requirements:
        history = sorted(samples[skill.id].values(), key=lambda item: (
            item[0].completed_at or item[0].started_at, str(item[0].id)), reverse=True)
        details = []
        measured = None
        candidates = []
        for index, (attempt, questions, evidence) in enumerate(history):
            difficulty = attempt.difficulty_snapshot or attempt.assessment.difficulty
            valid = attempt.status == 'completed' and bool(questions) and all(
                response is not None and response.awarded_points == (question.points if response.is_correct else 0)
                and response.is_correct == (type(response.submitted_answer) is type(question.correct_answer)
                                           and response.submitted_answer == question.correct_answer)
                for question, response in questions
            )
            level = evidence_level(len(questions), sum(r.awarded_points for _, r in questions if r),
                                   sum(q.points for q, _ in questions), version=attempt.rubric_version, difficulty=difficulty)
            if not valid or (evidence and (evidence.measured_level != level or
                    evidence.recorded_at != attempt.completed_at or evidence.evidence_source != 'assessment'
                    or evidence.rubric_version != attempt.rubric_version)):
                disposition = 'invalid_provenance'
            elif len(questions) < 3:
                disposition = 'insufficient_questions'
            elif not evidence and not (attempt.rubric_version == 2 and difficulty == 'advanced'):
                disposition = 'missing_evidence'
            elif not now - timedelta(days=MAX_AGE_DAYS) <= attempt.completed_at <= now:
                disposition = 'stale'
            else:
                disposition = 'selected' if index == 0 else 'superseded'
            # Insufficient samples remain candidates so newer short tests cannot resurrect old mastery.
            if disposition not in ('invalid_provenance', 'missing_evidence', 'stale'):
                candidates.append(dict(id=attempt.id, assessment_id=attempt.assessment_id, at=attempt.completed_at,
                                       difficulty=difficulty, count=len(questions),
                                       score=sum(r.awarded_points for _, r in questions if r),
                                       maximum=sum(q.points for q, _ in questions)))
            elif disposition in ('invalid_provenance', 'missing_evidence') and attempt.completed_at:
                candidates.append(dict(id=attempt.id, assessment_id=attempt.assessment_id, at=attempt.completed_at,
                                       difficulty=difficulty, count=0, score=0, maximum=0))
            details.append(SampleRead(
                rubric_version=attempt.rubric_version, difficulty=difficulty, recomputed_level=level,
                attempt_id=attempt.id, assessment_id=attempt.assessment_id, completed_at=attempt.completed_at,
                evidence_id=evidence.id if evidence else None, recorded_at=evidence.recorded_at if evidence else None,
                evidence_source=evidence.evidence_source if evidence else None, question_count=len(questions),
                stored_level=evidence.measured_level if evidence else None, disposition=disposition,
            ))
        practical = db.query(SkillPracticeEvidence).filter_by(user_id=user_id, skill_id=skill.id).all()
        measured, explanation, selected, approved = proficiency_service.calculate(candidates, practical, now=now)
        for detail in details:
            if detail.disposition in ('selected', 'superseded'):
                detail.disposition = 'selected' if detail.attempt_id in selected else 'superseded'
        evidence_status = 'available' if measured is not None else ('insufficient_evidence' if history else 'no_assessment_evidence')
        gap = max(requirement.required_level - measured, 0) if measured is not None else None
        status = ('skill_gap' if gap else 'requirement_met') if measured is not None else evidence_status
        report.skills.append(SkillGapRead(
            proficiency_explanation=explanation,
            practical_evidence=[dict(id=str(p.id), source=p.source, difficulty=p.difficulty,
                                     reviewed_at=p.reviewed_at.isoformat(), rubric_version=p.rubric_version) for p in approved],
            skill_id=skill.id, skill_slug=skill.slug, skill_name=skill.name,
            required_level=requirement.required_level, importance_weight=requirement.importance_weight,
            measured_level=measured, gap=gap, status=status, evidence_status=evidence_status,
            priority_score=gap * requirement.importance_weight if gap is not None else None, evidence=details,
        ))
        setattr(report.summary, status, getattr(report.summary, status) + 1)
    report.summary.total_skills = len(report.skills)
    ranked = sorted((s for s in report.skills if s.status == 'skill_gap'),
                    key=lambda s: (-s.priority_score, s.skill_slug, str(s.skill_id)))
    for rank, skill in enumerate(ranked, 1):
        skill.priority_rank = rank
    return report
