"""Fresh exact user prompts, with full response evidence; manual review, no heuristic score."""
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
output = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)  # The shared evaluation setup loads backend/.env relative to the working directory.
os.environ.update(MENTOR_PROVIDER='ollama', MENTOR_BASE_URL='http://127.0.0.1:11434',
                  MENTOR_MODEL='qwen2.5:3b', MENTOR_EMBEDDING_MODEL='nomic-embed-text')
from tests.evaluate_mentor_local import ask, setup, TestClient, app, CONTACTED, LOCAL_HOSTS
from app.core.host_clock import keep_awake

cases = [
    ('gaps', 'hinglish', 'Mere skill gaps kya hain?'),
    ('gaps', 'hinglish', 'Inme se pehle kis par focus karun?'),
    ('loop', 'hinglish', 'Python mein for loop kya hota hai? Simple example ke saath samjhao.'),
    ('loop', 'hinglish', 'Samjha nahi, aur simple tarike se dobara samjhao.'),
    ('return', 'en', 'My code prints 5 and then None. Why?'),
]
results, conversations = [], {}
with keep_awake():
    ids = setup()
    with TestClient(app) as client:
        for key, language, question in cases:
            response, seconds, _ = ask(client, ids, conversations, key, 'A', language, question)
            results.append({'question': question, 'language': language, 'status': response.status_code,
                            'seconds': seconds, 'response': response.json()})
            print(f'{response.status_code} {seconds}s {question}', flush=True)
            output.write_text(json.dumps({'results': results, 'contacted_hosts': sorted(set(CONTACTED))},
                                                   ensure_ascii=False, indent=2), encoding='utf-8')
raise SystemExit(0 if all(r['status'] == 201 for r in results) and
                 not set(CONTACTED) - LOCAL_HOSTS else 1)
