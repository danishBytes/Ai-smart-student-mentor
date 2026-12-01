"""Live smoke check of the local AI Mentor model (Ollama) using public synthetic input, no database writes.

Run from backend: python -m app.commands.check_mentor
First checks that Ollama is running and both models are installed, then makes one embeddings
request and two chat requests: a general-knowledge question (must be answered without a source)
and a cited question. Everything runs on this computer; no API key is needed and nothing is paid.
"""
from dotenv import load_dotenv
from fastapi import HTTPException
from app.services.mentor_intent import classify
from app.services.mentor_provider import get_provider, Settings
from app.services.mentor_service import build_messages, finalize


def ask(provider, question, sources):
    settings = Settings.environment()
    messages = build_messages(question, classify(question), None, sources, [], settings)
    completion = provider.complete(messages)
    return finalize(completion.text, completion.truncated, sources, set())


def check():
    provider = get_provider()
    print(f'Provider: {provider.kind} at {provider.url} | chat model: {provider.model} | '
          f'embedding model: {provider.embedding_model}')
    health = provider.health()
    if health['state'] != 'ok':
        raise HTTPException(503, health['message'])
    provider.embed(['Python variables refer to values.'])
    general, cited, _ = ask(provider, 'What is a variable in programming? Answer in two sentences.', [])
    if not general or cited:
        raise HTTPException(502, 'Mentor smoke check: general question was not answered without citations')
    source = {'id': 'smoke', 'document_id': 'smoke', 'version': 1, 'label': 'S1', 'title': 'Trialshopy study note',
              'origin': 'synthetic', 'text': 'In the Trialshopy study note, Python variables are names that refer to values.'}
    _, cited, _ = ask(provider, 'According to the Trialshopy study note, what do Python variables refer to?', [source])
    if [s['id'] for s in cited] != ['smoke']:
        raise HTTPException(502, 'Mentor smoke check did not return the supplied citation')
    return 'Live embeddings, general generation, cited generation and citation validation passed.'


def main():
    load_dotenv()
    try:
        print(check())
        return 0
    except HTTPException as error:
        print(f'Mentor check failed ({error.status_code}): {error.detail}')
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
