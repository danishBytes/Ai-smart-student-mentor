"""Drive a clearly labelled synthetic student through the real Trialshopy student journey.

    python scripts/synthetic_student_journey.py --database trialshopy_db register
    python scripts/synthetic_student_journey.py --database trialshopy_db journey
    python scripts/synthetic_student_journey.py --database trialshopy_db mentor
    python scripts/synthetic_student_journey.py --database trialshopy_db checks

Synthetic identity: "Aarav Sharma (Synthetic Demo)", aarav.sharma.demo@example.com (example.com is
reserved for documentation, so no real person receives mail). Every free-text value says it is
synthetic demo data.

How each step runs
- register: the real POST /auth/register and /auth/verify-email handlers run in-process against
  the named database. Only email delivery is replaced, so the one-time code is captured instead of
  being sent through the configured SMTP account to an address nobody owns.
- everything else: HTTP requests to the running API (TRIALSHOPY_API, default
  http://localhost:8000/api/v1), exactly the requests the web app makes. Scores, evidence, gaps,
  roadmaps and reports are computed by the application; nothing is written to the database
  directly.

The password is generated once and kept in backend/var/synthetic-student/credentials.json
(git-ignored). Results are written to backend/var/synthetic-student/*.json.
"""
import argparse
import json
import os
import secrets
import sys
import time
from pathlib import Path

import httpx

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
OUT = BACKEND / 'var' / 'synthetic-student'
API = os.getenv('TRIALSHOPY_API', 'http://localhost:8000/api/v1')
EMAIL = 'aarav.sharma.demo@example.com'
NAME = 'Aarav Sharma (Synthetic Demo)'

PROFILE = {
    'learner_type': 'college', 'age_band': '18_plus', 'preferred_language': 'en',
    'education_level': 'College or university', 'qualification': 'B.Tech Computer Science (Artificial Intelligence)',
    'institution': 'Synthetic Demo Institute of Technology', 'field_of_study': 'Computer Science - Artificial Intelligence',
    'current_year': '3', 'semester': '5', 'graduation_year': 2028,
    'enrollment_number': 'DEMO-2023-CSAI-0042',
    'experience_level': 'Beginner', 'target_role': 'Python Backend Developer',
    'learning_goal': ('Become a Python Backend Developer and later an AI Engineer: build REST APIs with FastAPI, '
                      'get comfortable with SQL, and understand how RAG-based AI assistants work. (Synthetic demo profile.)'),
    'preferred_learning_style': 'hands_on', 'weekly_learning_hours': 10,
    'learning_interests': ['Python', 'Backend Development', 'Artificial Intelligence', 'Machine Learning'],
    'subjects': ['Data Structures', 'Database Management Systems', 'Operating Systems', 'Machine Learning'],
    'bio': ('Synthetic demo student for testing Trialshopy. Third-year B.Tech CSE (AI) learner, beginner to intermediate in '
            'Python. Prefers simple English with occasional Hinglish explanations.'),
}

# Aarav's answers: correct except for these questions (question text -> the answer he picked).
# The second attempt of an assessment uses RETAKE_MISTAKES instead, after studying.
MISTAKES = {
    'Computers understand vague instructions the same way people do.': True,
    'What is the value of 10 // 3 in Python?': '3.33',
    'A decorator is a callable that takes a function and returns a function, usually a wrapped version of it.': False,
    'What does [x * x for x in range(4) if x % 2 == 0] produce?': '[0, 1, 4, 9]',
    'What does d.get("k", 0) return when "k" is not a key of the dict d?': 'None',
    'A PRIMARY KEY value must be…': 'Optional',
    'Which join returns only rows that have matches in both tables?': 'LEFT JOIN',
    'Most AI systems today are narrow: designed for specific tasks such as recognising images.': False,
    'In AI applications, RAG stands for…': 'Relevance, Accuracy and Generality',
    'A vector database is commonly used to…': 'Store only images',
    'Which status code means the client must authenticate before accessing the resource?': '500 Internal Server Error',
    'In FastAPI, the {user_id} part of a route such as /users/{user_id} declares…': 'A query parameter',
    'Why should an application store passwords as salted hashes instead of plain text?': 'To make login faster',
    'Predicting the price of a house is a…': 'Classification problem',
    'Grouping customers by similarity without any labels is…': 'Supervised classification',
}
RETAKE_MISTAKES = {
    'What does [x * x for x in range(4) if x % 2 == 0] produce?': '[0, 1, 4, 9]',
}
FIRST_ROUND = ['Programming fundamentals: diagnostic', 'Python fundamentals: diagnostic', 'Python intermediate: OOP and idioms',
               'SQL and databases: diagnostic', 'Backend development and APIs: diagnostic',
               'Artificial intelligence: diagnostic', 'AI and language models: concepts', 'Machine learning: diagnostic']
RETAKES = ['Python intermediate: OOP and idioms', 'AI and language models: concepts']

MENTOR_QUESTIONS = [
    'What is Python?',
    'Explain OOP with a real-world example.',
    'What is the difference between a list and a tuple?',
    'What is Jython?',
    'What is RAG?',
    'Explain Retrieval-Augmented Generation with an example.',
    "I don't understand decorators. Explain them more simply.",
    'Give me a Python practice question based on my current level.',
    'How can I become a Python Backend Developer?',
    'Based on my assessment results, what should I improve next?',
]


def save(name, data):
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / name).write_text(json.dumps(data, indent=2, default=str, ensure_ascii=False), encoding='utf-8')


def credentials():
    path = OUT / 'credentials.json'
    if path.exists():
        return json.loads(path.read_text(encoding='utf-8'))
    OUT.mkdir(parents=True, exist_ok=True)
    data = {'email': EMAIL, 'password': 'Demo-' + secrets.token_urlsafe(12) + '-9a'}
    path.write_text(json.dumps(data, indent=2), encoding='utf-8')
    return data


def check_database(name):
    from dotenv import load_dotenv
    from sqlalchemy.engine import make_url
    load_dotenv(BACKEND / '.env')
    actual = make_url(os.environ['DATABASE_URL']).database
    if actual != name:
        sys.exit(f'Refusing: the configured database is {actual!r}, not {name!r}.')


# ----------------------------------------------------------------------------------------- register
def register():
    """Real registration and email verification handlers; only email delivery is captured."""
    os.chdir(BACKEND)
    from fastapi.testclient import TestClient
    import app.api.v1.auth as auth
    from app.main import app
    sent = {}
    auth.send_otp_email = lambda to, otp: sent.setdefault('otp', otp) or True
    creds = credentials()
    with TestClient(app) as client:
        r = client.post('/api/v1/auth/register', json={'full_name': NAME, 'email': EMAIL, 'password': creds['password']})
        print('register', r.status_code, r.json())
        if r.status_code == 409:
            return
        r.raise_for_status()
        r = client.post('/api/v1/auth/verify-email', json={'email': EMAIL, 'otp': sent['otp']})
        print('verify-email', r.status_code, r.json())
        r.raise_for_status()


# ------------------------------------------------------------------------------------------ helpers
class Student:
    def __init__(self):
        self.http = httpx.Client(base_url=API, timeout=180)
        self.log = []
        self.login()

    def login(self):
        creds = credentials()
        r = self.http.post('/auth/login', json=creds)
        r.raise_for_status()
        body = r.json()
        self.http.headers['Authorization'] = 'Bearer ' + body['access_token']
        self.refresh_token = body.get('refresh_token')
        self.user = body['user']
        return body

    def call(self, method, path, expect=(200, 201, 202, 204), **kw):
        r = self.http.request(method, path, **kw)
        self.log.append({'method': method, 'path': path, 'status': r.status_code})
        if r.status_code not in expect:
            raise RuntimeError(f'{method} {path} -> {r.status_code}: {r.text[:500]}')
        if r.status_code == 204 or not r.content:
            return None
        return r.json() if 'json' in r.headers.get('content-type', '') else r.content


def answers_for(execution, mistakes):
    from app.commands.catalog_content import ASSESSMENTS
    known = {text: answer for *_, questions in ASSESSMENTS for text, _o, answer, _e in questions}
    out = []
    for q in execution['questions']:
        answer = mistakes.get(q['question_text'], known[q['question_text']])
        out.append({'question_id': q['id'], 'submitted_answer': answer})
    return out


def take(student, assessment, mistakes):
    execution = student.call('POST', f'/assessments/{assessment["id"]}/attempts')
    answers = answers_for(execution, mistakes)
    # Save a partial draft first, as the UI does while the student works, then resume and submit.
    half = answers[: len(answers) // 2]
    draft = student.call('PUT', f'/users/me/assessment-attempts/{execution["id"]}/draft',
                         json={'answers': half, 'revision': execution['draft_revision']})
    resumed = student.call('GET', f'/users/me/assessment-attempts/{execution["id"]}')
    assert len(resumed['draft_answers']) == len(half), 'draft answers were not persisted'
    result = student.call('POST', f'/users/me/assessment-attempts/{execution["id"]}/submit', json={'answers': answers})
    fetched = student.call('GET', f'/users/me/assessment-attempts/{execution["id"]}/result')
    assert fetched['score'] == result['score'], 'stored result differs from submission result'
    return {'assessment': assessment['title'], 'difficulty': assessment['difficulty'], 'attempt_id': result['id'],
            'score': result['score'], 'max_score': result['max_score'], 'draft_revision': draft['draft_revision'],
            'evidence': [{'skill': result['skill_names'].get(e['skill_id'], e['skill_id']), 'measured_level': e['measured_level']}
                         for e in result['evidence']],
            'incorrect': [{'question': r['question_text'], 'answered': r['submitted_answer'], 'correct': r['correct_answer'],
                           'explanation': r['explanation']} for r in result['review'] if not r['is_correct']]}


def gaps_snapshot(student):
    gaps = student.call('GET', '/intelligence/skill-gaps')
    return {'status': gaps['status'], 'career': (gaps.get('career') or {}).get('name'), 'summary': gaps.get('summary'),
            'skills': [{k: s.get(k) for k in ('skill_name', 'required_level', 'measured_level', 'gap', 'status', 'priority_rank')}
                       for s in gaps.get('skills', [])]}


def careers_snapshot(student):
    report = student.call('GET', '/intelligence/career-recommendations')
    return {'status': report['status'], 'target_role': report.get('target_role'),
            'ranking': [{'rank': i, 'career': c['career_name'], 'score': c.get('match_score'),
                         'confidence': c.get('confidence')} for i, c in enumerate(report.get('recommendations', []), 1)]}


# ------------------------------------------------------------------------------------------ journey
def journey():
    student = Student()
    report = {'user': {k: student.user.get(k) for k in ('id', 'full_name', 'email', 'role')}}

    # 1. Onboarding: save a draft, then complete it (the onboarding wizard's two calls).
    draft = student.call('PUT', '/users/me/profile/draft', json=PROFILE)
    profile = student.call('POST', '/users/me/profile/complete', expect=(200, 201, 409))
    profile = student.call('GET', '/users/me/profile')
    report['profile'] = {k: profile.get(k) for k in ('learner_type', 'onboarding_status', 'target_role', 'institution',
                                                     'field_of_study', 'current_year', 'institution_status')}
    report['before_assessments'] = {'skill_gaps': gaps_snapshot(student), 'careers': careers_snapshot(student)}

    # 2. Assessments, then retakes after studying.
    catalog = {a['title']: a for a in student.call('GET', '/assessments')}
    report['assessments'] = [take(student, catalog[title], MISTAKES) for title in FIRST_ROUND]
    report['after_first_round'] = {'skill_gaps': gaps_snapshot(student), 'careers': careers_snapshot(student)}

    # 3. Personalised roadmap from the measured gaps.
    roadmap = student.call('POST', '/learning-progress/roadmaps')
    report['roadmap_generated'] = [{'title': m['title'], 'skills': [k.get('skill_name') for k in m['skills']], 'status': m['status'],
                                    'resources': [r['title'] for r in m['resources']]}
                                   for m in roadmap['milestones']]

    # 4. Learn: open resources, record progress, complete one resource and one milestone.
    activity = []
    milestones = roadmap['milestones']
    if milestones:
        first = milestones[0]
        student.call('PATCH', f'/learning-progress/milestones/{first["id"]}', json={'status': 'in_progress'})
        for index, item in enumerate(first.get('resources', [])[:2]):
            rid = item['id']
            student.call('PUT', f'/learning-progress/milestones/{first["id"]}/resources/{rid}',
                         json={'percent': 40, 'minutes_spent': 45})
            activity.append({'milestone': first.get('title'), 'resource': item['title'], 'percent': 40, 'minutes': 45})
            if index == 0:
                student.call('POST', f'/learning-progress/milestones/{first["id"]}/resources/{rid}/complete',
                             json={'minutes_spent': 120})
                activity.append({'milestone': first.get('title'), 'resource': item['title'], 'completed': True, 'minutes': 120})
        roadmap = student.call('PATCH', f'/learning-progress/milestones/{first["id"]}', json={'status': 'completed'},
                               expect=(200, 409, 422))
    if len(milestones) > 1:
        second = milestones[1]
        student.call('PATCH', f'/learning-progress/milestones/{second["id"]}', json={'status': 'in_progress'})
        if second.get('resources'):
            rid = second['resources'][0]['id']
            student.call('PUT', f'/learning-progress/milestones/{second["id"]}/resources/{rid}', json={'percent': 25, 'minutes_spent': 30})
            activity.append({'milestone': second.get('title'), 'resource': second['resources'][0]['title'], 'percent': 25, 'minutes': 30})
    report['learning_activity'] = activity

    # 5. Retakes after studying (Python OOP and the AI concepts test), then the adapted state.
    report['retakes'] = [take(student, catalog[title], RETAKE_MISTAKES) for title in RETAKES]
    report['after_retakes'] = {'skill_gaps': gaps_snapshot(student), 'careers': careers_snapshot(student)}
    roadmap = student.call('GET', '/learning-progress/roadmaps/active')
    report['roadmap_now'] = {'status': roadmap['status'], 'milestones': [
        {'title': m['title'], 'skills': [k.get('skill_name') for k in m['skills']], 'status': m['status'],
         'reassessment_required': m.get('reassessment_required')} for m in roadmap['milestones']]}
    report['progress_summary'] = student.call('GET', '/learning-progress/summary')
    report['recommended_resources'] = [
        {'rank': r['rank'], 'title': r['resource']['title'], 'why': r.get('explanations', [])[:2]}
        for r in student.call('GET', '/intelligence/learning-resources').get('recommendations', [])[:8]]
    # A second career goal and a self-declared project (declared skills stay self-reported, not measured).
    report['portfolio'] = student.call('PUT', '/users/me/portfolio', json={
        'target_roles': ['AI Engineer'], 'learning_interests': PROFILE['learning_interests'],
        'technical_skills': [], 'portfolio_links': [],
        'projects': [{'title': 'Student notes API (synthetic demo project)', 'role': 'Solo developer',
                      'description': 'A small FastAPI + PostgreSQL CRUD API for class notes, built while learning backend basics.',
                      'skills': ['Python', 'FastAPI', 'SQL']}]})
    report['career_comparison'] = student.call('GET', '/intelligence/career-comparison')

    # 6. Academics: consent, synthetic document (stays unverified), institution association request.
    report['consents'] = student.call('PUT', '/users/me/consents/academic_records', json={'granted': True, 'channel': 'web'})
    pdf = synthetic_pdf()
    doc = student.call('POST', '/users/me/academic-documents',
                       data={'document_type': 'enrolment_letter', 'title': 'Synthetic demo enrolment letter (not real)'},
                       files={'file': ('synthetic-demo-enrolment-letter.pdf', pdf, 'application/pdf')})
    report['academic_document'] = {k: doc.get(k) for k in ('id', 'title', 'document_type', 'status')}
    report['institution_association'] = student.call('POST', '/users/me/institution-association', expect=(200, 409))
    report['academic_summary'] = student.call('GET', '/academic/me/summary')

    # 7. Human support referral.
    referral = student.call('POST', '/referrals', json={
        'category': 'career', 'share_progress_report': True, 'preferred_contact': 'In-app reply (synthetic demo)',
        'message': ('Synthetic demo request: I am a third-year B.Tech CSE (AI) student aiming for a Python backend role. '
                    'Could a mentor review my roadmap and suggest one backend project for my portfolio?')})
    report['referral'] = referral
    report['my_referrals'] = student.call('GET', '/referrals/me')

    # 8. Progress report and PDF.
    report['progress_report'] = student.call('GET', '/reports/me/progress')
    pdf_bytes = student.call('GET', '/reports/me/progress.pdf')
    (OUT / 'aarav-progress-report.pdf').write_bytes(pdf_bytes)
    report['progress_report_pdf_bytes'] = len(pdf_bytes)
    report['requests'] = student.log
    save('journey.json', report)
    print(json.dumps({k: report[k] for k in ('profile', 'assessments', 'retakes', 'after_retakes', 'roadmap_now',
                                             'progress_summary')}, indent=2, default=str)[:12000])


def synthetic_pdf():
    from fpdf import FPDF
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font('Helvetica', 'B', 16)
    pdf.cell(0, 12, 'SYNTHETIC DEMO DOCUMENT - NOT A REAL ACADEMIC RECORD', new_x='LMARGIN', new_y='NEXT')
    pdf.set_font('Helvetica', size=11)
    for line in ['Synthetic Demo Institute of Technology (fictional)', 'Enrolment letter for: Aarav Sharma (synthetic test student)',
                 'Programme: B.Tech Computer Science (Artificial Intelligence), third year, semester 5',
                 'Enrolment number: DEMO-2023-CSAI-0042', '',
                 'This file was generated to test the Trialshopy document upload workflow.',
                 'It must not be verified or treated as evidence of real enrolment.']:
        pdf.cell(0, 8, line, new_x='LMARGIN', new_y='NEXT')
    return bytes(pdf.output())


# ------------------------------------------------------------------------------------------- mentor
def mentor():
    student = Student()
    conversation = student.call('POST', '/mentor/conversations', json={'title': 'Synthetic demo: learning Python and AI'})
    results = []
    for question in MENTOR_QUESTIONS:
        started = time.perf_counter()
        for attempt in range(3):
            try:
                message = student.call('POST', f'/mentor/conversations/{conversation["id"]}/messages', json={'content': question})
                break
            except RuntimeError as error:
                if attempt == 2 or not any(code in str(error) for code in ('-> 429', '-> 502', '-> 504')):
                    raise
                print('retrying after', str(error)[:80])
                time.sleep(20)
        meta = (message.get('student_context') or {}).get('response_metadata') or {}
        results.append({'question': question, 'answer': message['content'], 'seconds': round(time.perf_counter() - started, 1),
                        'citations': [c['title'] for c in message.get('citations') or []],
                        'intent': meta.get('intent'), 'knowledge': meta.get('knowledge'),
                        'validation': meta.get('validation'), 'usage': meta.get('usage')})
        print(f'\n### {question}  ({results[-1]["seconds"]}s, cites {results[-1]["citations"]})\n{message["content"][:900]}')
        time.sleep(7)  # stay under the per-minute Mentor rate limit
    save('mentor.json', {'conversation_id': conversation['id'], 'results': results})


# ------------------------------------------------------------------------------------------- checks
def checks():
    """Persistence across logout/login and isolation from other learners' records."""
    os.chdir(BACKEND)
    from dotenv import load_dotenv
    from sqlalchemy import create_engine, text
    load_dotenv(BACKEND / '.env')
    student = Student()
    before = {'summary': student.call('GET', '/learning-progress/summary'), 'attempts': len(student.call('GET', '/users/me/assessment-attempts')),
              'gaps': gaps_snapshot(student)}
    student.call('POST', '/auth/logout', json={'refresh_token': student.refresh_token}, expect=(200, 204))
    student.http.headers.pop('Authorization')
    unauthenticated = student.http.get('/learning-progress/summary').status_code
    student.login()
    after = {'summary': student.call('GET', '/learning-progress/summary'), 'attempts': len(student.call('GET', '/users/me/assessment-attempts')),
             'gaps': gaps_snapshot(student)}
    # Other learners' record ids, read-only, to prove the API refuses them to this student.
    engine = create_engine(os.environ['DATABASE_URL'])
    with engine.connect() as c:
        others = c.execute(text('select id from mentor_conversations where user_id <> :u'), {'u': student.user['id']}).scalars().all()
        roadmaps = c.execute(text('select id from learning_roadmaps where user_id <> :u'), {'u': student.user['id']}).scalars().all()
    engine.dispose()
    isolation = {
        'other_conversation_messages': [student.http.get(f'/mentor/conversations/{i}/messages').status_code for i in others],
        'other_roadmaps': [student.http.get(f'/learning-progress/roadmaps/{i}').status_code for i in roadmaps],
        'staff_documents_queue': student.http.get('/staff/academic-documents').status_code,
        'staff_referrals': student.http.get('/staff/referrals').status_code,
        'admin_users': student.http.get('/admin/users').status_code,
    }
    result = {'persisted_after_relogin': before == after, 'unauthenticated_status': unauthenticated, 'before': before,
              'isolation': isolation}
    save('checks.json', result)
    print(json.dumps(result, indent=2, default=str)[:4000])


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--database', required=True, help='database the backend .env must point at')
    parser.add_argument('phase', choices=['register', 'journey', 'mentor', 'checks'])
    args = parser.parse_args()
    check_database(args.database)
    {'register': register, 'journey': journey, 'mentor': mentor, 'checks': checks}[args.phase]()


if __name__ == '__main__':
    main()
