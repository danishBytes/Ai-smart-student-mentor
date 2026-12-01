"""Delete expired operational records (share links, credentials, rate-limit ledger).

Dry run by default. Never touches academic records, conversations, referrals or audit events.

    python -m app.commands.retention_cleanup            # report only
    python -m app.commands.retention_cleanup --apply    # delete

Refuses to modify `trialshopy_db` unless --allow-primary is given, so the primary database is only
changed by an explicit, approved operator action.
"""
import argparse

from app.core.database import SessionLocal, engine
from app.services import privacy_service


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--apply', action='store_true', help='Delete instead of reporting')
    parser.add_argument('--allow-primary', action='store_true', help='Permit --apply on trialshopy_db')
    parser.add_argument('--share-link-days', type=int)
    parser.add_argument('--credential-days', type=int)
    parser.add_argument('--mentor-request-days', type=int)
    args = parser.parse_args(argv)
    database = engine.url.database
    if args.apply and database == 'trialshopy_db' and not args.allow_primary:
        raise SystemExit('Refusing to modify trialshopy_db without --allow-primary.')
    db = SessionLocal()
    try:
        result = privacy_service.retention_cleanup(
            db, dry_run=not args.apply, share_link_days=args.share_link_days, credential_days=args.credential_days,
            mentor_request_days=args.mentor_request_days)
        if args.apply:
            db.commit()
        else:
            db.rollback()
    finally:
        db.close()
    print(f'database={database} {result}')


if __name__ == '__main__':
    main()
