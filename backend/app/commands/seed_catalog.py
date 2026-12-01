"""Add the Trialshopy learning catalog (skills, resources, assessments, careers) to a database.

    python -m app.commands.seed_catalog --database trialshopy_dev_db --dry-run
    python -m app.commands.seed_catalog --database trialshopy_dev_db

Insert-only and idempotent: rows are matched by skill/career slug, resource URL and assessment
title, and an existing row is never modified. It never touches users, profiles, attempts,
scores or evidence. `--database` must name the database the connection actually points at, so
the target is always explicit.
"""
import argparse
import sys
from decimal import Decimal

from app.commands.catalog_content import ASSESSMENTS, CAREER_NOTE, CAREERS, LINKS_CHECKED_ON, ONET, RESOURCES, SKILLS
from app.models.intelligence import Assessment, AssessmentQuestion, CareerRole, CareerSkillRequirement, Skill
from app.models.learning_resource import LearningResource, ResourceSkill


def seed(db) -> dict:
    """Insert missing catalog rows. Caller commits. Returns counts of created rows."""
    created = {'skills': 0, 'resources': 0, 'resource_links': 0, 'assessments': 0, 'questions': 0, 'careers': 0}
    skills = {}
    for slug, name, category, description in SKILLS:
        skill = db.query(Skill).filter_by(slug=slug).first()
        if skill is None:
            skill = Skill(slug=slug, name=name, category=category, description=description, is_active=True)
            db.add(skill)
            db.flush()
            created['skills'] += 1
        skills[slug] = skill

    for title, url, description, kind, difficulty, minutes, access, cost, slugs in RESOURCES:
        if db.query(LearningResource).filter_by(url=url).first() is not None:
            continue
        resource = LearningResource(
            title=title, url=url, resource_type=kind, difficulty=difficulty, estimated_duration_minutes=minutes,
            language='en', access=access, cost_information=cost, is_active=True,
            description=f'{description} Duration is a Trialshopy study estimate; link checked {LINKS_CHECKED_ON}.')
        db.add(resource)
        db.flush()
        created['resources'] += 1
        for slug in slugs:
            db.add(ResourceSkill(resource_id=resource.id, skill_id=skills[slug].id))
            created['resource_links'] += 1

    for title, slug, category, difficulty, description, questions in ASSESSMENTS:
        if db.query(Assessment).filter_by(title=title).first() is not None:
            continue
        assessment = Assessment(title=title, category=category, difficulty=difficulty, is_active=True,
                                description=description + ' Original Trialshopy practice questions; not a certification.')
        db.add(assessment)
        db.flush()
        created['assessments'] += 1
        for text, options, answer, explanation in questions:
            db.add(AssessmentQuestion(
                assessment_id=assessment.id, skill_id=skills[slug].id, question_text=text,
                question_type='true_false' if options is None else 'single_choice', options=options,
                correct_answer=answer, points=1, explanation=explanation))
            db.flush()  # keeps question order stable (ordered by created_at, id)
            created['questions'] += 1

    for slug, name, summary, code, requirements in CAREERS:
        if db.query(CareerRole).filter_by(slug=slug).first() is not None:
            continue
        career = CareerRole(slug=slug, name=name, is_active=True,
                            description=f'{summary} {CAREER_NOTE}{ONET}{code}')
        db.add(career)
        db.flush()
        created['careers'] += 1
        for skill_slug, level, weight in requirements:
            db.add(CareerSkillRequirement(career_role_id=career.id, skill_id=skills[skill_slug].id,
                                          required_level=level, importance_weight=Decimal(weight)))
    db.flush()
    return created


def main(argv=None):
    parser = argparse.ArgumentParser(prog='python -m app.commands.seed_catalog', description=__doc__.split('\n')[0])
    parser.add_argument('--database', required=True, help='Name of the database the connection must point at')
    parser.add_argument('--dry-run', action='store_true', help='Report what would be added, then roll back')
    args = parser.parse_args(argv)
    from app.core.database import SessionLocal, engine
    if engine.url.database != args.database:
        print(f'Refusing: the configured connection points at "{engine.url.database}", not "{args.database}". Nothing was changed.')
        return 1
    with SessionLocal() as db:
        counts = seed(db)
        if args.dry_run:
            db.rollback()
        else:
            db.commit()
    verb = 'Would add' if args.dry_run else 'Added'
    print(f'{verb} to {args.database}: ' + ', '.join(f'{value} {key.replace("_", " ")}' for key, value in counts.items()))
    print('Existing catalog rows and all learner data were left unchanged.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
