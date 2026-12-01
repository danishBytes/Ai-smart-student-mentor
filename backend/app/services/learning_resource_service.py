"""Explainable catalog rules, not a trained model or a learning schedule."""
from decimal import Decimal
from math import ceil
from pydantic import ValidationError
from app.models.learning_resource import LearningResource, ResourceSkill
from app.models.student_profile import StudentProfile
from app.schemas.learning_resources import LearningResourceReport, ResourceRead, ResourceRecommendation
from app.services.skill_gap_service import analyze

D = Decimal
STYLE_TYPES = {
    'video': {'video'}, 'reading': {'article', 'book', 'documentation'},
    'hands-on': {'exercise', 'project'}, 'course': {'course'},
}


def recommend(db, user_id, *, now=None):
    context = analyze(db, user_id, now=now)
    report = LearningResourceReport(status=context.status, skill_gap_context=context)
    if context.status != 'ready':
        return report
    profile = db.query(StudentProfile).filter_by(user_id=user_id).one()
    hours = profile.weekly_learning_hours
    report.weekly_learning_hours = hours
    report.preferred_learning_style = profile.preferred_learning_style
    style = (profile.preferred_learning_style or '').strip().lower()
    preferences = STYLE_TYPES.get(style, set())
    report.guidance = [f'Assess or reassess {s.skill_name}; unknown proficiency is not beginner proficiency.'
                       for s in context.skills if s.measured_level is None]
    if not preferences:
        report.guidance.append('No recognized explicit format preference; preference factor is neutral.')
    if hours is None or hours < 0 or hours > 168:
        hours = None
        report.guidance.append('Weekly learning budget is unknown; effort in weeks is unavailable.')
    resources = db.query(LearningResource).filter_by(is_active=True).all()
    if not resources:
        report.status = 'empty_resource_catalog'
        return report
    gaps = {s.skill_id: s for s in context.skills if s.gap is not None and s.gap > 0}
    if not gaps:
        report.status = 'missing_evidence' if all(s.measured_level is None for s in context.skills) else 'no_measured_gaps'
        return report
    if hours == 0:
        report.status = 'no_available_time'
        report.guidance.append('Set a positive weekly budget when ready to begin learning.')
        return report
    links = {}
    for link in db.query(ResourceSkill).filter(ResourceSkill.skill_id.in_(gaps)).all():
        links.setdefault(link.resource_id, set()).add(link.skill_id)
    for resource in resources:
        try:
            validated = ResourceRead.model_validate(resource)
        except ValidationError:
            report.excluded_invalid_resources += 1
            continue
        skills = sorted((gaps[sid] for sid in links.get(resource.id, [])), key=lambda s: (s.skill_slug, str(s.skill_id)))
        if not skills:
            continue
        points = sum((D(s.gap) * s.importance_weight for s in skills), D(0))
        tier = {'beginner': 0, 'intermediate': 1, 'advanced': 2}[resource.difficulty]
        # Bands describe measured entry proficiency, never inferred proficiency.
        fit = sum((D(s.gap) * s.importance_weight / (1 + abs(tier - min(s.measured_level // 2, 2)))
                   for s in skills), D(0)) / points
        time_fit = min(D(1), D(hours * 60) / resource.estimated_duration_minutes) if hours else D(1)
        preference_fit = D('1.1') if resource.resource_type in preferences else D(1)
        weeks = ceil(D(resource.estimated_duration_minutes) / (hours * 60)) if hours else None
        report.recommendations.append(ResourceRecommendation(
            resource=validated, score=points * fit * time_fit * preference_fit,
            gap_points=points, difficulty_fit=fit, time_fit=time_fit, preference_fit=preference_fit,
            estimated_weeks=weeks, skill_coverage=skills,
            explanations=[
                *[f'{s.skill_name}: measured {s.measured_level}/5, required {s.required_level}/5, gap {s.gap}, importance {s.importance_weight}.' for s in skills],
                f'Weighted gap points {points}; measured-proficiency difficulty fit {fit:.4f}.',
                f'Estimated effort {resource.estimated_duration_minutes} minutes; weekly-budget factor {time_fit:.4f}.',
                f'Explicit format preference factor {preference_fit}.',
                'Weeks assume the entire weekly budget is spent on this resource alone; estimates are not a combined schedule.',
            ],
        ))
    report.recommendations.sort(key=lambda r: (-r.score, r.resource.title.casefold(), str(r.resource.id)))
    for rank, item in enumerate(report.recommendations, 1):
        item.rank = rank
    report.status = 'ready' if report.recommendations else 'no_matching_resources'
    return report
