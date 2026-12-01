"""Disposable real HTTP backend for browser tests; never uses application tables."""
import os
import sys
from pathlib import Path
from uuid import uuid4
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
load_dotenv()
url = make_url(os.environ['DATABASE_URL']).set(database='trialshopy_test_db')
assert url.database == 'trialshopy_test_db'
schema = 'browser_' + uuid4().hex
control = create_engine(url)
with control.begin() as conn:
    conn.execute(text(f'CREATE SCHEMA "{schema}"'))
os.environ['DATABASE_URL'] = url.update_query_dict({'options': f'-csearch_path={schema}'}).render_as_string(hide_password=False)
# Same origin Playwright drives (PLAYWRIGHT_BASE_URL), so alternate ports pass CORS too.
FRONTEND_ORIGIN = (os.getenv('PLAYWRIGHT_BASE_URL') or 'http://localhost:3100').rstrip('/')
os.environ['FRONTEND_ORIGINS'] = FRONTEND_ORIGIN
os.environ['ACADEMIC_SYNTHETIC_DATA'] = 'enabled'  # Clearly labelled demo records only.
os.environ['FRONTEND_PUBLIC_URL'] = FRONTEND_ORIGIN
os.environ['MENTOR_PROVIDER'] = ''  # Browser fixtures must never make paid provider calls.
# Never send real mail from browser tests: OTP emails go to a local JSON outbox instead.
for key in ('SMTP_HOST', 'SMTP_USERNAME', 'SMTP_PASSWORD', 'SMTP_FROM_EMAIL', 'CONTACT_TO_EMAIL'):
    os.environ.pop(key, None)
OUTBOX = Path(os.environ.get('BROWSER_OUTBOX', Path(__file__).resolve().parents[2] / 'frontend' / '.playwright-outbox.json'))
OUTBOX.parent.mkdir(parents=True, exist_ok=True)
OUTBOX.write_text('[]', encoding='utf-8')


def _capture(kind):
    import json

    def send(to_email, otp):
        messages = json.loads(OUTBOX.read_text(encoding='utf-8')) if OUTBOX.exists() else []
        messages.append({'kind': kind, 'to': to_email, 'otp': otp})
        OUTBOX.write_text(json.dumps(messages), encoding='utf-8')
        return True
    return send


try:
    import app.api.v1.auth as auth_routes
    auth_routes.send_otp_email = _capture('verify')
    auth_routes.send_password_reset_email = _capture('reset')
    import app.api.v1.learner as learner_routes

    def _capture_mail(to_email, subject, body, reply_to=None):
        import json
        messages = json.loads(OUTBOX.read_text(encoding='utf-8')) if OUTBOX.exists() else []
        token = body.split('#token=')[1].split()[0] if '#token=' in body else None
        messages.append({'kind': 'guardian' if token else 'mail', 'to': to_email, 'subject': subject, 'token': token})
        OUTBOX.write_text(json.dumps(messages), encoding='utf-8')
    learner_routes.send_plain_email = _capture_mail
    os.environ['ACADEMIC_UPLOAD_DIR'] = str(Path(__file__).resolve().parents[1] / 'var' / ('browser-uploads-' + schema))
    from app.main import app
    from app.core.database import Base, engine, SessionLocal
    from app.core.security import password_hash
    from app.models.role import Role
    from app.models.user import User
    from app.commands.seed_development import seed
    from app.commands.seed_catalog import seed as seed_catalog
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        seed(db)
        seed_catalog(db)
        users = {}
        # Staff sign in with usernames (browser_admin, browser_faculty, browser_root); students with email.
        for role_name in ('student', 'admin', 'faculty', 'super_admin'):
            role = Role(name=role_name); db.add(role); db.flush()
            username = None if role_name == 'student' else 'browser_' + ('root' if role_name == 'super_admin' else role_name)
            email = None if role_name == 'super_admin' else role_name + '@browser.example.com'
            users[role_name] = User(full_name='Browser ' + role_name.replace('_', ' '), email=email, username=username, hashed_password=password_hash.hash('Browser-Test-482!'), role_id=role.id, is_active=True, is_verified=True)
            db.add(users[role_name])
        db.flush()
        # Department scoping: the faculty mentor and the student both belong to CSE.
        from app.models.organization import Department, FacultyDepartment
        from app.models.student_profile import StudentProfile
        cse = Department(code='CSE', name='Computer Science and Engineering'); db.add(cse); db.flush()
        db.add(FacultyDepartment(user_id=users['faculty'].id, department_id=cse.id))
        db.add(StudentProfile(user_id=users['student'].id, onboarding_status='not_started', department_id=cse.id))
        db.commit()
    print('Isolated browser backend ready; test accounts only.', flush=True)
    import uvicorn
    uvicorn.run(app, host='127.0.0.1', port=int(os.getenv('BROWSER_PORT') or 8100), access_log=False)
finally:
    import shutil
    shutil.rmtree(Path(__file__).resolve().parents[1] / 'var' / ('browser-uploads-' + schema), ignore_errors=True)
    if 'engine' in globals(): engine.dispose()
    with control.begin() as conn:
        conn.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
    control.dispose()
