"""Sequential development-only verification with preserved logs and temporary sleep inhibition."""
import ctypes
import json
import os
from pathlib import Path
import subprocess
import sys
from datetime import datetime, timezone

from dotenv import load_dotenv
from sqlalchemy.engine import make_url

ROOT = Path(__file__).resolve().parents[1]
os.chdir(ROOT)
load_dotenv(ROOT / '.env')
url = make_url(os.environ['DATABASE_URL']).set(database='trialshopy_dev_db')
if url.host not in ('localhost', '127.0.0.1'):
    raise SystemExit('Only local trialshopy_dev_db is allowed')
os.environ.update(DATABASE_URL=url.render_as_string(hide_password=False),
                  TRIALSHOPY_TEST_DATABASE='trialshopy_dev_db', PYTHONIOENCODING='utf-8', PYTHONUNBUFFERED='1')
OUT = ROOT / 'docs/evaluations/remediation-2026-11-24'
OUT.mkdir(exist_ok=True)
jobs = {
    'pytest': ['-m', 'pytest', '-q'],
    'local': ['-m', 'tests.evaluate_mentor_local', str(OUT / 'local.json')],
    'live': ['-m', 'tests.evaluate_mentor_live', str(OUT / 'live.json'), '--suite', 'all', '--repeat', '2'],
    'academic': ['-m', 'tests.evaluate_mentor_academic', str(OUT / 'academic.json'), '--repeat', '2'],
    'reliability': ['-m', 'scripts.benchmark_mentor_reliability'],
}
selected = sys.argv[1:] or list(jobs)
results = {}
try:
    if os.name == 'nt':
        if not ctypes.windll.kernel32.SetThreadExecutionState(0x80000001):
            raise RuntimeError('Could not inhibit idle sleep during evaluation')
    for name in selected:
        start = datetime.now(timezone.utc).isoformat()
        print(f'START {name} {start}', flush=True)
        with (OUT / f'{name}.log').open('w', encoding='utf-8') as log:
            result = subprocess.run([sys.executable, *jobs[name]], stdout=log, stderr=subprocess.STDOUT)
        results[name] = dict(started_at=start, finished_at=datetime.now(timezone.utc).isoformat(),
                             exit_code=result.returncode, database='trialshopy_dev_db', command=jobs[name])
        (OUT / f'{name}.execution.json').write_text(json.dumps(results[name], indent=2), encoding='utf-8')
        print(f'END {name} exit={result.returncode}', flush=True)
finally:
    if os.name == 'nt':
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000000)
sys.exit(int(any(r['exit_code'] for r in results.values())))
