"""Lazy, deterministic adaptation with immutable archived plan/progress snapshots."""
import hashlib
import json
from datetime import datetime, timezone
from decimal import Decimal
from math import ceil

from fastapi import HTTPException

from app.models.learning_progress import LearningRoadmap, LearningMilestone, ResourceProgress
from app.models.student_profile import StudentProfile
from app.models.user import User
from app.schemas.learning_progress import RoadmapRead
from app.services.learning_resource_service import recommend

RULE_VERSION = 'learning-progress-v1.0.0'


def lock_student(db, user_id):
    # Serialize generation and progress writes even before a first roadmap exists.
    db.query(User).filter_by(id=user_id).with_for_update().one()


def owned_roadmap(db, user_id, roadmap_id):
    row = db.query(LearningRoadmap).filter_by(id=roadmap_id, user_id=user_id).first()
    if row is None:
        raise HTTPException(404, 'Roadmap not found')
    return row


def owned_milestone(db, user_id, milestone_id):
    row = db.query(LearningMilestone).join(LearningRoadmap).filter(
        LearningMilestone.id == milestone_id, LearningRoadmap.user_id == user_id).first()
    if row is None:
        raise HTTPException(404, 'Milestone not found')
    return row


def progress_map(db, user_id):
    return {str(p.resource_id): p for p in db.query(ResourceProgress).filter_by(user_id=user_id)}


def render(db, roadmap):
    if roadmap.archived_view is not None:
        return {**roadmap.archived_view, 'review_on': roadmap.review_on and roadmap.review_on.isoformat(),
                'student_feedback': roadmap.student_feedback}
    context = roadmap.context
    progress = progress_map(db, roadmap.user_id)
    hours = context['weekly_learning_hours']
    budget = hours * 60 if hours and 0 < hours <= 168 else None
    elapsed = 0
    milestones = []
    for row in db.query(LearningMilestone).filter_by(roadmap_id=roadmap.id).order_by(LearningMilestone.position):
        plan = row.plan
        resources = []
        for resource in plan['resources']:
            p = progress.get(resource['id'])
            resources.append({**resource, 'progress': {
                'percent': p.percent if p else 0,
                'minutes_spent': p.minutes_spent if p else 0,
                'completed_at': p.completed_at.isoformat() if p and p.completed_at else None,
                'completion_source': p.completion_source if p else None,
                'status': 'completed' if p and p.completed_at else 'in_progress' if p else 'recommended',
            }})
        completed = bool(resources) and all(r['progress']['completed_at'] for r in resources)
        status = ('completed' if completed else 'needs_reassessment' if plan['kind'] == 'reassessment'
                  else 'in_progress' if row.started_at or any(r['progress']['status'] == 'in_progress' for r in resources)
                  else 'recommended')
        remaining = sum(ceil(r['estimated_duration_minutes'] * (100 - r['progress']['percent']) / 100)
                        for r in resources) if resources else None
        start = elapsed // budget + 1 if budget and remaining else None
        elapsed += remaining or 0
        end = ceil(elapsed / budget) if budget and remaining else None
        milestones.append(dict(
            **{**plan, 'resources': resources}, id=row.id, position=row.position, status=status,
            remaining_effort_minutes=remaining, scheduled_start_week=start, scheduled_end_week=end,
            started_at=row.started_at,
            completed_at=max((r['progress']['completed_at'] for r in resources), default=None) if completed else None,
            reassessment_required=completed or plan['kind'] == 'reassessment',
        ))
    if context['recommendation_status'] not in ('ready', 'no_measured_gaps'):
        status = context['recommendation_status']
    elif any(m['status'] == 'in_progress' for m in milestones):
        status = 'in_progress'
    elif any(m['status'] == 'needs_reassessment' or m['reassessment_required'] for m in milestones):
        status = 'needs_reassessment'
    elif milestones and all(m['status'] == 'completed' for m in milestones):
        status = 'completed'
    else:
        status = 'recommended' if milestones else 'no_measured_gaps'
    result = dict(id=roadmap.id, version=roadmap.version, is_active=roadmap.is_active,
                  created_at=roadmap.created_at, status=status, milestones=milestones,
                  review_on=roadmap.review_on, student_feedback=roadmap.student_feedback, **context)
    return RoadmapRead.model_validate(result).model_dump(mode='json')


def build_plans(report):
    skills = report.skill_gap_context.skills
    gaps = sorted((s for s in skills if s.gap is not None and s.gap > 0),
                  key=lambda s: (-s.priority_score, s.skill_slug, str(s.skill_id)))
    selected = set()
    plans = []
    for skill in gaps:
        # Choose the existing service's highest-ranked resource for this skill.
        candidates = [r for r in report.recommendations if any(s.skill_id == skill.skill_id for s in r.skill_coverage)]
        if candidates:
            rec = candidates[0]
            if rec.resource.id in selected:
                continue
            selected.add(rec.resource.id)
            plans.append(dict(title=f'Learn with {rec.resource.title}', kind='learning',
                skills=[s.model_dump(mode='json') for s in rec.skill_coverage],
                resources=[rec.resource.model_dump(mode='json')],
                estimated_effort_minutes=rec.resource.estimated_duration_minutes,
                priority_score=str(skill.priority_score), explanations=[
                    f'Ordered by highest covered skill priority: {skill.priority_score}.',
                    *[e for e in rec.explanations if not e.startswith('Weeks assume')],
                    'One highest-ranked resource per gap; shared selections count once. Completion requires your explicit report and does not establish proficiency.',
                ]))
        else:
            plans.append(dict(title=f'Find learning material for {skill.skill_name}', kind='unresourced',
                skills=[skill.model_dump(mode='json')], resources=[], estimated_effort_minutes=None,
                priority_score=str(skill.priority_score),
                explanations=[f'Measured gap {skill.gap}; importance {skill.importance_weight}.',
                              f'No eligible recommendation is available ({report.status}); no effort or completion is inferred.']))
    for skill in sorted((s for s in skills if s.measured_level is None), key=lambda s: (s.skill_slug, str(s.skill_id))):
        plans.append(dict(title=f'Assess or reassess {skill.skill_name}', kind='reassessment',
            skills=[skill.model_dump(mode='json')], resources=[], estimated_effort_minutes=None,
            priority_score=None, explanations=['Current proficiency is unknown. Take a supported assessment before selecting a proficiency-based learning resource.']))
    return plans


def ensure_active(db, user_id, *, create=False, now=None):
    lock_student(db, user_id)
    active = db.query(LearningRoadmap).filter_by(user_id=user_id, is_active=True).first()
    if active is None and not create:
        return None
    report = recommend(db, user_id, now=now)
    profile = db.query(StudentProfile).filter_by(user_id=user_id).first()
    fingerprint_data = dict(rule_version=RULE_VERSION, report=report.model_dump(mode='json'),
                            learning_goal=profile.learning_goal if profile else None,
                            weekly_learning_hours=profile.weekly_learning_hours if profile else None,
                            preferred_learning_style=profile.preferred_learning_style if profile else None)
    fingerprint = hashlib.sha256(json.dumps(fingerprint_data, sort_keys=True).encode()).hexdigest()
    if active and active.fingerprint == fingerprint:
        return active
    version = active.version + 1 if active else 1
    previous_starts = {}
    if active:
        for m in db.query(LearningMilestone).filter_by(roadmap_id=active.id):
            if m.started_at:
                for r in m.plan['resources']:
                    previous_starts[r['id']] = m.started_at
        snapshot = render(db, active)
        snapshot['is_active'] = False
        active.archived_view = snapshot
        active.is_active = False
        db.flush()  # Release the partial unique index before adding the replacement.
    career = report.skill_gap_context.career
    context = dict(rule_version=RULE_VERSION,
        title=f'Learning roadmap: {career.name}' if career else 'Learning roadmap: target needs review',
        target_career=career.model_dump(mode='json') if career else None,
        target_role=report.skill_gap_context.target_role,
        recommendation_status=report.status,
        weekly_learning_hours=fingerprint_data['weekly_learning_hours'],
        preferred_learning_style=fingerprint_data['preferred_learning_style'],
        learning_goal=fingerprint_data['learning_goal'],
        guidance=[*report.guidance,
                  'Week numbers are a sequential remaining-effort estimate from now, sharing one weekly budget across resources; assessment effort is unknown.',
                  'Resource completion is self-reported learning activity, never measured skill mastery.'])
    # The agreed review date belongs to the student's plan, not to one generated version.
    roadmap = LearningRoadmap(user_id=user_id, version=version, fingerprint=fingerprint, context=context,
                              review_on=active.review_on if active else None)
    db.add(roadmap)
    db.flush()
    for position, plan in enumerate(build_plans(report), 1):
        starts = [previous_starts[r['id']] for r in plan['resources'] if r['id'] in previous_starts]
        db.add(LearningMilestone(roadmap_id=roadmap.id, position=position, plan=plan,
                                started_at=min(starts) if starts else None))
    db.flush()
    return roadmap


def update_milestone(db, user_id, milestone_id, status):
    lock_student(db, user_id)
    milestone = owned_milestone(db, user_id, milestone_id)
    roadmap = owned_roadmap(db, user_id, milestone.roadmap_id)
    if not roadmap.is_active:
        raise HTTPException(409, 'Archived milestone is read-only; resource reports remain available')
    if milestone.plan['kind'] != 'learning':
        raise HTTPException(409, 'This milestone needs assessment evidence or eligible resources')
    if status == 'completed':
        progress = progress_map(db, user_id)
        if not all(progress.get(r['id']) and progress[r['id']].completed_at for r in milestone.plan['resources']):
            raise HTTPException(409, 'Explicitly complete each associated resource first')
    if milestone.started_at is None:
        milestone.started_at = datetime.now(timezone.utc)
    db.flush()
    return render(db, roadmap)


def record_resource(db, user_id, milestone_id, resource_id, payload, *, complete=False):
    lock_student(db, user_id)
    milestone = owned_milestone(db, user_id, milestone_id)
    if str(resource_id) not in {r['id'] for r in milestone.plan['resources']}:
        raise HTTPException(404, 'Resource is not associated with this milestone')
    row = db.query(ResourceProgress).filter_by(user_id=user_id, resource_id=resource_id).first()
    percent = 100 if complete else payload.percent
    if row is None:
        row = ResourceProgress(user_id=user_id, resource_id=resource_id, percent=0, minutes_spent=0)
        db.add(row)
    if percent < row.percent or payload.minutes_spent < row.minutes_spent:
        raise HTTPException(409, 'Cumulative progress and reported time cannot decrease')
    if row.completed_at and payload.minutes_spent != row.minutes_spent:
        raise HTTPException(409, 'Completed report is immutable')
    row.percent = percent
    row.minutes_spent = payload.minutes_spent
    if complete and row.completed_at is None:
        row.completed_at = datetime.now(timezone.utc)
        row.completion_source = 'student_report'
    roadmap = owned_roadmap(db, user_id, milestone.roadmap_id)
    if roadmap.is_active and milestone.started_at is None:
        milestone.started_at = datetime.now(timezone.utc)
    db.flush()
    return row


def summary(db, user_id):
    roadmap = ensure_active(db, user_id)
    view = render(db, roadmap) if roadmap else None
    rows = list(progress_map(db, user_id).values())
    completed = [p for p in rows if p.completed_at]
    milestones = view['milestones'] if view else []
    count = sum(m['status'] == 'completed' for m in milestones)
    return dict(active_roadmap=view, completed_resources=len(completed),
        total_reported_learning_hours=float(sum(p.minutes_spent for p in rows) / Decimal(60)),
        total_completed_learning_hours=float(sum(p.minutes_spent for p in completed) / Decimal(60)),
        active_completed_milestones=count, active_total_milestones=len(milestones),
        active_completion_percent=100 * count / len(milestones) if milestones else 0)


def set_review(db, user_id, review_on, feedback, *, today=None):
    lock_student(db, user_id)
    roadmap = db.query(LearningRoadmap).filter_by(user_id=user_id, is_active=True).first()
    if roadmap is None:
        raise HTTPException(409, 'Generate a roadmap first')
    today = today or datetime.now(timezone.utc).date()
    if review_on is not None and not 0 <= (review_on - today).days <= 365:
        raise HTTPException(422, 'Review date must be between today and one year from now')
    roadmap.review_on = review_on
    roadmap.student_feedback = feedback
    db.flush()
    return render(db, roadmap)
