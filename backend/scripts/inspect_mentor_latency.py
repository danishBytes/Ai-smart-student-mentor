"""Read only development conversations; correlate historical outlier with stored provider usage."""
import json
import os
from pathlib import Path
from dotenv import load_dotenv
from sqlalchemy.engine import make_url
from sqlalchemy import text

load_dotenv('.env')
url = make_url(os.environ['DATABASE_URL']).set(database='trialshopy_dev_db')
assert url.host in ('localhost', '127.0.0.1')
os.environ['DATABASE_URL'] = url.render_as_string(hide_password=False)
from app.core.database import SessionLocal
from app.models.mentor import Message

with SessionLocal() as db:
    db.execute(text('SET TRANSACTION READ ONLY'))
    rows = db.query(Message).filter(Message.role == 'assistant').all()
    slow = []
    for row in rows:
        meta = (row.student_context or {}).get('response_metadata', {})
        if meta.get('timings_ms', {}).get('generation', 0) > 1_000_000:
            slow.append(dict(message_id=str(row.id), created_at=row.created_at.isoformat(), metadata=meta))
    db.rollback()
result = dict(database='trialshopy_dev_db', slow_messages=slow)
Path('docs/evaluations/remediation-2026-11-24/historical-latency.json').write_text(
    json.dumps(result, indent=2, ensure_ascii=False), encoding='utf-8')
print(json.dumps(result, indent=2, ensure_ascii=False))
