"""Supabase lock-down: row level security on every public table, no access for the anon/authenticated roles.

The application connects as the table owner (Supabase `postgres`), which bypasses RLS, so behaviour is
unchanged. If the Data API (PostgREST) is ever re-enabled, the project's public anon key can read nothing.
No policies are created on purpose: no client other than the backend should touch these tables.

Runs only on Supabase (an `auth` schema in this database plus the `anon` and `authenticated` roles); on plain
PostgreSQL (local development, CI) it does nothing, so restricted local runtime roles keep working.
"""
from alembic import op
from sqlalchemy import text

revision = 'e6b1a9c3d742'
down_revision = 'd4f901b36708'
branch_labels = depends_on = None

CLIENT_ROLES = ('anon', 'authenticated')


def _is_supabase(conn):
    roles = conn.execute(text("SELECT count(*) FROM pg_roles WHERE rolname IN ('anon', 'authenticated')")).scalar()
    schema = conn.execute(text("SELECT count(*) FROM pg_namespace WHERE nspname = 'auth'")).scalar()
    return roles == 2 and schema == 1


def _tables(conn):
    return conn.execute(text(
        "SELECT tablename, tableowner FROM pg_tables WHERE schemaname = 'public' ORDER BY tablename")).all()


def upgrade():
    conn = op.get_bind()
    if not _is_supabase(conn):
        return
    me, bypass = conn.execute(text(
        'SELECT current_user, rolbypassrls OR rolsuper FROM pg_roles WHERE rolname = current_user')).one()
    tables = _tables(conn)
    foreign = [name for name, owner in tables if owner != me]
    if foreign and not bypass:
        # Enabling RLS on a table we do not own would hide its rows from the application.
        raise RuntimeError(f'RLS lock-down refused: tables not owned by {me}: {", ".join(foreign)}')
    for name, _owner in tables:
        op.execute(f'ALTER TABLE public."{name}" ENABLE ROW LEVEL SECURITY')
    roles = ', '.join(CLIENT_ROLES)
    op.execute(f'REVOKE ALL ON ALL TABLES IN SCHEMA public FROM {roles}')
    op.execute(f'REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM {roles}')
    op.execute(f'REVOKE ALL ON ALL FUNCTIONS IN SCHEMA public FROM {roles}')
    op.execute(f'ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON TABLES FROM {roles}')
    op.execute(f'ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON SEQUENCES FROM {roles}')
    op.execute(f'ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON FUNCTIONS FROM {roles}')


def downgrade():
    conn = op.get_bind()
    if not _is_supabase(conn):
        return
    for name, _owner in _tables(conn):
        op.execute(f'ALTER TABLE public."{name}" DISABLE ROW LEVEL SECURITY')
