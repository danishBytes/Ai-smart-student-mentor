"""Reproduce the Hinglish skill-gap timeout: time every model call of one answer (dev DB only)."""
import json
import sys
import time

from tests.evaluate_mentor_live import setup  # sets DATABASE_URL to trialshopy_dev_db
from app.core.database import SessionLocal
from app.services import mentor_service
from app.services.mentor_provider import get_provider

QUESTION = sys.argv[1] if len(sys.argv) > 1 else 'Mere skill gaps kya hain?'
LANG = sys.argv[2] if len(sys.argv) > 2 else 'hinglish'
RUNS = int(sys.argv[3]) if len(sys.argv) > 3 else 3

ids = setup()
for run in range(RUNS):
    provider = get_provider()
    calls = []
    original = provider.complete

    def complete(messages, _orig=original):
        t = time.perf_counter()
        try:
            result = _orig(messages)
            calls.append({'s': round(time.perf_counter() - t, 1), 'usage': result.usage,
                          'tail': messages[-1]['content'][-160:].replace('\n', ' ')})
            return result
        except Exception as error:
            calls.append({'s': round(time.perf_counter() - t, 1), 'error': repr(error)[:200]})
            raise
    provider.complete = complete
    started = time.perf_counter()
    with SessionLocal() as db:
        assert db.bind.url.database == 'trialshopy_dev_db'
        try:
            answer, _, stored = mentor_service.generate(db, ids['A'], QUESTION, [], provider, provider.settings, LANG)
            meta = stored['response_metadata']
            outcome = {'ok': True, 'answer': answer[:600], 'quality': meta.get('quality_check'),
                       'language_check': meta.get('language_check'), 'retry': meta.get('quality_retry'),
                       'timings': meta.get('timings_ms')}
        except Exception as error:
            outcome = {'ok': False, 'error': repr(error)[:300]}
        db.rollback()
    print(json.dumps({'run': run, 'total_s': round(time.perf_counter() - started, 1), 'calls': calls, **outcome},
                     ensure_ascii=False, indent=1))
