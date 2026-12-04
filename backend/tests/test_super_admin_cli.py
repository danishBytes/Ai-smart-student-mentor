"""Explicit bootstrap target selection must fail closed before provisioning."""
from unittest.mock import patch

import pytest

from app.commands import create_super_admin as command


def test_explicit_supabase_target_uses_existing_service_entrypoint(monkeypatch):
    monkeypatch.setenv('DATABASE_URL', 'postgresql+psycopg://localhost/local')
    values = {'SUPABASE_DB_URL': 'postgresql://db.example/postgres',
              'SUPERADMIN_PASSWORD': 'must-not-be-loaded'}
    with patch('dotenv.dotenv_values', return_value=values), patch.object(
            command, 'create_super_admin', return_value=0) as bootstrap:
        assert command.main(['--env-file', 'config', '--expected-host', 'db.example',
                             '--expected-database', 'postgres']) == 0
        bootstrap.assert_called_once_with()
    import os
    assert os.environ['DATABASE_URL'] == 'postgresql+psycopg://db.example/postgres?sslmode=require'
    assert os.environ.get('SUPERADMIN_PASSWORD') != 'must-not-be-loaded'


@pytest.mark.parametrize('values,args', [
    ({'SUPABASE_DB_URL': 'postgresql://wrong.example/postgres'},
     ['--expected-host', 'db.example', '--expected-database', 'postgres']),
    ({'SUPABASE_DB_URL': 'postgresql://db.example/wrong'},
     ['--expected-host', 'db.example', '--expected-database', 'postgres']),
    ({}, ['--expected-host', 'db.example', '--expected-database', 'postgres']),
    ({'DATABASE_URL': 'postgresql://db.example/postgres',
      'SUPABASE_DB_URL': 'postgresql://db.example/postgres'},
     ['--expected-host', 'db.example', '--expected-database', 'postgres']),
    ({'SUPABASE_DB_URL': 'postgresql://db.example/postgres'}, []),
])
def test_invalid_target_never_starts_bootstrap(values, args):
    with patch('dotenv.dotenv_values', return_value=values), patch.object(
            command, 'create_super_admin') as bootstrap:
        with pytest.raises(SystemExit) as error:
            command.main(['--env-file', 'config', *args])
        assert error.value.code == 2
        bootstrap.assert_not_called()


def test_file_credentials_require_explicit_file():
    with patch.object(command, 'create_super_admin') as bootstrap, pytest.raises(SystemExit):
        command.main(['--credentials-from-env-file'])
    bootstrap.assert_not_called()


def test_file_credentials_are_passed_only_to_bootstrap(monkeypatch, capsys):
    monkeypatch.setenv('DATABASE_URL', 'postgresql+psycopg://localhost/local')
    values = dict(SUPABASE_DB_URL='postgresql://db.example/postgres',
                  SUPERADMIN_FULL_NAME='Test Owner', SUPERADMIN_USERNAME='test_owner',
                  SUPERADMIN_PASSWORD='test-secret-not-printed')
    with patch('dotenv.dotenv_values', return_value=values), patch.object(
            command, 'create_super_admin', return_value=0) as bootstrap:
        assert command.main(['--env-file', 'config', '--expected-host', 'db.example',
                             '--expected-database', 'postgres', '--credentials-from-env-file']) == 0
    assert bootstrap.call_args.args[0]['password'] == values['SUPERADMIN_PASSWORD']
    assert values['SUPERADMIN_PASSWORD'] not in capsys.readouterr().out


@pytest.mark.parametrize('url,credentials', [
    ('postgresql://db.example/postgres', True),
    ('postgresql://db.example/postgres?sslmode=disable', False),
    ('sqlite:///postgres', False),
])
def test_missing_credentials_or_insecure_target_refused(url, credentials):
    with patch('dotenv.dotenv_values', return_value={'SUPABASE_DB_URL': url}), patch.object(
            command, 'create_super_admin') as bootstrap, pytest.raises(SystemExit):
        command.main(['--env-file', 'config', '--expected-host', 'db.example',
                      '--expected-database', 'postgres'] +
                     (['--credentials-from-env-file'] if credentials else []))
    bootstrap.assert_not_called()
