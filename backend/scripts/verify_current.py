"""Reproducible verification; keeps raw logs locally, never changes primary database configuration."""
import json
import hashlib
import os
from pathlib import Path
import subprocess
import sys
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'docs/completion-evidence/current-2026-11-26'
OUT.mkdir(parents=True, exist_ok=True)
FRONT = ROOT / 'frontend'
BACK = ROOT / 'backend'
env = dict(os.environ, PYTHONIOENCODING='utf-8', PYTHONUNBUFFERED='1')
jobs = {
    'backend': (BACK, [sys.executable, '-m', 'pytest', '-q']),
    'mentor': (BACK, [sys.executable, '-m', 'pytest', '-q', *[str(p.relative_to(BACK)) for p in sorted((BACK / 'tests').glob('test_mentor*.py'))]]),
    'local': (BACK, [sys.executable, '-m', 'tests.evaluate_mentor_local', str(OUT / 'local.json')]),
    'live': (BACK, [sys.executable, '-m', 'tests.evaluate_mentor_live', str(OUT / 'live.json'), '--suite', 'all', '--repeat', '2']),
    'academic': (BACK, [sys.executable, '-m', 'tests.evaluate_mentor_academic', str(OUT / 'academic.json'), '--repeat', '2']),
    'unit': (FRONT, ['cmd', '/c', 'npm', 'test']),
    'typescript': (FRONT, ['cmd', '/c', 'npx', 'tsc', '--noEmit']),
    'lint': (FRONT, ['cmd', '/c', 'npm', 'run', 'lint']),
    'build': (FRONT, ['cmd', '/c', 'npm', 'run', 'build']),
    'e2e': (FRONT, ['cmd', '/c', 'npx', 'playwright', 'test']),
    'e2e-mentor': (FRONT, ['cmd', '/c', 'npx', 'playwright', 'test', '-c', 'playwright.mentor-live.config.cjs']),
}
failed = False
for name in sys.argv[1:]:
    cwd, command = jobs[name]
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    path = OUT / f'{name}-{stamp}'
    command = [str(path.with_suffix('.report.json')) if arg == str(OUT / f'{name}.json') else arg for arg in command]
    sources = {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
               for base in (BACK / 'app', FRONT / 'src') for p in base.rglob('*') if p.suffix in ('.py', '.ts', '.tsx', '.css')}
    print(f'START {name}: {path.name}', flush=True)
    with path.with_suffix('.log').open('w', encoding='utf-8') as log:
        result = subprocess.run(command, cwd=cwd, env=env, stdout=log, stderr=subprocess.STDOUT)
    record = dict(check=name, started=stamp, finished=datetime.now(timezone.utc).isoformat(), exit_code=result.returncode,
                  source_hashes=sources)
    path.with_suffix('.json').write_text(json.dumps(record, indent=2), encoding='utf-8')
    print(f'END {name}: exit={result.returncode}', flush=True)
    failed |= result.returncode != 0
sys.exit(int(failed))
