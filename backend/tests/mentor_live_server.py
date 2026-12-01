"""Real-model AI Mentor backend for browser verification (frontend/e2e/mentor-live.spec.cjs).

Run from backend:  python -m tests.mentor_live_server

- Uses ONLY the local trialshopy_dev_db (the database in DATABASE_URL is replaced, and any
  non-local host is refused), never trialshopy_db or the isolated browser test schema.
- Uses the configured real Mentor provider (for example local Ollama).
- Signs in no one through the auth API: it mints short-lived access tokens for the existing
  live-evaluation students (created by tests.evaluate_mentor_live) and writes them to
  frontend/.playwright-mentor-live.json (git-ignored) for the browser spec to place in session
  storage. Minting a token writes nothing to the database.
- Writes made during browser verification are the students' Mentor conversations, messages and
  rate-limit rows in trialshopy_dev_db, like the live evaluation.
"""
import json
import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy.engine import make_url

load_dotenv('.env')
_url = make_url(os.environ['DATABASE_URL']).set(database='trialshopy_dev_db')
if _url.host not in ('localhost', '127.0.0.1'):
    raise SystemExit('Refusing to run: browser verification only targets a local trialshopy_dev_db.')
os.environ['DATABASE_URL'] = _url.render_as_string(hide_password=False)
os.environ['FRONTEND_ORIGINS'] = 'http://localhost:3200'
os.environ['ACCESS_TOKEN_EXPIRE_MINUTES'] = '120'
os.environ.setdefault('MENTOR_REQUESTS_PER_MINUTE', '60')
for key in ('SMTP_HOST', 'SMTP_USERNAME', 'SMTP_PASSWORD', 'SMTP_FROM_EMAIL'):
    os.environ.pop(key, None)

import uvicorn  # noqa: E402
from app.core.database import SessionLocal  # noqa: E402
from app.core.security import create_access_token  # noqa: E402
from app.main import app  # noqa: E402
from app.models.user import User  # noqa: E402

STUDENTS = {'A': 'mentor-eval-a@example.invalid', 'B': 'mentor-eval-b@example.invalid',
            'none': 'mentor-e2e@example.invalid'}
OUT = Path(__file__).resolve().parents[2] / 'frontend' / '.playwright-mentor-live.json'


def main():
    sessions = {}
    with SessionLocal() as db:
        assert db.bind.url.database == 'trialshopy_dev_db'
        for key, email in STUDENTS.items():
            user = db.query(User).filter_by(email=email).first()
            if user:
                sessions[key] = {'access_token': create_access_token(user), 'refresh_token': 'not-issued',
                                 'user': {'id': str(user.id), 'full_name': user.full_name, 'email': user.email,
                                          'role': 'student'}}
    if not {'A', 'B'} <= sessions.keys():
        raise SystemExit('Run python -m tests.evaluate_mentor_live first to create the evaluation students.')
    OUT.write_text(json.dumps(sessions), encoding='utf-8')
    print(f'Mentor live backend on http://127.0.0.1:8200 using trialshopy_dev_db; sessions for {sorted(sessions)}', flush=True)
    try:
        uvicorn.run(app, host='127.0.0.1', port=8200, access_log=False)
    finally:
        OUT.unlink(missing_ok=True)


if __name__ == '__main__':
    main()
