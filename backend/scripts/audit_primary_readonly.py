"""Read-only fingerprints for the final evaluation audit; never writes to PostgreSQL."""
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from dotenv import load_dotenv
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url
from apply_evidence_migration import fingerprint

root = Path(__file__).resolve().parents[2]
load_dotenv(root / 'backend/.env')
url = make_url(os.environ['DATABASE_URL']).set(database='trialshopy_db')
assert url.host in ('localhost', '127.0.0.1') and not url.query.get('options')
engine = create_engine(url)
with engine.connect() as conn:
    conn.execute(text('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY'))
    identity = conn.execute(text('SELECT current_database()')).scalar_one()
    revision = conn.execute(text('SELECT version_num FROM public.alembic_version')).scalar_one()
    columns = {t: [c['name'] for c in inspect(conn).get_columns(t, schema='public')]
               for t in inspect(conn).get_table_names(schema='public')}
    tables = fingerprint(conn, columns)
    report = dict(checked_at=datetime.now(timezone.utc).isoformat(), database=identity,
                  revision=revision, transaction_read_only=conn.execute(text('SHOW transaction_read_only')).scalar_one(),
                  columns=columns, tables=tables)
baseline = json.loads((root / 'db-backups/trialshopy_db-20261124-091826-verified.verification.json').read_text())
report['matches_1448_baseline'] = tables == baseline['tables']
report['changed_since_1448'] = [t for t in sorted(set(tables) | set(baseline['tables'])) if tables.get(t) != baseline['tables'].get(t)]
target = root / 'docs' / sys.argv[1]
target.write_text(json.dumps(report, indent=2), encoding='utf-8')
print(json.dumps({k: v for k, v in report.items() if k not in ('columns', 'tables')}, indent=2))
engine.dispose()
