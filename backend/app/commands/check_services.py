"""Check the external services a hosted deployment depends on, using the current environment.

    python -m app.commands.check_services                  # SMTP login, Mentor provider, document storage
    python -m app.commands.check_services --send-to you@example.com   # also deliver one test email
    python -m app.commands.check_services --only smtp      # smtp | mentor | storage

Nothing here prints a secret. The storage check writes, reads back and deletes one small object
(prefix "healthcheck-"). The Mentor check makes one embedding call and one short completion.
"""
import argparse
import smtplib
import sys
import uuid

from dotenv import load_dotenv


def check_smtp(send_to):
    from app.services import email_service
    settings = email_service.smtp_settings()
    print(f"SMTP {settings['host']}:{settings['port']} login domain={settings['username'].split('@')[-1]}")
    try:
        connection = (smtplib.SMTP_SSL if settings['port'] == 465 else smtplib.SMTP)(settings['host'], settings['port'], timeout=20)
        with connection as server:
            server.ehlo()
            if settings['port'] != 465:
                server.starttls()
                server.ehlo()
            code, _ = server.login(settings['username'], settings['password'])
        print(f'  login OK ({code})')
    except smtplib.SMTPAuthenticationError as error:
        print(f'  login FAILED ({error.smtp_code}); likely cause: ' + '; '.join(email_service.smtp_diagnosis(settings)))
        return False
    if send_to:
        email_service.send_plain_email(send_to, 'Trialshopy SMTP check', 'This is a test message from check_services.')
        print(f'  test email accepted for delivery to {send_to}')
    return True


def check_mentor():
    from fastapi import HTTPException
    from app.services.mentor_provider import get_provider
    try:
        provider = get_provider()
        print(f'Mentor provider={provider.kind} chat={provider.model} embedding={provider.embedding_model}')
        if hasattr(provider, 'start_answer'):
            provider.start_answer()
        vector = provider.embed(['What is a Python list?'])[0]
        print(f'  embedding OK ({len(vector)} dimensions)')
        answer = provider.complete([{'role': 'user', 'content': 'Reply with the single word: ready'}], max_tokens=128)
        print(f'  completion OK: {answer.text.strip()[:60]!r}')
        return True
    except HTTPException as error:
        print(f'  FAILED ({error.status_code}): {error.detail}')
        return False


def check_storage():
    from fastapi import HTTPException
    from app.services import learner_service
    backend = learner_service._storage_backend()
    print(f'Document storage backend={backend}')
    key = 'healthcheck-' + uuid.uuid4().hex
    body = b'%PDF-1.4 trialshopy storage check'
    try:
        learner_service.put_object(key, body, 'application/pdf')
        ok = learner_service.get_object(key) == body
        learner_service.delete_object(key)
        gone = learner_service.get_object(key) is None
        print(f'  write/read {"OK" if ok else "MISMATCH"}; delete {"OK" if gone else "NOT CONFIRMED"}')
        return ok and gone
    except HTTPException as error:
        print(f'  FAILED ({error.status_code}): {error.detail}')
        return False


def main(argv=None):
    load_dotenv()
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--send-to')
    parser.add_argument('--only', choices=['smtp', 'mentor', 'storage'])
    args = parser.parse_args(argv)
    results = {}
    for name, run in (('smtp', lambda: check_smtp(args.send_to)), ('mentor', check_mentor), ('storage', check_storage)):
        if args.only in (None, name):
            try:
                results[name] = run()
            except RuntimeError as error:
                print(f'{name}: {error}')
                results[name] = False
    print('RESULT', {k: 'ok' if v else 'FAILED' for k, v in results.items()})
    return 0 if all(results.values()) else 1


if __name__ == '__main__':
    sys.exit(main())
