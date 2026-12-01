import os
from uuid import uuid4
import pytest
from dotenv import load_dotenv
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker

load_dotenv()
# Select a disposable schema inside the development DB before importing the app.
# Never instantiate an application engine pointing at the primary database in tests.
_test_database = os.getenv('TRIALSHOPY_TEST_DATABASE', 'trialshopy_test_db')
if _test_database not in ('trialshopy_dev_db', 'trialshopy_test_db'):
    raise RuntimeError('Unsafe test database configuration')
_test_url = make_url(os.environ['DATABASE_URL']).set(database=_test_database)
if _test_url.host not in ('localhost', '127.0.0.1'):
    raise RuntimeError('Tests require a local database')
os.environ['DATABASE_URL'] = _test_url.render_as_string(hide_password=False)
# Unit tests must not load models in the real local engine at application startup.
os.environ['MENTOR_WARMUP'] = 'disabled'
os.environ['APP_ENV'] = 'test'  # Explicit trusted test process; production/unset execution stays disabled.

from app.main import app
from app.core.database import Base, get_db
from app.models.user import User
from app.models.role import Role
from app.core.security import create_access_token


DATABASE_URL = os.getenv("DATABASE_URL")

if not DATABASE_URL:
    raise RuntimeError("DATABASE_URL is missing")

TEST_DATABASE_URL = make_url(DATABASE_URL).set(
    database=_test_database
)

# --------------------------------------------------
# SAFETY CHECK
# --------------------------------------------------
# Ensure we never accidentally run tests against production data
if TEST_DATABASE_URL.database not in ('trialshopy_dev_db', 'trialshopy_test_db'):
    raise RuntimeError("Unsafe test database configuration")


TEST_SCHEMA = os.environ.setdefault('TRIALSHOPY_TEST_SCHEMA', 'pytest_' + uuid4().hex)
test_engine = create_engine(
    TEST_DATABASE_URL.update_query_dict({'options': f'-csearch_path={TEST_SCHEMA}'}),
    pool_pre_ping=True,
)

TestingSessionLocal = sessionmaker(
    bind=test_engine,
    autoflush=False,
    autocommit=False,
    join_transaction_mode="create_savepoint",
)


@pytest.fixture(scope="session", autouse=True)
def setup_test_database():
    control = create_engine(TEST_DATABASE_URL)
    with control.begin() as conn:
        conn.execute(text(f'CREATE SCHEMA "{TEST_SCHEMA}"'))
    try:
        Base.metadata.create_all(bind=test_engine)
        yield
    finally:
        test_engine.dispose()
        with control.begin() as conn:
            conn.execute(text(f'DROP SCHEMA "{TEST_SCHEMA}" CASCADE'))
        control.dispose()


@pytest.fixture
def db_session():
    connection = test_engine.connect()
    transaction = connection.begin()

    session = TestingSessionLocal(bind=connection)

    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()


# --------------------------------------------------
# SMART CLIENT FIXTURE
# --------------------------------------------------
@pytest.fixture
def client(db_session):
    # Save existing override (if any)
    previous_override = app.dependency_overrides.get(get_db)

    def override_get_db():
        yield db_session

    # Apply our test override
    app.dependency_overrides[get_db] = override_get_db

    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        # Restore previous state safely
        if previous_override is None:
            app.dependency_overrides.pop(get_db, None)
        else:
            app.dependency_overrides[get_db] = previous_override


@pytest.fixture
def test_user(db_session):
    role = Role(name="student")
    db_session.add(role)
    db_session.flush()

    user = User(
        full_name="Test Student",
        email="teststudent@example.com",
        hashed_password=None,
        is_active=True,
        is_verified=True,
        role_id=role.id,
    )

    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)

    return user


@pytest.fixture
def auth_headers(test_user):
    token = create_access_token(test_user)

    return {
        "Authorization": f"Bearer {token}"
    }


# --------------------------------------------------
# SECOND USER FIXTURE (Fixed)
# --------------------------------------------------
@pytest.fixture
def second_user(db_session, test_user):
    user = User(
        full_name="Second Student",
        email="secondstudent@example.com",
        hashed_password=None,
        is_active=True,
        is_verified=True,
        role_id=test_user.role_id,  # Reuse the role from test_user
    )

    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)

    return user


@pytest.fixture
def second_auth_headers(second_user):
    token = create_access_token(second_user)

    return {
        "Authorization": f"Bearer {token}"
    }

@pytest.fixture
def admin_user(db_session):
    role = Role(name="admin")
    db_session.add(role)
    db_session.flush()

    user = User(
        full_name="Test Admin",
        email="testadmin@example.com",
        hashed_password=None,
        is_active=True,
        is_verified=True,
        role_id=role.id,
    )

    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)

    return user


@pytest.fixture
def admin_auth_headers(admin_user):
    token = create_access_token(admin_user)

    return {
        "Authorization": f"Bearer {token}"
    }

@pytest.fixture
def super_admin_user(db_session):
    role = Role(name="super_admin")
    db_session.add(role)
    db_session.flush()

    user = User(
        full_name="Test Super Admin",
        email="testsuperadmin@example.com",
        hashed_password=None,
        is_active=True,
        is_verified=True,
        role_id=role.id,
    )

    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)

    return user


@pytest.fixture
def super_admin_auth_headers(super_admin_user):
    token = create_access_token(super_admin_user)

    return {
        "Authorization": f"Bearer {token}"
    }

@pytest.fixture(autouse=True)
def reset_rate_limits():
    # In-process limiter state must not leak between tests.
    from app.core import rate_limit
    rate_limit.reset()
    yield
    rate_limit.reset()
