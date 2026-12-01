"""Print each local database's identity and Alembic revision (read-only).

Usage (from backend/):  ..\\backend-venv\\Scripts\\python.exe scripts\\db_identity.py
"""
import os

from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

load_dotenv('.env')
base = make_url(os.environ['DATABASE_URL'])
for name in ('trialshopy_test_db', 'trialshopy_dev_db', 'trialshopy_db'):
    engine = create_engine(base.set(database=name))
    try:
        with engine.connect() as connection:
            current = connection.execute(text('select current_database()')).scalar()
            try:
                revision = connection.execute(text('select version_num from alembic_version')).scalar()
            except Exception:
                revision = 'no alembic_version table'
            print(f'{name}: connected to {current}, revision {revision}')
    except Exception as error:
        print(f'{name}: unavailable ({type(error).__name__})')
    finally:
        engine.dispose()
