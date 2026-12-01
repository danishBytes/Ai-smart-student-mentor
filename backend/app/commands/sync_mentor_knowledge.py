"""Index the curated catalog (careers, learning resources) as AI Mentor knowledge documents.

Run from backend:
  python -m app.commands.sync_mentor_knowledge --dry-run   # preview, no provider calls, no writes
  python -m app.commands.sync_mentor_knowledge             # embed and save (needs MENTOR_* config)

Only local databases are accepted. Admin-authored Mentor documents are never modified.
"""
import argparse
import os
from dotenv import load_dotenv
from fastapi import HTTPException
from sqlalchemy.engine import make_url


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--dry-run', action='store_true', help='show what would change without embedding or writing')
    args = parser.parse_args(argv)
    load_dotenv()
    url = make_url(os.environ['DATABASE_URL'])
    if url.host not in ('localhost', '127.0.0.1'):
        print('Refusing to sync: only local databases are allowed.')
        return 2

    from app.core.database import SessionLocal
    from app.services.mentor_provider import configuration_status, get_provider
    from app.services import mentor_knowledge_sync as knowledge

    with SessionLocal() as db:
        provider, _ = configuration_status()
        if args.dry_run:
            create, update, unchanged, deactivate = knowledge.plan(db, provider.embedding_model if provider else None)
            print(f'Database {url.database}: {len(create)} to create, {len(update)} to update, '
                  f'{len(unchanged)} unchanged, {len(deactivate)} to deactivate.')
            for data in create:
                print(f'  + {data.title}')
            for doc, _ in update:
                print(f'  ~ {doc.title}')
            for doc in deactivate:
                print(f'  - {doc.title}')
            if provider is None:
                print('Mentor provider is not configured; a real sync will fail until MENTOR_* is set.')
            return 0
        try:
            result = knowledge.sync(db, get_provider())
            db.commit()
        except HTTPException as error:
            db.rollback()
            print(f'Sync failed ({error.status_code}): {error.detail}. Nothing was saved.')
            return 1
        print(f'Database {url.database}: created {result.created}, updated {result.updated}, '
              f'unchanged {result.unchanged}, deactivated {result.deactivated}.')
        return 0


if __name__ == '__main__':
    raise SystemExit(main())
