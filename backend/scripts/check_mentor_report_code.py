"""Supplemental code diagnostics for a saved report; never changes its original score."""
import json
import sys
from dataclasses import asdict
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.services import mentor_code_check as checker

source = Path(sys.argv[1])
report = json.loads(source.read_text(encoding='utf-8'))
rows = []
for index, result in enumerate(report['results'], 1):
    answer = result.get('answer') or (result.get('response') or {}).get('content')
    if not isinstance(answer, str) or result.get('status', 201) != 201:
        continue
    checks = checker.answer_results(answer, result.get('question', ''))
    rows.append({'index': index, 'case': result.get('case'), 'question': result.get('question'),
                 'blocks': [{'result': asdict(r), 'problem': problem} for r, problem in checks],
                 'practice_problems': checker.practice_problems(answer)
                 if 'practice' in (result.get('case') or '') else []})
Path(sys.argv[2]).write_text(json.dumps({'source': str(source), 'original_score_unchanged': True,
                                       'diagnostics': rows}, ensure_ascii=False, indent=2), encoding='utf-8')
for row in rows:
    print(json.dumps({'index': row['index'], 'case': row['case'],
                      'blocks': len(row['blocks']),
                      'exceptions': [b['result']['exception'] for b in row['blocks']],
                      'practice_problems': row['practice_problems']}, ensure_ascii=False))
