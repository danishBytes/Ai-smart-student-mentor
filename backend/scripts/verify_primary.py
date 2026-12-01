"""Read-only primary database readiness, privilege and backup verification."""
import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path
import subprocess

from dotenv import load_dotenv
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url

from apply_evidence_migration import fingerprint


def main():
    root = Path(__file__).resolve().parents[1]
    load_dotenv(root / '.env')
    url = make_url(os.environ['DATABASE_URL']).set(database='trialshopy_db')
    if url.host not in ('localhost', '127.0.0.1') or url.query.get('options'):
        raise RuntimeError('Expected local primary public schema')
    engine = create_engine(url)
    with engine.connect() as conn:
        conn.execute(text('SET TRANSACTION READ ONLY'))
        revision = conn.execute(text('SELECT version_num FROM alembic_version')).scalar_one()
        privileges = dict(conn.execute(text('SELECT rolsuper, rolcreatedb, rolcreaterole, rolbypassrls FROM pg_roles WHERE rolname=current_user')).mappings().one())
        columns = {t: [c['name'] for c in inspect(conn).get_columns(t)] for t in inspect(conn).get_table_names(schema='public')}
        before = fingerprint(conn, columns)
    stamp = datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')
    backup = root.parent / 'db-backups' / f'trialshopy_db-{stamp}-verified.dump'
    binary = Path('C:/Program Files/PostgreSQL/17/bin')
    env = dict(os.environ, PGHOST=url.host, PGPORT=str(url.port or 5432), PGUSER=url.username,
               PGPASSWORD=url.password or '', PGDATABASE='trialshopy_db')
    for command in ([str(binary / 'pg_dump.exe'), '-Fc', '--file', str(backup)],
                    [str(binary / 'pg_restore.exe'), '--list', str(backup)]):
        result = subprocess.run(command, env=env, capture_output=True)
        if result.returncode:
            raise RuntimeError('Backup validation failed; details suppressed')
    with engine.connect() as conn:
        conn.execute(text('SET TRANSACTION READ ONLY'))
        after = fingerprint(conn, columns)
    report = dict(database='trialshopy_db', revision=revision, privileges=privileges,
                  existing_rows_unchanged=before == after, tables=before,
                  backup=str(backup), backup_bytes=backup.stat().st_size,
                  backup_sha256=hashlib.sha256(backup.read_bytes()).hexdigest())
    backup.with_suffix('.verification.json').write_text(json.dumps(report, indent=2))
    print(json.dumps({k: v for k, v in report.items() if k != 'tables'}, indent=2))
    engine.dispose()


if __name__ == '__main__':
    try:
        main()
    except Exception as error:
        print(f'Verification failed: {type(error).__name__}; connection details suppressed')
        raise SystemExit(1)
