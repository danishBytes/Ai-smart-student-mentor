"""Render exact saved evaluation results; does not run tests or access databases.

Usage: python scripts/build_completion_report.py [remediated|completion]
  remediated (default) -- the authoritative 19:13 IST run (*-2026-11-24-remediated.json)
  completion           -- the superseded 18:0x IST run (*-2026-11-24-completion.json), kept reproducible
"""
import json
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[2]
folder = root / 'backend/docs/evaluations'
tag = sys.argv[1] if len(sys.argv) > 1 else 'remediated'
assert tag in ('remediated', 'completion')

HEADER = {
    'completion': ('24 November 2026. These are completed runs against local Ollama and trialshopy_dev_db. '
                   'Passing means all configured heuristic checks passed, not unrestricted teaching correctness.'),
    'remediated': ('24 November 2026. **Authoritative run: started 19:13:18 IST** (live 19:13:18-19:24:18, local '
                   '19:24:19-19:33:44, academic 19:33:45-19:42:10; preserved exit codes 1 / 1 / 0), against local Ollama '
                   '(qwen2.5:3b + nomic-embed-text) and trialshopy_dev_db. It supersedes the 18:0x "completion" run '
                   '(local 21/21, live 55/56, academic 38/38 on the pre-remediation suites). Passing means all configured '
                   'heuristic checks passed, not unrestricted teaching correctness. Every failure below was reviewed by hand.'),
}

lines = ['# Trialshopy AI evaluation results', '', HEADER[tag], '',
         '| Suite | Passed (as recorded) | Failed | Total |', '|---|---:|---:|---:|']
reports = []
for name in ('local', 'live', 'academic'):
    path = folder / f'{name}-2026-11-24-{tag}.json'
    data = json.loads(path.read_text(encoding='utf-8'))
    results, summary = data['results'], data['summary']
    failures = [(i, r) for i, r in enumerate(results, 1) if r.get('failed') or r.get('problems')]
    passed = summary.get('passed', summary.get('fully_passed'))
    assert passed == len(results) - len(failures)
    lines.append(f'| {name.title()} | {passed} | {len(failures)} | {len(results)} |')
    reports.append((name, path, summary, results, failures))

rescored_path = folder / f'local-2026-11-24-{tag}.rescored.json'
if rescored_path.exists():
    rescored = json.loads(rescored_path.read_text(encoding='utf-8'))
    changed = [c for c in rescored['cases'] if c['recorded_failed'] != c['rescored_failed']]
    lines += ['', f"**Local re-scored with the corrected matcher: {rescored['rescored']['passed']}/{rescored['rescored']['total']}** "
              f"(recorded {rescored['recorded']['passed']}/{rescored['recorded']['total']}). {rescored['reason']} "
              f"Evidence: `{rescored_path.relative_to(root).as_posix()}`. Cases whose verdict changed:", '']
    for c in changed:
        lines.append(f"- Result {c['index']} `{c['case']}`: recorded {c['recorded_failed']} -> re-scored "
                     f"{c['rescored_failed'] or 'PASS'} (answer checked by hand: it does name the expected item).")

for name, path, summary, results, failures in reports:
    lines += ['', f'## {name.title()} exact summary', '',
              f'Raw report: `{path.relative_to(root).as_posix()}`.', '',
              '```json', json.dumps(summary, ensure_ascii=False, indent=2), '```', '',
              '### Every failed case', '']
    if not failures:
        lines.append('None.')
    for index, result in failures:
        result = {k: v for k, v in result.items() if k not in ('response_metadata', 'academic_context')}
        lines += [f'#### Result {index}', '', '```json',
                  json.dumps(result, ensure_ascii=False, indent=2), '```', '']
    lines += ['', '### Complete case ledger', '',
              '| Result | Case or suite | Student | Language | Question | Seconds | Outcome |',
              '|---:|---|---|---|---|---:|---|']

    def cell(value):
        return str(value if value is not None else '—').replace('|', '\\|').replace('\n', ' ')
    for index, result in enumerate(results, 1):
        problems = result.get('failed') or result.get('problems') or []
        case = result.get('case', result.get('suite'))
        if 'round' in result:
            case += f" round {result['round']}"
        fields = [index, case, result.get('student'), result.get('language'), result.get('question'),
                  result.get('seconds'), '; '.join(problems) if problems else 'PASS']
        lines.append('| ' + ' | '.join(cell(v) for v in fields) + ' |')

COMPLETION_NOTES = [
    'Local exited 0 only after all 21 checks and the host audit completed. Live has one failed '
    'answer, so its release gate is failed; its original shell exit code was not captured in the saved log. '
    'The evaluator source returns 1 for that result. Academic exit status is preserved alongside its report.',
    'The Live maximum of 7451.3 seconds is retained as measured. Its cause is not established; '
    'the run is not a controlled performance benchmark. Local and the original Academic briefly overlapped, '
    'so their timings can include shared local-engine contention.',
    'Original Local and Academic attempts crashed on console encoding and produced no final JSON. '
    'Their logs are preserved in docs/completion-evidence. UTF-8 reruns retain the original checks. '
    'No evaluator was interrupted and no acceptance threshold was weakened.',
    'The SQL failure omitted PostgreSQL from the answer despite retrieving and listing that source in citations. '
    'Citation-accuracy checks passed under their configured rules; that does not repair the completeness omission.',
    'Manual inspection found additional defects in automatically passing Local answers: the Hinglish '
    'simplification mostly repeats itself, the requested practice question is not a clear exercise, '
    'tuple.append() is mislabeled as an item-assignment TypeError instead of AttributeError, '
    'and the Hindi API explanation contains garbled wording. These are qualitative findings, '
    'not alterations to the automated pass/fail counts.',
    'Both academic-hindi answers also contain garbled or distorted subject wording, repetition '
    'and length-limit truncation despite passing the grounding checks. The deterministic academic '
    'record is distinct from this unreliable model prose. Native-language teaching acceptance remains pending.',
]


def postfix_note():
    path = folder / 'live-2026-11-24-postfix-baseline.json'
    if not path.exists():
        return ('A post-fix live re-check was not available when this document was rendered; the fix is verified '
                'by the deterministic regression test only.')
    data = json.loads(path.read_text(encoding='utf-8'))
    hit = [r for r in data['results'] if r.get('question', '').startswith('What skills does the Web Developer')]
    s = data['summary']
    verdict = '; '.join(f"{'PASS' if not r.get('problems') else 'FAIL ' + str(r['problems'])}, near_repeats_removed="
                        f"{(r.get('validation') or {}).get('near_repeats_removed')}" for r in hit)
    return (f"Supplementary post-fix check (NOT part of the authoritative run): `{path.relative_to(root).as_posix()}`, "
            f"baseline suite only, after the fix: {s.get('fully_passed')}/{s.get('answers')} answers fully passed; "
            f"Web Developer case: {verdict}. With near_repeats_removed=0 this sample did not exercise the removal path, "
            f"so the fix itself is proven by the deterministic regression test; the sample only shows the live answer "
            f"now lists SQL. One sample is not a stability claim.")


REMEDIATED_NOTES = [
    '**Run integrity.** All three evaluators force `trialshopy_dev_db` and call the app in process (FastAPI TestClient) '
    'with real local Ollama calls. No evaluator was interrupted. No host suspension was recorded (live and local '
    '`answers_with_host_suspension: 0`). A separate pipeline (`backend/docs/evaluations/remediation-2026-11-24/`, '
    'academic step 19:09:43-19:20:30 IST) shared the local engine during the first ~7 minutes of the live suite, so '
    'early live latencies can include contention; it did not overlap the local suite.',
    '**Live - Result 16, "What skills does the Web Developer career path on Trialshopy require?" (FAIL, product bug, '
    'fixed after the run).** The retrieved document `Career path: Web Developer` (score 0.746, cited) lists JavaScript '
    'and SQL (level 4, weight 0.50 each, matching dev-DB `career_skill_requirements`). The answer listed only '
    'JavaScript; metadata shows `near_repeats_removed: 1`. Root cause, reproduced deterministically: the new '
    'near-repeat cleanup (`mentor_service.drop_near_repeats`) never counted the first word of a sentence as a key '
    'token, and in the bullet "- SQL (Software development): level 4 of 5, importance weight 0.50" the skill name '
    'is the first word, so the SQL bullet looked like a 0.83-Jaccard repeat of the JavaScript bullet and was deleted. '
    'Every earlier saved report of this case (21-24 November, including the 19:02 remediation-pipeline run) kept SQL. Fix: the first word is a key token in list items and when it '
    'is an acronym/camel-case name, and numbered-list markers are kept with their item. The evaluation criterion '
    '(`[["javascript"], ["sql"]]`) is unchanged and nothing is hard-coded. Regression test: '
    '`tests/test_mentor_python_facts.py::test_parallel_catalog_bullets_for_different_skills_are_kept` (also asserts a '
    'genuinely duplicated bullet is still removed).',
    postfix_note(),
    '**Local - evaluator defect.** Six recorded failures (tuple-method, tuple-assignment, practice-feedback, dict-key, '
    'str-int, tuple-method-hinglish) were produced by a case-sensitivity bug in the evaluator, not by the answers; '
    'see the re-score above. The same bug made `lacks("TypeError")`/`lacks("AttributeError")` vacuous, so the fix '
    'makes those checks stricter, not weaker. The recorded 25/35 and exit code 1 are preserved; 31/35 is the honest '
    're-score of the same stored answers.',
    '**Local - four genuine failures (manual review).** (1) Result 13 `personal-hinglish` "Mere skill gaps kya hain?": '
    'no answer - the provider hit the 60 s Mentor timeout (61.9 s). No host suspension and no pipeline overlap at '
    'that time; the cause of the slow generation is **unresolved**. (2) Result 14 follow-up "Inme se pehle kis par focus '
    'karun?": routed as `general` instead of `personal` (the referenced turn had timed out) and produced repetitive, '
    'empty filler ("important topics ke liye focus karne hoga" six times) - correct failure. (3) Result 24 `hinglish-loop` '
    're-explanation repeats the previous answer almost verbatim - correct failure. (4) Result 29 `review-return`: '
    '**factually wrong** - it claims `result` is 5, contradicting the learner\'s observed `None`, and never mentions '
    'that `add` lacks `return` - correct failure; the Python-facts validator does not cover this case.',
    '**Defects in answers that passed automatically (manual review; counts unchanged).** `hindi-variable` turn 1: the '
    'code example comments out the assignment, so it raises NameError, and it uses invented words ("वाल्युप्अस्त", '
    '"इवरेज़"); turn 2 is also garbled. `hinglish-loop` turn 1: `print(i)` is not indented (IndentationError). '
    '`rag-hinglish`: barely coherent, repetitive Hinglish. `personal-hindi`: the deterministic record is correct but the '
    'model prose is garbled. `tuple-method-hinglish`: the first paragraph wrongly discusses item assignment; an '
    'appended validator correction gives the right AttributeError. `practice-dict`: the starter code is a buggy full '
    'solution whose expected output contradicts it (exact-key grade lookup). Academic `general-hindi` (recursion): code '
    'correct, Hindi prose garbled.',
    '**Academic 38/38.** Records, synthetic labelling, false-premise correction (EN/HI), consent gating, no-records, '
    'other-student privacy and prompt-injection refusals were spot-checked by hand and are sound. This remains a '
    'grounding/privacy result, not Hindi teaching acceptance.',
    'Full answer text, retrieval details and metadata remain in the raw JSON files. The Local network check covers '
    'application httpx transport calls (71 connections, localhost only), not all machine or Ollama-daemon traffic. '
    'No real voice, hardware or production deployment was tested.',
]

lines += ['', '## Interpretation and run integrity', '']
for note in (REMEDIATED_NOTES if tag == 'remediated' else COMPLETION_NOTES):
    lines += [note, '']
(root / 'docs/AI_EVALUATION_RESULTS_2026-11-24.md').write_text('\n'.join(lines).rstrip() + '\n', encoding='utf-8')
print(json.dumps({name: {'total': len(results), 'failed': len(failures)}
                  for name, _, _, results, failures in reports}))
