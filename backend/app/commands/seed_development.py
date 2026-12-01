"""Sourced development catalog. Never creates users, attempts, scores or evidence.
Durations, skill requirements and question rubrics are Trialshopy editorial estimates,
not claims made by the linked publishers. Existing records are never overwritten.
"""
from decimal import Decimal
from app.models.intelligence import Skill, CareerRole, CareerSkillRequirement, Assessment, AssessmentQuestion
from app.models.learning_resource import LearningResource, ResourceSkill

SOURCES = [
    ('python', 'Python', 'The Python Tutorial', 'https://docs.python.org/3/tutorial/',
     'Official Python tutorial for learners with some programming experience.', 240,
     [('Python lists can be changed after creation.', True),
      ('A Python dictionary associates keys with values.', True),
      ('Python list indexes begin at one.', False)]),
    ('javascript', 'JavaScript', 'MDN: Dynamic scripting with JavaScript', 'https://developer.mozilla.org/en-US/docs/Learn_web_development/Core/Scripting',
     'MDN learning material on JavaScript and browser scripting.', 300,
     [('JavaScript arrays use zero-based indexes.', True),
      ('A const binding can be reassigned to a different value.', False),
      ('A function can accept parameters and return a value.', True)]),
    ('sql', 'SQL', 'PostgreSQL: The SQL Language', 'https://www.postgresql.org/docs/current/tutorial-sql.html',
     'Official PostgreSQL tutorial covering queries, joins and aggregates.', 180,
     [('SELECT retrieves rows from a table.', True),
      ('A WHERE clause can restrict the rows returned by a query.', True),
      ('A JOIN can never combine data from two tables.', False)]),
]
CAREER_SOURCE = 'https://www.bls.gov/ooh/computer-and-information-technology/software-developers.htm'

def seed(db):
    skills = {}
    for slug, name, title, url, description, duration, questions in SOURCES:
        skill = db.query(Skill).filter_by(slug=slug).first()
        if not skill:
            skill = Skill(slug=slug, name=name, category='Software development', description=f'{description} Source: {url}')
            db.add(skill); db.flush()
        skills[slug] = skill
        resource = db.query(LearningResource).filter_by(url=url).first()
        if not resource:
            resource = LearningResource(title=title, url=url, description=description + ' Duration is a Trialshopy study estimate; source checked 2026-11-20.', resource_type='documentation', difficulty='beginner', estimated_duration_minutes=duration, language='en', access='free')
            db.add(resource); db.flush()
            db.add(ResourceSkill(resource_id=resource.id, skill_id=skill.id))
        assessment_title = f'{name} foundations — development catalog v1'
        if not db.query(Assessment).filter_by(title=assessment_title).first():
            assessment = Assessment(title=assessment_title, description=f'Original Trialshopy practice questions grounded in {url}. Introductory practice, not a validated professional certification.', category='Software development', difficulty='beginner')
            db.add(assessment); db.flush()
            for question, answer in questions:
                db.add(AssessmentQuestion(assessment_id=assessment.id, skill_id=skill.id, question_text=question, question_type='true_false', correct_answer=answer, points=1, explanation=f'Review the underlying concepts at {url}.'))
    for slug, name, required in [('software-developer', 'Software Developer', ['python', 'javascript', 'sql']), ('web-developer', 'Web Developer', ['javascript', 'sql'])]:
        if db.query(CareerRole).filter_by(slug=slug).first():
            continue
        career = CareerRole(slug=slug, name=name, description=f'Software development career exploration. Occupational context: {CAREER_SOURCE}. Skill levels and weights are Trialshopy editorial learning targets, not employer requirements or a validated hiring score.')
        db.add(career); db.flush()
        for skill_slug in required:
            db.add(CareerSkillRequirement(career_role_id=career.id, skill_id=skills[skill_slug].id, required_level=4, importance_weight=Decimal('0.5')))
    db.commit()


def main():
    import os
    from sqlalchemy.engine import make_url
    from app.core.database import SessionLocal
    url = make_url(os.environ['DATABASE_URL'])
    if url.database not in ('trialshopy_dev_db', 'trialshopy_test_db') or url.host not in ('localhost', '127.0.0.1'):
        raise SystemExit('Refusing to seed: requires a local trialshopy_dev_db or trialshopy_test_db. No production writes allowed.')
    with SessionLocal() as db:
        seed(db)
    print('Development catalog populated; student records untouched.')

if __name__ == '__main__':
    main()
