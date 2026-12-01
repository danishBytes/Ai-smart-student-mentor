"""Provision a local application role; preserve the migration credentials and all records."""
import json
import os
from pathlib import Path
import secrets

from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url


def main():
    root = Path(__file__).resolve().parents[1]
    target = root / '.env.runtime'
    if target.exists():
        raise RuntimeError('Runtime configuration already exists; no credentials rotated')
    load_dotenv(root / '.env')
    url = make_url(os.environ['DATABASE_URL'])
    if url.database != 'trialshopy_db' or url.host not in ('localhost', '127.0.0.1'):
        raise RuntimeError('Expected local trialshopy_db')
    backups = list((root.parent / 'db-backups').glob('trialshopy_db-*-verified.verification.json'))
    if not backups:
        raise RuntimeError('Run verify_primary.py first')
    report = json.loads(max(backups, key=lambda p: p.stat().st_mtime).read_text())
    if not report['existing_rows_unchanged'] or not Path(report['backup']).exists():
        raise RuntimeError('Verified backup required')
    role = 'trialshopy_runtime'
    password = secrets.token_hex(32)
    engine = create_engine(url, hide_parameters=True)
    with engine.begin() as conn:
        if conn.execute(text('SELECT 1 FROM pg_roles WHERE rolname=:role'), {'role': role}).scalar():
            raise RuntimeError('Role already exists; refusing to alter its credentials')
        conn.exec_driver_sql(f"CREATE ROLE {role} LOGIN PASSWORD '{password}' NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS")
        conn.exec_driver_sql(f'GRANT CONNECT ON DATABASE trialshopy_db TO {role}')
        conn.exec_driver_sql(f'GRANT USAGE ON SCHEMA public TO {role}')
        conn.exec_driver_sql(f'GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO {role}')
        conn.exec_driver_sql(f'REVOKE INSERT, UPDATE, DELETE ON public.alembic_version FROM {role}')
        conn.exec_driver_sql(f'GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO {role}')
        conn.exec_driver_sql(f'ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO {role}')
        conn.exec_driver_sql(f'ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT USAGE, SELECT ON SEQUENCES TO {role}')
    runtime = url.set(username=role, password=password)
    limited = create_engine(runtime, hide_parameters=True)
    with limited.connect() as conn:
        flags = conn.execute(text('SELECT rolsuper OR rolcreatedb OR rolcreaterole OR rolbypassrls FROM pg_roles WHERE rolname=current_user')).scalar_one()
        can_create = conn.execute(text("SELECT has_schema_privilege(current_user, 'public', 'CREATE')")).scalar_one()
        if flags or can_create:
            raise RuntimeError('Role privileges exceed runtime policy; configuration not activated')
        conn.execute(text('SELECT id FROM users LIMIT 1'))
        conn.execute(text('SELECT version_num FROM alembic_version')).scalar_one()
    target.write_text('DATABASE_URL=' + runtime.render_as_string(hide_password=False) + '\n', encoding='utf-8')
    limited.dispose()
    engine.dispose()
    print('Restricted runtime role verified. Credentials saved only in ignored backend/.env.runtime. Start with python run_server.py.')


if __name__ == '__main__':
    try:
        main()
    except Exception as error:
        print(f'Runtime setup stopped: {type(error).__name__}; details suppressed to protect credentials')
        raise SystemExit(1)
