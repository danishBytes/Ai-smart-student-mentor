"""Versioned content-based rules over catalog relationships and measured evidence."""
import re
from datetime import datetime, timezone
from decimal import Decimal

from app.models import intelligence as m
from app.models.student_profile import StudentProfile
from app.schemas.career_recommendations import (
    CareerRecommendation, CareerRecommendationReport, ScoreComponents,
)
from app.services.skill_gap_service import evaluate_requirements, match_career, MAX_AGE_DAYS

ZERO = Decimal(0)
ONE = Decimal(1)


def exact_key(value):
    key = re.sub(r'[\s_-]+', '-', (value or '').strip().lower())
    return key if re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', key) else None


def recommend(db, user_id, *, now=None):
    now = now or datetime.now(timezone.utc)
    profile = db.query(StudentProfile).filter_by(user_id=user_id).first()
    if profile is None:
        return CareerRecommendationReport(status='missing_profile')
    careers = db.query(m.CareerRole).filter_by(is_active=True).order_by(m.CareerRole.slug, m.CareerRole.id).all()
    report = CareerRecommendationReport(
        status='ready' if careers else 'empty_career_catalog', target_role=profile.target_role,
        education_level=profile.education_level, field_of_study=profile.field_of_study,
        evidence_max_age_days=MAX_AGE_DAYS,
        context_explanation=[
            'Education informs study guidance only: the catalog has no education eligibility requirements.',
            'Education and experience do not establish skill proficiency or restrict career eligibility.',
            'Field context uses only exact normalized field-to-required-skill-category matches; no fuzzy or substring matching.',
            'All active careers are exploration candidates; missing evidence does not establish unsuitability.',
        ],
    )
    matched = match_career(careers, profile.target_role)
    secondary_name = (profile.target_roles or [None])[0]
    secondary = match_career(careers, secondary_name)
    report.secondary_target_role = secondary_name
    target, field = (matched.slug if matched else None), exact_key(profile.field_of_study)
    if matched is None:
        report.context_explanation.append('Target role is absent or does not exactly map to an active career; no preference bonus applied.')
    rows = db.query(m.CareerSkillRequirement, m.Skill).join(m.Skill).join(
        m.CareerRole, m.CareerRole.id == m.CareerSkillRequirement.career_role_id,
    ).filter(m.CareerRole.is_active.is_(True), m.Skill.is_active.is_(True)).order_by(m.Skill.slug, m.Skill.id).all()
    grouped = {}
    for requirement, skill in rows:
        grouped.setdefault(requirement.career_role_id, []).append((requirement, skill))
    for career in careers:
        requirements = grouped.get(career.id, [])
        skills = evaluate_requirements(db, user_id, requirements, now=now).skills
        known = [s for s in skills if s.measured_level is not None]
        unknown = [s for s in skills if s.measured_level is None]
        met = [s for s in known if s.gap == 0]
        gaps = sorted((s for s in known if s.gap), key=lambda s: s.priority_rank)
        total = sum((s.importance_weight for s in skills), ZERO)
        measured_weight = sum((s.importance_weight for s in known), ZERO)
        alignment_sum = sum((s.importance_weight * (
            min(Decimal(s.measured_level) / s.required_level, ONE) if s.required_level else ONE
        ) for s in known), ZERO)
        coverage = measured_weight / total if total else ZERO
        alignment = alignment_sum / measured_weight if measured_weight else None
        readiness = alignment_sum / total if total else ZERO
        skill_points = 70 * readiness
        preference = Decimal(15) if total and target == career.slug else ZERO
        secondary_points = Decimal(8) if total and secondary and secondary.id == career.id else ZERO
        coverage_points = 5 * coverage
        field_weight = sum((r.importance_weight for r, s in requirements
                            if field is not None and field == exact_key(s.category)), ZERO)
        context = 3 * field_weight / total if total else ZERO
        raw_total = skill_points + preference + secondary_points + coverage_points + context
        score = raw_total * 100 / 101 if total else None
        confidence = ('none' if not coverage else 'limited' if coverage < Decimal('.5')
                      else 'partial' if coverage < Decimal('.8') else 'high')
        explanation = [
            f'{len(known)} of {len(skills)} required skills have usable measured evidence; weighted coverage is {coverage:.4f}.',
            'Unknown skills retain null proficiency and gap and contribute ZERO readiness. Coverage measures evidence availability, not proficiency.',
            f'Raw points: readiness {skill_points:.4f}/70, primary goal {preference}/15, secondary goal {secondary_points}/8, evidence coverage {coverage_points:.4f}/5, exact field context {context:.4f}/3. Total is normalized from 101 to 100.',
            'Confidence describes evidence coverage only, not statistical certainty or job readiness.',
        ]
        actions = [f'Assess or reassess {s.skill_name} to establish current evidence.' for s in unknown]
        actions += [f'Practice {s.skill_name} toward catalog level {s.required_level}, then reassess.' for s in gaps]
        if met:
            actions.append('Build projects using the demonstrated skills and refresh evidence as it expires.')
        if not total:
            explanation.append('No active skill requirements: this career is unranked until catalog requirements are available.')
            actions.append('Ask a career advisor to review this role while catalog requirements are completed.')
        if profile.education_level:
            actions.append(f'Use your current education context ({profile.education_level}) to discuss an appropriate study plan with an advisor; verify role-specific qualifications separately.')
        else:
            actions.append('Add your education context to help plan study activities; it will not establish proficiency.')
        report.recommendations.append(CareerRecommendation(
            career_id=career.id, career_name=career.name, career_slug=career.slug,
            status='ranked' if total else 'no_active_requirements', match_score=score,
            score_components=ScoreComponents(skill_points=skill_points, target_preference_points=preference,
                                             field_context_points=context, measured_alignment=alignment,
                                             readiness=readiness, secondary_goal_points=secondary_points,
                                             evidence_coverage_points=coverage_points, raw_total=raw_total),
            match_explanation=explanation, skills_meeting_requirements=met, skills_with_gaps=gaps,
            skills_with_insufficient_or_missing_evidence=unknown, recommended_next_actions=actions,
            evidence_coverage=coverage, confidence=confidence,
        ))
    # The approved score alone orders ranked careers; slug/UUID break exact ties.
    report.recommendations.sort(key=lambda r: (
        r.match_score is None, -(r.match_score or ZERO), r.career_slug, str(r.career_id)))
    return report
