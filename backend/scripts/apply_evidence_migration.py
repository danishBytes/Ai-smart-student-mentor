"""Back up and apply the approved additive v2 evidence migration. No record deletion.

Run separately for each explicitly named local application database. Credentials are
passed to child processes through their environment only, never argv or reports.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from dotenv import load_dotenv
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url

ROOT = Path(__file__).resolve().parents[1]
HEAD, BASE = 'd4f901b36708', 'c3e8f0a25607'


def fingerprint(conn, columns):
    result = {}
    quote = conn.dialect.identifier_preparer.quote
    for table, names in columns.items():
        if table == 'alembic_version':
            continue
        selection = ','.join(quote(name) for name in names)
        rows = conn.execute(text(f'SELECT row_to_json(t)::text FROM (SELECT {selection} FROM public.{quote(table)}) t')).scalars()
        hashes = sorted(hashlib.sha256(row.encode()).hexdigest() for row in rows)
        result[table] = {'count': len(hashes), 'sha256': hashlib.sha256(''.join(hashes).encode()).hexdigest()}
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--database', choices=['trialshopy_db', 'trialshopy_dev_db'], required=True)
    args = parser.parse_args()
    load_dotenv(ROOT / '.env')
    url = make_url(os.environ['DATABASE_URL']).set(database=args.database)
    if url.host not in ('localhost', '127.0.0.1') or url.query.get('options'):
        raise RuntimeError('Only the explicitly named local public-schema database is permitted')
    engine = create_engine(url)
    with engine.connect() as conn:
        revision = conn.execute(text('SELECT version_num FROM alembic_version')).scalar_one()
        if revision == HEAD:
            print(f'{args.database}: already at {HEAD}; no changes')
            return
        if revision != BASE:
            raise RuntimeError('Unexpected starting revision; no changes made')
        active = conn.execute(text("SELECT count(*) FROM pg_stat_activity WHERE datname=current_database() AND pid<>pg_backend_pid() AND state='active'")).scalar_one()
        if active:
            raise RuntimeError('Other active database work found; retry when idle')
        columns = {table: [c['name'] for c in inspect(conn).get_columns(table)] for table in inspect(conn).get_table_names()}
        before = fingerprint(conn, columns)
    stamp = datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')
    backup = ROOT.parent / 'db-backups' / f'{args.database}-{stamp}-pre-rubric-v2.dump'
    backup.parent.mkdir(exist_ok=True)
    binary = Path('C:/Program Files/PostgreSQL/17/bin')
    env = dict(os.environ, PGHOST=url.host, PGPORT=str(url.port or 5432), PGUSER=url.username,
               PGPASSWORD=url.password or '', PGDATABASE=args.database)
    for command in ([str(binary / 'pg_dump.exe'), '-Fc', '--file', str(backup)],
                    [str(binary / 'pg_restore.exe'), '--list', str(backup)]):
        result = subprocess.run(command, env=env, capture_output=True)
        if result.returncode:
            raise RuntimeError('Backup or archive validation failed; migration not attempted')
    report = {'database': args.database, 'before_revision': revision, 'backup': str(backup),
              'backup_bytes': backup.stat().st_size, 'backup_sha256': hashlib.sha256(backup.read_bytes()).hexdigest(),
              'before': before}
    report_path = backup.with_suffix('.verification.json')
    report_path.write_text(json.dumps(report, indent=2))
    env['DATABASE_URL'] = url.render_as_string(hide_password=False)
    env['PGOPTIONS'] = '-c lock_timeout=5000 -c statement_timeout=60000'
    migration = subprocess.run([sys.executable, '-m', 'alembic', 'upgrade', HEAD], cwd=ROOT, env=env, capture_output=True)
    if migration.returncode:
        raise RuntimeError('Migration failed; backup retained. Inspect the database revision before retrying.')
    with engine.connect() as conn:
        after = fingerprint(conn, columns)
        report.update(after_revision=conn.execute(text('SELECT version_num FROM alembic_version')).scalar_one(),
                      existing_rows_unchanged=before == after, after=after)
    report_path.write_text(json.dumps(report, indent=2))
    if not report['existing_rows_unchanged']:
        raise RuntimeError('Concurrent changes or unexpected data differences detected; backup and fingerprints retained')
    print(f'{args.database}: {BASE} -> {HEAD}; all existing columns and rows unchanged; backup {backup.name} ({backup.stat().st_size} bytes)')
    engine.dispose()


if __name__ == '__main__':
    try:
        main()
    except Exception as error:
        print(f'Migration stopped: {type(error).__name__}: {str(error) if isinstance(error, RuntimeError) else "details suppressed to protect connection credentials"}')
        sys.exit(1)
