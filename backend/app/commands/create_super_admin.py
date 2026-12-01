"""One-time bootstrap of the first super administrator.

    python -m app.commands.create_super_admin

Runs only from the server shell (there is no HTTP route for this). It refuses to run when a
super administrator already exists; use `python -m app.commands.staff_access` for recovery.
The password is read without echo, checked against the staff password policy and stored only
as an Argon2 hash. Nothing secret is printed.
"""
import sys
from getpass import getpass

from app.core.database import SessionLocal, engine
from app.services import staff_account_service as staff


def prompt_password(full_name, username):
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


def create_super_admin():
    db = SessionLocal()
    try:
        print('\n=== Trialshopy super administrator bootstrap ===')
        print(f'Database: {engine.url.database} on {engine.url.host}\n')
        if staff.super_admin_count(db):
            print('A super administrator already exists. Nothing was changed.')
            print('For a lost password or a missing username, use: python -m app.commands.staff_access --help')
            return 1
        full_name = input('Full name: ').strip()
        username = input('Username (for example superadmin_firstname): ').strip().lower()
        try:
            username = staff.normalize_username(username)
        except staff.StaffAccountError as error:
            print(error)
            return 1
        email = input('Contact email (optional, not used for sign-in): ').strip() or None
        password = prompt_password(full_name, username)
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


if __name__ == '__main__':
    sys.exit(create_super_admin())
