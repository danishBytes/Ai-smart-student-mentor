"""One-time bootstrap of the first super administrator.

    python -m app.commands.create_super_admin

Runs only from the server shell (there is no HTTP route for this). It refuses to run when a
super administrator already exists; use `python -m app.commands.staff_access` for recovery.
The password is read without echo (or from an explicitly selected credentials file), checked
against the staff password policy and stored only as an Argon2 hash. Nothing secret is printed.

For unattended bootstrap, pass --env-file, --expected-host, --expected-database and
--credentials-from-env-file. The file must contain SUPERADMIN_FULL_NAME,
SUPERADMIN_USERNAME and SUPERADMIN_PASSWORD; SUPERADMIN_CONTACT_EMAIL is optional.
No credentials are accepted as command-line arguments or copied into the process environment.
"""
import sys
import argparse
import os
import warnings
from getpass import getpass
from getpass import GetPassWarning


def prompt_password(full_name, username):
    from app.services import staff_account_service as staff

    for _ in range(3):
        password = getpass(f'Password (at least {staff.MIN_STAFF_PASSWORD} characters, three of: lowercase, '
                           'uppercase, digit, symbol): ')
        problems = staff.password_problems(password, username=username, full_name=full_name)
        if problems:
            print('Password needs ' + '; '.join(problems) + '.')
            continue
        if getpass('Confirm password: ') != password:
            print('Passwords do not match.')
            continue
        return password
    return None


def create_super_admin(credentials=None):
    from app.core.database import SessionLocal, engine
    from app.services import staff_account_service as staff

    db = SessionLocal()
    try:
        print('\n=== Trialshopy super administrator bootstrap ===')
        print(f'Database: {engine.url.database} on {engine.url.host}\n')
        if staff.super_admin_count(db):
            print('A super administrator already exists. Nothing was changed.')
            print('For a lost password or a missing username, use: python -m app.commands.staff_access --help')
            return 1
        full_name = credentials['full_name'] if credentials else input('Full name: ').strip()
        username = credentials['username'] if credentials else input('Username (for example superadmin_firstname): ').strip().lower()
        try:
            username = staff.normalize_username(username)
        except staff.StaffAccountError as error:
            print(error)
            return 1
        email = credentials.get('email') if credentials else input('Contact email (optional, not used for sign-in): ').strip() or None
        password = credentials['password'] if credentials else prompt_password(full_name, username)
        if password is None:
            print('No account was created.')
            return 1
        user = staff.bootstrap_super_admin(db, full_name=full_name, username=username, password=password, email=email)
        db.commit()
        print(f'\nSuper administrator "{user.username}" created. Sign in at /staff/login.')
        return 0
    except staff.StaffAccountError as error:
        db.rollback()
        print(f'No account was created: {error}')
        return 1
    except Exception as error:
        db.rollback()
        print(f'No account was created: {type(error).__name__}')
        return 1
    finally:
        db.close()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--env-file', help='Explicit database configuration file')
    parser.add_argument('--credentials-from-env-file', action='store_true',
                        help='Read SUPERADMIN_* credentials from the explicit env file instead of prompting')
    parser.add_argument('--expected-host', help='Required database host when selecting an environment file')
    parser.add_argument('--expected-database', help='Required database name when selecting an environment file')
    args = parser.parse_args(argv)
    credentials = None
    if args.credentials_from_env_file and not args.env_file:
        parser.error('--credentials-from-env-file requires --env-file')
    if args.env_file:
        from dotenv import dotenv_values
        from sqlalchemy.engine import make_url

        if not args.expected_host or not args.expected_database:
            parser.error('--env-file requires --expected-host and --expected-database')
        values = dotenv_values(args.env_file)
        candidates = [values[key] for key in ('DATABASE_URL', 'SUPABASE_DB_URL') if values.get(key)]
        if len(candidates) != 1:
            parser.error('Environment file must define exactly one of DATABASE_URL or SUPABASE_DB_URL')
        try:
            url = make_url(candidates[0])
        except Exception:
            parser.error('Invalid database URL')
        if url.host != args.expected_host or url.database != args.expected_database:
            parser.error('Database target does not match the expected host and database')
        if url.drivername not in ('postgres', 'postgresql', 'postgresql+psycopg'):
            parser.error('Bootstrap requires a PostgreSQL database')
        if args.credentials_from_env_file:
            required = ('SUPERADMIN_FULL_NAME', 'SUPERADMIN_USERNAME', 'SUPERADMIN_PASSWORD')
            if any(not values.get(key) for key in required):
                parser.error('Environment file must define SUPERADMIN_FULL_NAME, SUPERADMIN_USERNAME and SUPERADMIN_PASSWORD')
            credentials = dict(full_name=values['SUPERADMIN_FULL_NAME'], username=values['SUPERADMIN_USERNAME'],
                               password=values['SUPERADMIN_PASSWORD'], email=values.get('SUPERADMIN_CONTACT_EMAIL'))
        if url.host not in ('localhost', '127.0.0.1', '::1'):
            if url.query.get('sslmode', 'require') not in ('require', 'verify-ca', 'verify-full'):
                parser.error('Remote bootstrap requires TLS')
            url = url.update_query_dict({'sslmode': url.query.get('sslmode', 'require')})
        os.environ['DATABASE_URL'] = url.set(drivername='postgresql+psycopg').render_as_string(hide_password=False)
    elif args.expected_host or args.expected_database:
        parser.error('Target assertions require --env-file')
    # Never let getpass fall back to an echoed password on a noninteractive console.
    with warnings.catch_warnings():
        warnings.simplefilter('error', GetPassWarning)
        return create_super_admin(credentials) if credentials is not None else create_super_admin()


if __name__ == '__main__':
    sys.exit(main())
