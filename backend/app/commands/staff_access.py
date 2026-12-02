"""Emergency staff access recovery, run from the server shell only.

    python -m app.commands.staff_access list
    python -m app.commands.staff_access assign-username --email person@example.com --username admin_name
    python -m app.commands.staff_access reset-password --username admin_name
    python -m app.commands.staff_access sync-super-admin --database trialshopy_db [--env-file .env] [--dry-run]

`assign-username` gives an existing staff account (created before username sign-in existed) a
username. `reset-password` sets a new password typed by the operator (never printed) and signs
the account out everywhere. `sync-super-admin` makes the one super administrator sign in with
SUPERADMIN_USERNAME / SUPERADMIN_PASSWORD from the environment (or --env-file): it creates the account
when none exists, otherwise renames and re-passwords the existing one, so editing those settings never
produces a second super administrator. It is idempotent and prints no secrets. Every action is written to the audit log with channel "cli".
Shell access to the server is the authorisation for these commands, which is why they are not
exposed over HTTP.
"""
import argparse
import sys
import os
from getpass import getpass

from dotenv import dotenv_values

from sqlalchemy import func

from app.core import audit
from app.core.database import SessionLocal, engine
from app.core.security import hash_password, verify_password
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


def super_admin_settings(args):
    values = dotenv_values(args.env_file) if args.env_file else os.environ
    def setting(name):
        return (values.get(name) or '').strip()
    return setting('SUPERADMIN_USERNAME'), values.get('SUPERADMIN_PASSWORD') or '', setting(
        'SUPERADMIN_FULL_NAME'), setting('SUPERADMIN_CONTACT_EMAIL') or None


def sync_super_admin(db, args):
    if engine.url.database != args.database:
        print(f'Refusing: the connection points at "{engine.url.database}", not "{args.database}". Nothing was changed.')
        return 1
    username, password, full_name, email = super_admin_settings(args)
    if not username or not password:
        print('SUPERADMIN_USERNAME and SUPERADMIN_PASSWORD must both be set. Nothing was changed.')
        return 1
    username = staff.normalize_username(username)
    # Serialize with bootstrap and other syncs on the role row.
    db.query(Role).filter_by(name='super_admin').with_for_update().first()
    admins = staff_query(db).filter(Role.name == 'super_admin').order_by(User.created_at).with_for_update().all()
    if not admins:
        staff.check_password(password, username=username, full_name=full_name)
        if args.dry_run:
            print(f'Dry run: would create super administrator "{username}". Nothing was changed.')
            return 0
        staff.bootstrap_super_admin(db, full_name=full_name or username, username=username, password=password,
                                    email=email)
        db.commit()
        print(f'Super administrator "{username}" created.')
        return 0
    matching = [user for user in admins if user.username == username]
    if matching:
        user = matching[0]
    elif len(admins) == 1:
        user = admins[0]
    else:
        print(f'{len(admins)} super administrators exist and none is "{username}"; refusing to guess which one to '
              'change. Use assign-username / reset-password instead. Nothing was changed.')
        return 1
    staff.check_password(password, username=username, full_name=user.full_name)
    if user.username != username and staff.username_taken(db, username, exclude=user.id):
        print(f'The username "{username}" belongs to another account. Nothing was changed.')
        return 1
    rename = user.username != username
    new_password = not (user.hashed_password and verify_password(password, user.hashed_password))
    reactivate = not user.is_active
    changes = [label for label, flag in (('username', rename), ('password', new_password),
                                         ('reactivate', reactivate)) if flag]
    if not changes:
        print(f'Super administrator "{username}" already matches the settings. Nothing was changed.')
        return 0
    if args.dry_run:
        print(f'Dry run: would update super administrator "{user.username}": {", ".join(changes)}. Nothing was changed.')
        return 0
    previous = user.username
    user.username = username
    if new_password:
        user.hashed_password = hash_password(password)
    user.must_change_password = False
    user.is_active = True
    staff.revoke_sessions(db, user.id)
    audit.record(db, None, 'staff.super_admin_synced', subject_user_id=user.id, channel='cli',
                 previous_username=previous if rename else None, password_changed=new_password or None,
                 reactivated=reactivate or None)
    db.commit()
    print(f'Super administrator now signs in as "{username}" ({", ".join(changes)} updated); '
          'all of its sessions were signed out.')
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
    sync = commands.add_parser('sync-super-admin', help='Make the super administrator match SUPERADMIN_* settings')
    sync.add_argument('--database', required=True, help='Name of the database the connection must point at')
    sync.add_argument('--env-file', help='Read SUPERADMIN_* from this file instead of the environment')
    sync.add_argument('--dry-run', action='store_true')
    args = parser.parse_args(argv)
    print(f'Database: {engine.url.database} on {engine.url.host}')
    db = SessionLocal()
    try:
        return {'list': list_staff, 'assign-username': assign_username, 'reset-password': reset_password,
                'sync-super-admin': sync_super_admin}[args.command](db, args)
    except staff.StaffAccountError as error:
        db.rollback()
        print(f'Nothing was changed: {error}')
        return 1
    finally:
        db.close()


if __name__ == '__main__':
    sys.exit(main())
