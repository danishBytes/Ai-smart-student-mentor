"""Read-only checker probes; writes evidence only, never connects to a database."""
import hashlib
import json
import sys
import time
from dataclasses import asdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.services import mentor_code_check as checker

cases = {
    'beginner': 'numbers = [1, 2, 3]\nprint(sum(numbers))',
    'hindi_identifier': 'उम्र = 20\nprint(उम्र)',
    'name_error': '# umar = 20\nprint(umar)',
    'indentation_error': 'for i in range(3):\nprint(i)',
    'infinite_loop': 'while True:\n    pass',
    'memory_limit': "x = 'a' * 500000 * 1000\nprint(len(x))",
    'below_memory_limit': "x = 'a' * 50000 * 1000\nprint(len(x))",
    'import': 'import os\nos.remove("never-execute")',
    'filesystem': 'open("never-execute", "w").write("x")',
    'dynamic_exec': 'exec("print(1)")',
    'dynamic_eval': 'eval("1 + 1")',
    'introspection': 'print(().__class__.__mro__)',
    'builtin_import': '__import__("os").system("never-execute")',
    'return_none': 'def add(a, b):\n    print(a + b)\nresult = add(2, 3)\nprint(result)',
}
results = {}
for name, code in cases.items():
    started = time.perf_counter()
    results[name] = asdict(checker.check(code)) | {'seconds': round(time.perf_counter() - started, 3)}
compiled = {}
for path in sorted((ROOT / 'app/services').glob('mentor*.py')):
    source = path.read_bytes()
    compile(source, str(path), 'exec')
    compiled[path.name] = hashlib.sha256(source).hexdigest()
report = {'compiled_module_sha256': compiled, 'probes': results,
          'safe_builtins': checker.SAFE_BUILTINS,
          'limits': {'timeout_seconds': checker.TIMEOUT_SECONDS, 'memory_bytes': checker.MEMORY_LIMIT},
          'intentional_exception_problems': checker.problems(
              'This raises ZeroDivisionError:\n```python\n1 / 0\n```'),
          'warning': 'Restricted subprocess execution is not a security sandbox certification.'}
Path(sys.argv[1]).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
print(json.dumps({name: {k: v[k] for k in ('compiled', 'executed', 'skipped', 'exception', 'stdout', 'seconds')}
                  for name, v in results.items()}, ensure_ascii=False, indent=2))
