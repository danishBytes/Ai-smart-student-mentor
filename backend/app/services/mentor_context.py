"""Authenticated student's own record and application-computed results for the Mentor.

Every value comes from the database or from the existing deterministic services
(skill gaps, career recommendations, resource recommendations, learning roadmap); this
module calculates nothing new. Everything is scoped by the authenticated user's id; no
caller-supplied ids are accepted. Missing information is reported as unknown, never guessed.

Free-form text (bio, learning goal, assessment answers) is deliberately not sent to the
model provider.
"""
from app.models import intelligence as m
from app.models.learning_progress import LearningRoadmap
from app.models.student_profile import StudentProfile
from app.services import academic_service, career_recommendation_service, consent_service, learning_resource_service, skill_gap_service
from app.services.learning_progress_service import render

PROFILE_FIELDS = (
    ('learner_type', 'Learner category'), ('grade_level', 'School class or grade'),
    ('subjects', 'Subjects (self-reported)'), ('learning_interests', 'Interests (self-reported)'),
    ('education_level', 'Education level'), ('field_of_study', 'Field of study'),
    ('current_year', 'Current year of study'), ('experience_level', 'Self-reported experience level'),
    ('target_role', 'Target career'), ('weekly_learning_hours', 'Weekly learning hours'),
    ('preferred_learning_style', 'Preferred learning style'),
)
# The assessment rubric records provisional levels 0-2 (assessment_service.evidence_level),
# compared against catalog targets on a 0-5 scale.
GAP_STATUS = {
    'missing_profile': 'The student has not completed their profile, so no skill-gap analysis exists.',
    'missing_target_role': 'The student has not set a target career, so no skill-gap analysis exists.',
    'unmapped_career': 'The target career does not match a career in the Trialshopy catalog, so no skill-gap analysis exists.',
    'no_active_requirements': 'The target career has no skill requirements in the catalog yet.',
}


LEARNER_LABELS = {'college': 'college or university student', 'school': 'school student', 'self': 'independent learner'}


def fact_value(profile, field):
    value = getattr(profile, field)
    if field == 'learner_type':
        return LEARNER_LABELS.get(value)
    if isinstance(value, list):
        return ', '.join(value) or None
    return value


def profile_facts(db, user_id):
    profile = db.query(StudentProfile).filter_by(user_id=user_id).first()
    if profile is None:
        return None, {}
    return profile, {label: fact_value(profile, field) for field, label in PROFILE_FIELDS}


def audience(db, user_id):
    """Teaching register for the reply, from the learner category and age range only."""
    profile = db.query(StudentProfile).filter_by(user_id=user_id).first()
    if profile is None:
        return None, None
    young = profile.age_band in ('under_13', '13_15') or (profile.learner_type == 'school' and profile.age_band != '18_plus')
    if young:
        grade = f' in {profile.grade_level}' if profile.grade_level else ''
        text = (f'AUDIENCE: a school student{grade}. Use short sentences, everyday words and friendly examples from '
                'school and home life. Define every technical word. Keep content age-appropriate, never ask for '
                'personal details such as address, phone number or photos, and do not push career decisions.')
    elif profile.learner_type == 'self':
        text = ('AUDIENCE: an independent learner with no assumed academic background. Do not assume knowledge from '
                'a degree; connect ideas to practical goals.')
    elif profile.learner_type == 'college':
        text = 'AUDIENCE: a college or university student. Academic terminology is fine when it is explained.'
    else:
        text = None
    return text, profile.preferred_language


def completed_assessments(db, user_id, limit=5):
    rows = db.query(m.AssessmentAttempt, m.Assessment).join(m.Assessment).filter(
        m.AssessmentAttempt.user_id == user_id, m.AssessmentAttempt.status == 'completed',
    ).order_by(m.AssessmentAttempt.completed_at.desc(), m.AssessmentAttempt.id).limit(limit).all()
    return [{'assessment': a.title, 'score': attempt.score, 'max_score': attempt.max_score,
             'completed_on': attempt.completed_at.date().isoformat()} for attempt, a in rows]


def active_roadmap(db, user_id):
    """Read-only view of the active roadmap. Regeneration stays with the progress API."""
    row = db.query(LearningRoadmap).filter_by(user_id=user_id, is_active=True).first()
    return render(db, row) if row else None


def build(db, user_id, depth='full'):
    """Return (prompt_facts, stored_context) for a depth of:

    none    nothing (out-of-scope questions)
    level   self-reported experience level only (general, greeting and catalog questions:
            pitch the explanation without inviting over-personalisation)
    basic   profile only
    skills  profile, assessed skill levels and completed assessments (general career questions,
            which may concern a career other than the student's target)
    full    everything, including the target-career gap analysis, matches, resources and roadmap

    prompt_facts is the compact, labelled view the model sees. stored_context keeps the
    existing full deterministic reports returned to the client with each answer.
    """
    if depth == 'none':
        return None, {}
    profile, facts = profile_facts(db, user_id)
    if depth == 'level':
        level = facts.get('Self-reported experience level')
        return ({'profile': {'Self-reported experience level': level}} if level else
                {'profile': {}, 'unknown': ['experience level']}), {'target_role': facts.get('Target career')}
    prompt = {'profile_status': 'missing' if profile is None else (profile.onboarding_status or 'unknown'),
              'profile': {k: v for k, v in facts.items() if v not in (None, '')},
              'unknown': [k for k, v in facts.items() if v in (None, '')] if profile else ['entire profile']}
    if depth == 'basic':
        return prompt, {'target_role': facts.get('Target career')}

    careers = career_recommendation_service.recommend(db, user_id)
    prompt['completed_assessments'] = completed_assessments(db, user_id)
    # Skills with usable measured evidence across every catalog career (deduplicated).
    assessed = {}
    for rec in careers.recommendations:
        for skill in (*rec.skills_meeting_requirements, *rec.skills_with_gaps):
            assessed[skill.skill_name] = skill.measured_level
    prompt['assessed_skill_levels'] = (
        {name: f'{level} of 5 (provisional, from an introductory assessment)' for name, level in sorted(assessed.items())}
        or 'none: no current assessment evidence, so proficiency is unknown (not zero)')
    if depth != 'full':
        return prompt, {'target_role': facts.get('Target career'),
                        'career_recommendations': careers.model_dump(mode='json')}

    gaps = skill_gap_service.analyze(db, user_id)
    resources = learning_resource_service.recommend(db, user_id)
    roadmap = active_roadmap(db, user_id)
    stored = {'target_role': gaps.target_role, 'skill_gaps': gaps.model_dump(mode='json'),
              'career_recommendations': careers.model_dump(mode='json'),
              'learning_resources': resources.model_dump(mode='json')}

    if gaps.status == 'ready':
        prompt['skill_gap_analysis'] = {
            'career': gaps.career.name if gaps.career else gaps.target_role,
            'summary': gaps.summary.model_dump(mode='json'),
            'skills': [{
                'skill': s.skill_name, 'required_level': s.required_level, 'measured_level': s.measured_level,
                'gap': s.gap, 'status': s.status, 'priority_rank': s.priority_rank,
            } for s in sorted(gaps.skills, key=lambda s: (s.priority_rank or 99, s.skill_name))],
            'notes': ['Levels are on a 0-5 scale; measured levels come from introductory assessments.',
                      'measured_level null means no usable evidence: proficiency unknown, not zero.'],
        }
    else:
        prompt['skill_gap_analysis'] = GAP_STATUS.get(gaps.status, gaps.status)

    ranked = [r for r in careers.recommendations if r.match_score is not None][:3]
    prompt['career_matches'] = [{
        'career': r.career_name, 'match_score_out_of_100': round(float(r.match_score), 1),
        'evidence_confidence': r.confidence, 'next_actions': r.recommended_next_actions[:3],
    } for r in ranked] or f'unavailable ({careers.status})'

    prompt['recommended_resources'] = [{
        'title': r.resource.title, 'url': r.resource.url, 'type': r.resource.resource_type,
        'difficulty': r.resource.difficulty, 'skills': [s.skill_name for s in r.skill_coverage],
        'estimated_weeks': r.estimated_weeks,
    } for r in resources.recommendations[:3]] or f'none ({resources.status})'

    # Institution academic records only with the student's explicit, current consent.
    if consent_service.granted(db, user_id, 'academic_records'):
        prompt['academic_records'] = (academic_service.mentor_facts(db, user_id)
                                      or 'No academic records are available for this student.')
        stored['academic_records'] = 'included'
    else:
        prompt['academic_records'] = 'Not available: the student has not allowed academic records to be used.'

    if roadmap:
        open_steps = [ms for ms in roadmap['milestones'] if ms['status'] != 'completed']
        prompt['learning_roadmap'] = {
            'title': roadmap['title'], 'status': roadmap['status'],
            'completed_milestones': sum(ms['status'] == 'completed' for ms in roadmap['milestones']),
            'total_milestones': len(roadmap['milestones']),
            'next_milestones': [{'title': ms['title'], 'kind': ms['kind'], 'status': ms['status'],
                                 'resources': [r['title'] for r in ms['resources']],
                                 'resource_progress_percent': [r['progress']['percent'] for r in ms['resources']]}
                                for ms in open_steps[:3]],
        }
    else:
        prompt['learning_roadmap'] = 'The student has not generated a learning roadmap yet.'
    return prompt, stored


def allowed_urls(prompt_facts):
    """URLs that come from the student's own application data and may appear in answers."""
    if not prompt_facts or not isinstance(prompt_facts.get('recommended_resources'), list):
        return set()
    return {r['url'] for r in prompt_facts['recommended_resources'] if r.get('url')}
