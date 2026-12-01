"""Rubric v2: deterministic proficiency from raw answers and reviewed practical work.

Historical stored levels remain v1/v2 snapshots. Current proficiency is recomputed;
retakes use the newest result in each anchored 24-hour assessment window.
"""
from datetime import timedelta
from app.services.assessment_service import evidence_level

VERSION = 2
MAX_AGE_DAYS = 180


def qualifies(sample, percent, count=3):
    return sample and sample['count'] >= count and sample['maximum'] > 0 and sample['score'] * 100 >= sample['maximum'] * percent


def collapse_retakes(samples):
    groups = {}
    for sample in sorted(samples, key=lambda s: (s['at'], str(s['id']))):
        windows = groups.setdefault(sample['assessment_id'], [])
        if windows and sample['at'] - windows[-1][0] < timedelta(hours=24):
            windows[-1][1] = sample
        else:
            windows.append([sample['at'], sample])
    return sorted([s for windows in groups.values() for _, s in windows], key=lambda s: (s['at'], str(s['id'])))


def calculate(samples, practical, *, now):
    current = [s for s in samples if now - timedelta(days=MAX_AGE_DAYS) <= s['at'] <= now]
    results = collapse_retakes(current)
    latest = {s['difficulty']: s for s in results}
    beginner, intermediate, advanced = (latest.get(d) for d in ('beginner', 'intermediate', 'advanced'))
    foundation = intermediate or beginner
    level = (evidence_level(foundation['count'], foundation['score'], foundation['maximum'],
                            version=2, difficulty=foundation['difficulty']) if foundation else None)
    # Advanced-only performance below 40% is still assessed, not missing evidence.
    if level is None and advanced and advanced['count'] >= 3 and not qualifies(advanced, 40):
        level = 0
    approved = [p for p in practical if p.status == 'approved' and p.reviewer_id and p.reviewer_id != p.user_id
                and p.reviewed_at and now - timedelta(days=MAX_AGE_DAYS) <= p.reviewed_at <= now]
    coding = [p for p in approved if p.source == 'coding' and p.tests_total and p.tests_passed is not None
              and 0 <= p.tests_passed <= p.tests_total and p.tests_passed * 100 >= p.tests_total * 70]
    projects = [p for p in approved if p.source == 'project']
    level3 = qualifies(intermediate, 80, 5) and (qualifies(advanced, 60) or bool(coding))
    if level3:
        level = 3
        successful = [s for s in results if
                      (s['difficulty'] == 'intermediate' and qualifies(s, 80, 5)) or
                      (s['difficulty'] == 'advanced' and qualifies(s, 60))]
        spaced = len(successful) >= 2 and successful[-1]['at'] - successful[0]['at'] >= timedelta(days=14)
        if qualifies(advanced, 80) and projects and spaced:
            level = 4
            experts = [s for s in results if s['difficulty'] == 'advanced' and qualifies(s, 80)]
            advanced_projects = [p for p in projects if p.difficulty == 'advanced']
            prerequisites_at = max([advanced['at'], intermediate['at']] + [p.reviewed_at for p in advanced_projects])
            signoffs = [p for p in approved if p.source == 'expert_signoff' and p.reviewed_at >= prerequisites_at]
            if (len(experts) >= 3 and experts[-1]['at'] - experts[0]['at'] >= timedelta(days=60)
                    and len(advanced_projects) >= 2 and signoffs):
                level = 5
    explanations = [
        'Rubric v2 uses raw assessment answers and explicitly approved practical evidence from the last 180 days.',
        'Retakes of one assessment within 24 hours count once; the newest result in that window is used.',
        'Latest results at each difficulty establish current performance; lower-difficulty retakes cannot erase higher-difficulty evidence.',
        'Levels 3-5 require intermediate evidence; advanced tests alone do not demonstrate the foundations.',
    ]
    if level is None:
        explanations.append('No qualifying foundational assessment evidence. Complete at least 3 mapped beginner or intermediate questions.')
    elif level < 2:
        explanations.append('Developing requires 5 mapped questions and 80% beginner or 70% intermediate performance.')
    elif level < 3:
        explanations.append('Proficient requires 80% intermediate performance plus 60% advanced or a reviewed coding exercise with 70% test success.')
    elif level < 4:
        explanations.append('Advanced also requires 80% advanced performance, an approved project and qualifying results 14 days apart.')
    elif level < 5:
        explanations.append('Expert also requires two approved advanced projects, three advanced results at 80% spanning 60 days and explicit staff sign-off.')
    return level, explanations, {s['id'] for s in results}, approved
