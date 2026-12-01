"""Small warm/repeat/concurrent probe. Every attempt, including busy errors, is retained."""
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from tests.evaluate_mentor_live import setup, TestClient, app, create_access_token

ids = setup()
question = 'What are my strengths and weaknesses?'


def ask(label):
    with TestClient(app) as client:
        headers = {'Authorization': 'Bearer ' + create_access_token(str(ids['A']))}
        cid = client.post('/api/v1/mentor/conversations', headers=headers, json={'title': label}).json()['id']
        start = time.perf_counter()
        started_at = datetime.now(timezone.utc).isoformat()
        response = client.post(f'/api/v1/mentor/conversations/{cid}/messages', headers=headers,
                               json={'content': question})
        result = dict(label=label, question=question, started_at=started_at,
                      seconds=round(time.perf_counter() - start, 3), status=response.status_code, body=response.json())
        print(label, result['status'], result['seconds'], flush=True)
        return result


rows = [ask(f'repeat-{i + 1}') for i in range(3)]
with ThreadPoolExecutor(max_workers=2) as pool:
    rows.extend(pool.map(ask, ['concurrent-1', 'concurrent-2']))
report = dict(database='trialshopy_dev_db', note='No forced model unload; inspect load_ms for actual loading.',
              results=rows, max_seconds=max(r['seconds'] for r in rows))
Path(sys.argv[1] if len(sys.argv) > 1 else 'docs/evaluations/remediation-2026-11-24/reliability.json').write_text(
    json.dumps(report, indent=2, ensure_ascii=False), encoding='utf-8')
# Busy admission is an explicit retryable error; all outcomes stay in the report.
raise SystemExit(0 if all(r['status'] in (201, 503) and r['seconds'] < 65 for r in rows) else 1)
