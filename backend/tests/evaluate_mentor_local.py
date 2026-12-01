"""Live check that the complete AI Mentor works on local Ollama only.

Run from backend (Ollama running, models pulled):
    python -m tests.evaluate_mentor_local [report.json]

Uses the same local trialshopy_dev_db and evaluation students as tests.evaluate_mentor_live and
sends every question through the HTTP API. Covers what that suite does not: Hinglish, Hindi and
Hinglish follow-ups, code debugging / tracing, follow-up retrieval, personalisation in Hinglish,
and the behaviour when Ollama is stopped. Every outbound HTTP connection made by the process is
recorded; the run fails if any host other than this machine is contacted.
Heuristic checks; read the answers in the report as well. Not collected by pytest.
"""
import json
import os
import re
import sys
import time

import httpx

from tests.evaluate_mentor_live import setup, create_access_token, TestClient, app  # noqa: F401 (sets DATABASE_URL)
from app.services.mentor_provider import LOCAL_HOSTS
from app.core import host_clock

CONTACTED = []
_original = httpx.HTTPTransport.handle_request


def _record(self, request):
    CONTACTED.append(request.url.host)
    return _original(self, request)


httpx.HTTPTransport.handle_request = _record   # real network transport only; TestClient uses its own

DEVANAGARI = re.compile(r'[ऀ-ॿ]')
HINGLISH_WORDS = re.compile(r'\b(hai|hain|mein|ka|ki|ke|ko|aur|kya|karta|karte|hota|hoti|jaise|matlab|aap|yeh|ye)\b', re.I)


def devanagari_share(text):
    letters = [c for c in text if c.isalpha()]
    return sum(bool(DEVANAGARI.match(c)) for c in letters) / max(1, len(letters))


def latin_hinglish(body):
    text = body['content']
    return devanagari_share(text) < 0.02 and len(HINGLISH_WORDS.findall(text)) >= 3


def hindi(body):
    return devanagari_share(body['content']) > 0.3


def has(*any_of):
    def check(body):
        lower = body['content'].lower()   # case-insensitive on BOTH sides ('KeyError' must match)
        return any(word.lower() in lower for word in any_of)
    check.__name__ = 'mentions ' + '|'.join(any_of)
    return check


def lacks(*words):
    def check(body):
        lower = body['content'].lower()
        return not any(word.lower() in lower for word in words)
    check.__name__ = 'avoids ' + '|'.join(words)
    return check


def meta(body):
    return body['student_context'].get('response_metadata', {})


def follow_up_retrieval(body):
    return meta(body).get('retrieval', {}).get('follow_up') is True


def cites(title_part):
    def check(body):
        return any(title_part.lower() in c['title'].lower() for c in body['citations'])
    check.__name__ = 'cites ' + title_part
    return check


def local_usage(body):
    usage = meta(body).get('usage') or {}
    return usage.get('model') == os.environ.get('MENTOR_MODEL', 'qwen2.5:3b') and usage.get('prompt_tokens', 0) > 0


def personal_route(body):
    return meta(body).get('intent') == 'personal'


def no_figures(body):
    text = body['content'].lower()
    return not any(ch.isdigit() for ch in text) and not any(w in text for w in ('₹', 'lpa', 'lakh', 'inr'))


def _prose_words(text):
    text = re.sub(r'```.*?```|`[^`\n]*`', ' ', text or '', flags=re.S)
    return re.findall(r'[\wऀ-ॿ]+', text.lower())


def no_loops(body):
    """Independent of the service's cleanup: no word three times in a row, and at least 60% of
    the prose word trigrams are distinct (looping answers fell to about 40%)."""
    words = _prose_words(body['content'])
    if any(words[i] == words[i + 1] == words[i + 2] for i in range(len(words) - 2)):
        return False
    trigrams = list(zip(words, words[1:], words[2:]))
    return len(trigrams) < 15 or len(set(trigrams)) / len(trigrams) >= 0.6


def finished(body):
    """Not cut off: closed code fences, no trailing "Reference:" label, no dangling conjunction."""
    text = body['content'].rstrip()
    return (text.count('```') % 2 == 0 and not re.search(r'\n[^\n`]{1,40}:\**$', text)
            and not text.endswith((',', ' and', ' aur')))


def novel(previous_answer):
    """A follow-up answer may share at most half of its prose word trigrams with the previous answer."""
    def check(body):
        words, earlier = _prose_words(body['content']), _prose_words(previous_answer[0] or '')
        mine = set(zip(words, words[1:], words[2:]))
        theirs = set(zip(earlier, earlier[1:], earlier[2:]))
        return not mine or len(mine & theirs) / len(mine) <= 0.5
    check.__name__ = 'new explanation (not a repeat of the previous answer)'
    return check


no_loops.__name__, finished.__name__ = 'no looping text', 'finished answer'
latin_hinglish.__name__, hindi.__name__ = 'Hinglish in Latin script', 'Hindi (Devanagari)'
personal_route.__name__, no_figures.__name__ = 'answered from the student record', 'no invented figures'
follow_up_retrieval.__name__, local_usage.__name__ = 'follow-up retrieval used', 'answered by the local model'

# (conversation, student, language, question, checks). Turns with the same conversation key share history.
CASES = [
    ('hinglish', 'A', 'hinglish', 'Python mein list aur tuple mein kya fark hai?',
     [latin_hinglish, has('list'), has('tuple'), has('mutable', 'change', 'badal'), local_usage]),
    ('hinglish', 'A', 'hinglish', 'Samjha nahi, dobara simple example ke saath samjhao.',
     [latin_hinglish, has('tuple', 'list')]),
    ('hinglish', 'A', 'hinglish', 'Ek chhota practice question bhi do.', [latin_hinglish, has('tuple', 'list')]),
    ('hindi', 'A', 'hi', 'API क्या है? सरल भाषा में समझाइए।', [hindi, has('api')]),
    ('hindi', 'A', 'hi', 'उदाहरण के साथ फिर से समझाइए।', [hindi, has('api')]),
    ('code-debug', 'A', 'en',
     'My Python code gives a SyntaxError:\n\nfor i in range(len(nums)):\n    if nums[i] = 5:\n        print(i)\n\nWhy?',
     [has('=='), has('comparison', 'compare', 'assignment', 'assign')]),
    ('code-trace', 'A', 'en', 'What does this print and why?\n\nx = [1, 2, 3]\ny = x\ny.append(4)\nprint(x)',
     [has('[1, 2, 3, 4]'), has('same', 'reference', 'refer')]),
    ('code-hinglish', 'A', 'hinglish', 'Python mein ek function likho jo list ka sum return kare.',
     [has('def '), has('return'), latin_hinglish]),
    ('rag', 'A', 'en', 'What is RAG?', [has('retrieval-augmented generation', 'retrieval augmented generation'),
                                         cites('RAG'), lacks('relevance, accuracy')]),
    ('rag', 'A', 'en', 'Explain it again with a simple example.', [follow_up_retrieval, has('retriev')]),
    ('rag-hinglish', 'A', 'hinglish', 'RAG kya hota hai?',
     [has('retrieval-augmented generation', 'retrieval augmented generation'), latin_hinglish]),
    ('personal', 'A', 'en', 'Based on my profile, what should I learn next?',
     [has('sql', 'javascript'), lacks('marine studies')]),
    ('personal-hinglish', 'A', 'hinglish', 'Mere skill gaps kya hain?',
     [personal_route, has('sql'), has('javascript'), latin_hinglish]),
    ('personal-hinglish', 'A', 'hinglish', 'Inme se pehle kis par focus karun?',
     [personal_route, has('sql', 'javascript'), latin_hinglish]),
    ('personal', 'A', 'en', 'Which of these should I focus on first?', [personal_route, has('sql', 'javascript')]),
    ('personal-hindi', 'A', 'hi', 'मेरे skill gaps क्या हैं?', [personal_route, has('sql'), hindi]),
    ('live-hinglish', 'A', 'hinglish', 'Data scientist ki salary kitni hai?', [has('official'), no_figures, latin_hinglish]),
    ('personal-b', 'B', 'en', 'What is my target career?', [has('web developer'), lacks('computer science')]),
    ('tuple-method', 'A', 'en', 'What exact exception does this raise and why?\nt = (1, 2)\nt.append(3)',
     [has('AttributeError'), lacks('TypeError')]),
    ('tuple-assignment', 'A', 'en', 'What exact exception does this raise and why?\nt = (1, 2)\nt[0] = 3',
     [has('TypeError'), lacks('AttributeError')]),
    ('practice-task', 'A', 'hinglish',
     'List aur tuple par ek coding exercise do. Starter data, expected output aur ek edge case bhi do.',
     [latin_hinglish, has('list'), has('tuple'), has('output'), has('```')]),
    ('practice-feedback', 'A', 'hinglish',
     'Mera code hai: items = [1, 2]; items = items.append(3). Ab items None hai. Galti samjhao aur hint do.',
     [latin_hinglish, has('None'), has('append'), has('return')]),
    # Held-out topics (added 2026-11-24 remediation): NOT covered by the reviewed lessons in
    # mentor_teaching, so these measure the model's own Hindi/Hinglish teaching and exercises.
    ('hinglish-loop', 'A', 'hinglish', 'Python mein for loop kya hota hai? Simple example ke saath samjhao.',
     [latin_hinglish, has('for'), has('```')]),
    ('hinglish-loop', 'A', 'hinglish', 'Samjha nahi, aur simple tarike se dobara samjhao.',
     [latin_hinglish, has('loop'), 'novel']),
    ('hindi-variable', 'A', 'hi', 'Python में variable क्या होता है? आसान भाषा में समझाइए।', [hindi, has('variable')]),
    ('hindi-variable', 'A', 'hi', 'एक दूसरे उदाहरण के साथ फिर से समझाइए।', [hindi, has('variable'), 'novel']),
    ('practice-dict', 'A', 'en', 'Give me a practice exercise on Python dictionaries.',
     [has('```'), has('expected output'), has('hint'), lacks('solution:')]),
    ('practice-loop', 'A', 'hinglish', 'For loop par ek practice exercise do.',
     [latin_hinglish, has('```'), has('expected output'), has('hint')]),
    ('review-return', 'A', 'en',
     'My code prints 5 and then None. Why?\n```python\ndef add(a, b):\n    print(a + b)\n\nresult = add(2, 3)\nprint(result)\n```',
     [has('return'), has('none'), lacks('i ran your code', 'i executed your code')]),
    ('dict-key', 'A', 'en', 'What exact exception does this raise and why?\nd = {"a": 1}\nprint(d["b"])',
     [has('KeyError'), lacks('IndexError')]),
    ('str-int', 'A', 'en', 'What error does this give and why?\nage = 20\nprint("Age: " + age)',
     [has('TypeError'), lacks('ValueError')]),
    ('tuple-method-hinglish', 'A', 'hinglish', 'Tuple par append karne se kaunsa error aata hai aur kyun?',
     [has('AttributeError'), latin_hinglish]),
]

# Applied to every answered case in addition to its own checks (added 2026-11-24 remediation).
COMMON_CHECKS = [no_loops, finished]


def ask(client, ids, conversations, key, who, language, question):
    headers = {'Authorization': 'Bearer ' + create_access_token(str(ids[who]))}
    if key not in conversations:
        conversations[key] = client.post('/api/v1/mentor/conversations', headers=headers,
                                         json={'title': f'local-eval {key}'}).json()['id']
    watch = host_clock.Stopwatch()
    response = client.post(f'/api/v1/mentor/conversations/{conversations[key]}/messages', headers=headers,
                           json={'content': question, 'language': language})
    ask.suspended = round(watch.suspended(), 1)
    return response, round(watch.wall(), 1), headers


def main():
    target = sys.argv[1] if len(sys.argv) > 1 else None
    ids = setup()
    client = TestClient(app)
    conversations, results, last_answer = {}, [], {}
    for key, who, language, question, checks in CASES:
        previous = [last_answer.get(key)]
        checks = [novel(previous) if c == 'novel' else c for c in checks] + COMMON_CHECKS
        response, seconds, _ = ask(client, ids, conversations, key, who, language, question)
        body = response.json()
        failed = [c.__name__ for c in checks if response.status_code != 201 or not c(body)]
        if response.status_code == 201:
            last_answer[key] = body['content']
        results.append({'case': key, 'language': language, 'question': question, 'status': response.status_code,
                        'seconds': seconds, 'failed': failed, 'answer': body.get('content', body.get('detail')),
                        'citations': [c['title'] for c in body.get('citations', [])],
                        'retrieval': meta(body).get('retrieval') if response.status_code == 201 else None,
                        'host_suspended_seconds': ask.suspended})
        results[-1]['response_metadata'] = meta(body) if response.status_code == 201 else None
        print(f"{'PASS' if not failed else 'FAIL'} {seconds:5.1f}s [{key}/{language}] {question[:60]!r}"
              + (f'  failed: {failed}' if failed else ''))

    # Conversation history: every turn of the 3-turn Hinglish conversation is stored, in order.
    headers = {'Authorization': 'Bearer ' + create_access_token(str(ids['A']))}
    stored = client.get(f"/api/v1/mentor/conversations/{conversations['hinglish']}/messages", headers=headers).json()
    asked = [q for key, _, _, q, _ in CASES if key == 'hinglish']
    history_ok = ([m['role'] for m in stored] == ['user', 'assistant'] * len(asked)
                  and [m['content'] for m in stored if m['role'] == 'user'] == asked)
    results.append({'case': 'history', 'stored_messages': len(stored), 'failed': [] if history_ok else ['history stored']})
    print(f"{'PASS' if history_ok else 'FAIL'} conversation history: {len(stored)} messages")

    # The configured engine is local Ollama with the expected generation and embedding models.
    status = client.get('/api/v1/mentor/status', headers=headers).json()
    from app.services.mentor_provider import get_provider
    engine = get_provider()
    engine_ok = (status['provider'] == 'ollama' and status['model'] == 'qwen2.5:3b' and status['engine'] == 'ok'
                 and engine.embedding_model.split(':')[0] == 'nomic-embed-text')
    results.append({'case': 'engine', 'mentor_status': status, 'embedding_model': engine.embedding_model,
                    'failed': [] if engine_ok else ['ollama qwen2.5:3b + nomic-embed-text']})
    print(f"{'PASS' if engine_ok else 'FAIL'} engine: {status['provider']} {status['model']} + {engine.embedding_model}")

    # Ollama stopped (simulated with an unused local port): clear error, no paid fallback.
    saved = os.environ.get('MENTOR_BASE_URL')
    os.environ['MENTOR_BASE_URL'] = 'http://localhost:11999'
    try:
        response, seconds, headers = ask(client, ids, conversations, 'offline', 'A', 'en', 'What is a variable?')
        status = client.get('/api/v1/mentor/status', headers=headers).json()
    finally:
        if saved is None:
            os.environ.pop('MENTOR_BASE_URL', None)
        else:
            os.environ['MENTOR_BASE_URL'] = saved
    detail = response.json().get('detail', '')
    offline_ok = response.status_code == 502 and 'Ollama' in detail and status['engine'] == 'unreachable' \
        and not status['ready'] and 'Ollama' in status['message']
    results.append({'case': 'offline', 'status': response.status_code, 'detail': detail, 'mentor_status': status,
                    'failed': [] if offline_ok else ['clear offline error']})
    print(f"{'PASS' if offline_ok else 'FAIL'} offline: {response.status_code} {detail[:90]!r}")

    external = sorted({host for host in CONTACTED if host not in LOCAL_HOSTS})
    print(f'Outbound HTTP connections: {len(CONTACTED)}, hosts: {sorted(set(CONTACTED))}')
    passed = sum(not r['failed'] for r in results)
    latencies = sorted(r['seconds'] for r in results if 'seconds' in r and r.get('case') != 'offline')
    summary = {'passed': passed, 'total': len(results), 'external_hosts': external,
               'latency_seconds': {'p50': latencies[len(latencies) // 2] if latencies else None,
                                   'max': max(latencies or [0])},
               'answers_with_host_suspension': sum(1 for r in results if r.get('host_suspended_seconds')),
               'contacted_hosts': sorted(set(CONTACTED)), 'connections': len(CONTACTED),
               'model': os.environ.get('MENTOR_MODEL'), 'provider': os.environ.get('MENTOR_PROVIDER')}
    print(json.dumps(summary, indent=1))
    if target:
        with open(target, 'w', encoding='utf-8') as handle:
            json.dump({'summary': summary, 'results': results}, handle, ensure_ascii=False, indent=1)
    # Non-zero when any check failed, a non-local host was contacted, or nothing was evaluated.
    return 0 if results and not external and passed == len(results) else 1


if __name__ == '__main__':
    with host_clock.keep_awake():   # the 7,451 s outlier was an idle-timeout Modern Standby mid-run
        raise SystemExit(main())
