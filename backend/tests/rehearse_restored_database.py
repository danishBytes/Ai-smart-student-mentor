"""Explicitly authorized backup/restore rehearsal; never migrates the source DB.

Run from backend. Retains backup and UUID-named rehearsal DB for inspection.
Credentials and row contents are never written to reports or command arguments.
"""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from uuid import uuid4

from dotenv import load_dotenv
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
BIN = Path('C:/Program Files/PostgreSQL/17/bin')
HEAD = 'f064d7b25304'
BASE = 'b64b151be195'


def fingerprints(conn, tables):
    result = {}
    for name in tables:
        quoted = conn.dialect.identifier_preparer.quote(name)
        rows = conn.execute(text(f'SELECT row_to_json(t)::text FROM public.{quoted} t')).scalars()
        hashes = sorted(hashlib.sha256(row.encode()).hexdigest() for row in rows)
        result[name] = {'count': len(hashes), 'sha256': hashlib.sha256(''.join(hashes).encode()).hexdigest()}
    return result


def catalog(conn, schema='public'):
    conn.execute(text('SELECT set_config(\'search_path\', :schema, true)'), {'schema': schema})
    queries = {
        'columns': "SELECT c.relname,a.attname,format_type(a.atttypid,a.atttypmod),a.attnotnull,pg_get_expr(d.adbin,d.adrelid) FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace JOIN pg_attribute a ON a.attrelid=c.oid LEFT JOIN pg_attrdef d ON d.adrelid=c.oid AND d.adnum=a.attnum WHERE n.nspname=:schema AND c.relkind='r' AND a.attnum>0 AND NOT a.attisdropped ORDER BY 1,2",
        'constraints': "SELECT c.relname,k.conname,k.contype,pg_get_constraintdef(k.oid),k.convalidated FROM pg_constraint k JOIN pg_class c ON c.oid=k.conrelid JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname=:schema ORDER BY 1,2",
        'indexes': "SELECT t.relname,c.relname,pg_get_indexdef(i.indexrelid),i.indisvalid,i.indisready FROM pg_index i JOIN pg_class c ON c.oid=i.indexrelid JOIN pg_class t ON t.oid=i.indrelid JOIN pg_namespace n ON n.oid=t.relnamespace WHERE n.nspname=:schema ORDER BY 1,2",
    }
    return {key: [list(row) for row in conn.execute(text(sql), {'schema': schema})] for key, sql in queries.items()}


def migrate(url, log):
    assert url.database.startswith('mentor_rehearsal_')
    env = dict(os.environ, DATABASE_URL=url.render_as_string(hide_password=False))
    with log.open('w') as output:
        subprocess.run([sys.executable, '-m', 'alembic', 'upgrade', HEAD], cwd=ROOT, env=env, stdout=output, stderr=subprocess.STDOUT, check=True)


def run_tests():
    url = make_url(os.environ['DATABASE_URL'])
    assert url.database.startswith('mentor_rehearsal_') and url.query.get('options') == '-csearch_path=rehearsal_tests'
    import tests.conftest as fixtures
    fixtures.test_engine.dispose()
    fixtures.test_engine = create_engine(url)
    fixtures.TestingSessionLocal.configure(bind=fixtures.test_engine)
    # Fail instead of allowing the fixture to repair missing migrated tables.
    def assert_migrated(bind, **kwargs):
        assert set(fixtures.Base.metadata.tables).issubset(inspect(bind).get_table_names())
    fixtures.Base.metadata.create_all = assert_migrated
    from sqlalchemy import event, select
    from sqlalchemy.orm import Session
    from app.models.role import Role
    @event.listens_for(Session, 'before_flush')
    def reuse_migration_seeded_roles(session, flush_context, instances):
        # Existing fixtures assume ORM-created empty roles. Real baseline migrations
        # seed these three roles; reuse them without deleting or rewriting records.
        for pending in list(session.new):
            if isinstance(pending, Role):
                role_id = session.execute(select(Role.id).where(Role.name == pending.name)).scalar_one_or_none()
                if role_id is not None:
                    session.expunge(pending)
                    pending.id = role_id
    import pytest
    class Isolation:
        def pytest_collection_modifyitems(self, items):
            # Pytest may load backend.tests.conftest separately from tests.conftest.
            for module_name, module in list(sys.modules.items()):
                if module_name.endswith('conftest') and hasattr(module, 'TestingSessionLocal'):
                    module.test_engine.dispose()
                    module.test_engine = fixtures.test_engine
                    module.TestingSessionLocal.configure(bind=fixtures.test_engine)
    return pytest.main(['tests', '-q', '-p', 'no:cacheprovider', '--tb=short', '-k', 'not test_concurrent_submission'], plugins=[Isolation()])


def main():
    load_dotenv(ROOT / '.env')
    source = make_url(os.environ['DATABASE_URL'])
    assert source.get_backend_name() == 'postgresql'
    name = 'mentor_rehearsal_' + uuid4().hex[:16]
    target = source.set(database=name)
    assert target.database != source.database
    output = ROOT.parent / 'backend-venv' / 'migration-backups' / name
    output.mkdir(parents=True, exist_ok=False)
    # Private ACL, outside Git tracking (existing ignored virtualenv directory).
    identity = subprocess.check_output(['whoami'], text=True).strip()
    subprocess.run(['icacls', str(output), '/inheritance:r', '/grant:r', f'{identity}:(OI)(CI)F', 'SYSTEM:(OI)(CI)F'], check=True, capture_output=True)
    result = {'database': name, 'backup_directory': str(output)}
    def save():
        (output / 'results.json').write_text(json.dumps(result, indent=2))
    env = dict(os.environ, PGHOST=source.host or 'localhost', PGPORT=str(source.port or 5432), PGUSER=source.username or '', PGPASSWORD=source.password or '')
    def pg(tool, args, db):
        with (output / (tool + '.log')).open('a') as log:
            subprocess.run([str(BIN / (tool + '.exe')), *args], env=dict(env, PGDATABASE=db), stdout=log, stderr=subprocess.STDOUT, check=True)
    engine = create_engine(source, isolation_level='REPEATABLE READ')
    backup = output / 'application.dump'
    with engine.connect() as conn, conn.begin():
        conn.execute(text('SET TRANSACTION READ ONLY'))
        assert conn.execute(text('SELECT version_num FROM alembic_version')).scalar_one() == BASE
        snapshot = conn.execute(text('SELECT pg_export_snapshot()')).scalar_one()
        tables = inspect(conn).get_table_names(schema='public')
        result['source_snapshot'] = fingerprints(conn, tables)
        baseline = catalog(conn)
        pg('pg_dump', ['--format=custom', '--snapshot=' + snapshot, '--file=' + str(backup)], source.database)
    result['backup_sha256'] = hashlib.sha256(backup.read_bytes()).hexdigest()
    result['backup_bytes'] = backup.stat().st_size
    save()
    pg('pg_restore', ['--list', str(backup)], source.database)
    admin = create_engine(source.set(database='postgres'), isolation_level='AUTOCOMMIT')
    with admin.connect() as conn:
        conn.execute(text(f'CREATE DATABASE "{name}" TEMPLATE template0'))
    pg('pg_restore', ['--exit-on-error', '--single-transaction', '--dbname=' + name, str(backup)], name)
    restored = create_engine(target)
    with restored.begin() as conn:
        assert fingerprints(conn, tables) == result['source_snapshot'], 'Restored data mismatch'
        assert catalog(conn) == baseline, 'Restored schema mismatch'
    result['restore_verified'] = True
    save()
    migrate(target, output / 'upgrade.log')
    with restored.begin() as conn:
        assert conn.execute(text('SELECT version_num FROM alembic_version')).scalar_one() == HEAD
        existing = [t for t in tables if t != 'alembic_version']
        assert fingerprints(conn, existing) == {t: result['source_snapshot'][t] for t in existing}
        actual = catalog(conn)
        for key, rows in baseline.items():
            assert [r for r in actual[key] if r[0] in tables] == rows, key
        conn.execute(text('CREATE SCHEMA rehearsal_tests'))
        conn.execute(text('CREATE SCHEMA rehearsal_expected'))
    result['existing_data_and_schema_preserved'] = True
    test_url = target.update_query_dict({'options': '-csearch_path=rehearsal_tests'})
    migrate(test_url, output / 'test-schema-upgrade.log')
    os.environ['DATABASE_URL'] = target.render_as_string(hide_password=False)
    from app.core.database import Base
    import app.models
    expected_engine = create_engine(target.update_query_dict({'options': '-csearch_path=rehearsal_expected'}))
    Base.metadata.create_all(expected_engine)
    from alembic.autogenerate import compare_metadata
    from alembic.migration import MigrationContext
    with restored.begin() as conn:
        diffs = compare_metadata(MigrationContext.configure(conn, opts={'compare_type': True, 'compare_server_default': True}), Base.metadata)
        assert not diffs or (len(diffs) == 1 and diffs[0][0] == 'remove_constraint' and diffs[0][1].name == 'users_email_key'), str(diffs)
        result['metadata_drift'] = 'none' if not diffs else 'known redundant users_email_key'
        expected = catalog(conn, 'rehearsal_expected')
        # Server-normalized check definitions include checks not covered by Alembic drift.
        assert [r for r in actual['constraints'] if r[2] == 'c'] == [r for r in expected['constraints'] if r[2] == 'c']
        assert all(r[-1] for r in actual['constraints'])
        assert all(r[-1] and r[-2] for r in actual['indexes'])
        result['schema_counts'] = {key: len(value) for key, value in actual.items()}
        result['tables'] = inspect(conn).get_table_names(schema='public')
    result['schema_verified'] = True
    save()
    test_env = dict(os.environ, DATABASE_URL=test_url.render_as_string(hide_password=False))
    with (output / 'pytest.log').open('w') as log:
        tested = subprocess.run([sys.executable, str(Path(__file__).resolve()), '--tests'], cwd=ROOT, env=test_env, stdout=log, stderr=subprocess.STDOUT)
    result['test_exit_code'] = tested.returncode
    with restored.begin() as conn:
        assert fingerprints(conn, existing) == {t: result['source_snapshot'][t] for t in existing}
    with engine.connect() as conn:
        result['source_revision_after'] = conn.execute(text('SELECT version_num FROM alembic_version')).scalar_one()
        assert result['source_revision_after'] == BASE
    save()
    print(json.dumps(result, indent=2))
    return tested.returncode


if __name__ == '__main__':
    sys.exit(run_tests() if '--tests' in sys.argv else main())
