"""Emergency staff access recovery, run from the server shell only.

    python -m app.commands.staff_access list
    python -m app.commands.staff_access assign-username --email person@example.com --username admin_name
    python -m app.commands.staff_access reset-password --username admin_name

`assign-username` gives an existing staff account (created before username sign-in existed) a
username. `reset-password` sets a new password typed by the operator (never printed) and signs
the account out everywhere. Every action is written to the audit log with channel "cli".
Shell access to the server is the authorisation for these commands, which is why they are not
exposed over HTTP.
"""
import argparse
import sys
from getpass import getpass

from sqlalchemy import func

from app.core import audit
from app.core.database import SessionLocal, engine
from app.core.security import hash_password
from app.models.role import Role
from app.models.user import User
from app.services import staff_account_service as staff


def staff_query(db):
    return db.query(User).join(Role).filter(Role.name.in_(staff.STAFF_ROLES))


def list_staff(db, _args):
    for user in staff_query(db).order_by(Role.name, User.created_at):
        print(f'{user.role.name:12} {user.username or "(no username)":28} {"active" if user.is_active else "inactive":9} '
              f'{user.full_name}')
    return 0


def assign_username(db, args):
    user = staff_query(db).filter(func.lower(User.email) == args.email.strip().lower()).with_for_update().first()
    if user is None:
        print('No staff account has that email address.')
        return 1
    username = staff.normalize_username(args.username)
    if staff.username_taken(db, username, exclude=user.id):
        print('That username is already in use.')
        return 1
    previous = user.username
    user.username = username
    audit.record(db, None, 'staff.username_assigned', subject_user_id=user.id, channel='cli', previous=previous,
                 username=username)
    db.commit()
    print(f'{user.role.name} account now signs in as "{username}".')
    return 0


def reset_password(db, args):
    user = staff_query(db).filter(User.username == args.username.strip().lower()).with_for_update().first()
    if user is None:
        print('No staff account has that username.')
        return 1
    password = getpass('New password: ')
    staff.check_password(password, username=user.username, full_name=user.full_name)
    if getpass('Confirm password: ') != password:
        print('Passwords do not match. Nothing was changed.')
        return 1
    user.hashed_password = hash_password(password)
    user.must_change_password = False
    user.is_active = True if args.reactivate else user.is_active
    staff.revoke_sessions(db, user.id)
    audit.record(db, None, 'staff.emergency_password_reset', subject_user_id=user.id, channel='cli',
                 reactivated=True if args.reactivate else None)
    db.commit()
    print(f'Password for "{user.username}" was reset and all sessions were signed out.')
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(prog='python -m app.commands.staff_access', description=__doc__.split('\n')[0])
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('list', help='List staff accounts and usernames')
    assign = commands.add_parser('assign-username', help='Give an existing staff account a username')
    assign.add_argument('--email', required=True)
    assign.add_argument('--username', required=True)
    reset = commands.add_parser('reset-password', help='Set a new password for a staff account')
    reset.add_argument('--username', required=True)
    reset.add_argument('--reactivate', action='store_true', help='Also reactivate a deactivated account')
    args = parser.parse_args(argv)
    print(f'Database: {engine.url.database} on {engine.url.host}')
    db = SessionLocal()
    try:
        return {'list': list_staff, 'assign-username': assign_username, 'reset-password': reset_password}[args.command](db, args)
    except staff.StaffAccountError as error:
        db.rollback()
        print(f'Nothing was changed: {error}')
        return 1
    finally:
        db.close()


if __name__ == '__main__':
    sys.exit(main())
