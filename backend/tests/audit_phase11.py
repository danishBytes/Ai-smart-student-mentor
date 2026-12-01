"""Read-only application schema/configuration audit; never prints credentials/data."""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sqlalchemy import inspect, text
from alembic.config import Config
from alembic.script import ScriptDirectory
from app.core.database import engine, Base
import app.models

engine.echo = False
scripts = ScriptDirectory.from_config(Config('alembic.ini'))
print('Chain:', ' -> '.join(r.revision for r in reversed(list(scripts.walk_revisions()))))
with engine.connect() as conn:
    conn.execute(text('SET TRANSACTION READ ONLY'))
    current = conn.execute(text('SELECT version_num FROM alembic_version')).scalars().all()
    print('Application revisions:', current)
    print('Pending:', [r.revision for r in reversed(list(scripts.iterate_revisions('heads', current[0])))])
    inspector = inspect(conn)
    existing = set(inspector.get_table_names())
    print('Missing model tables:', sorted(set(Base.metadata.tables) - existing))
    for name in sorted(set(Base.metadata.tables) & existing):
        table = Base.metadata.tables[name]
        actual_columns = {c['name'] for c in inspector.get_columns(name)}
        expected_columns = set(table.columns.keys())
        actual_fk = {(tuple(f['constrained_columns']), f['referred_table'], tuple(f['referred_columns'])) for f in inspector.get_foreign_keys(name)}
        expected_fk = {(tuple(f.column_keys), next(iter(f.elements)).column.table.name, tuple(e.column.name for e in f.elements)) for f in table.foreign_key_constraints}
        actual_indexes = {i['name'] for i in inspector.get_indexes(name)}
        print(name, 'missing_columns=', sorted(expected_columns - actual_columns),
              'foreign_keys_match=', actual_fk == expected_fk,
              'missing_indexes=', sorted({i.name for i in table.indexes} - actual_indexes))
    conn.rollback()
for key in ('MENTOR_PROVIDER', 'MENTOR_API_KEY', 'MENTOR_MODEL', 'MENTOR_EMBEDDING_MODEL'):
    print(key, 'configured' if os.getenv(key) else 'missing')
