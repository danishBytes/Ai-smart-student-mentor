"""Cold-model availability for the local AI Mentor (25 Nov 2026 verification, remaining-work item 6).

Observed: four opening turns of the fresh Local evaluation returned 504 while Ollama was still loading
qwen2.5:3b (cold loads take 40 s to 2+ min on the RTX 2050 laptop, longer than the 60 s answer budget).

What this module does, and what it deliberately does not do
- It asks the local engine which models are resident (Ollama GET /api/ps; cheap, local only).
- It loads models in the background (one at a time, its own long timeout, outside any answer budget)
  at startup when MENTOR_WARMUP is enabled, when the status endpoint sees a cold model, and after a
  cold-start timeout.
- A turn that times out while the chat model was cold is reported as an explicit 503 "model is
  loading" with Retry-After, not silently retried and not hidden.
- It does NOT raise MENTOR_TIMEOUT or change the accepted latency target; a timeout on a warm model
  is still a 504.
"""
import logging
import os
import threading


log = logging.getLogger(__name__)

WARM_TIMEOUT = 300.0      # seconds a background load may take; never part of an answer budget
RETRY_AFTER = 60          # seconds suggested to the learner after a cold-start failure
COLD_START_MESSAGE = ('The local AI model was still loading (cold start), so this answer could not be finished in '
                      'time. It is warming up now; please send your question again in about a minute.')

_lock = threading.Lock()
_state = {'warming': False, 'last_error': None, 'last_warm_ok': None}


def enabled():
    return (os.getenv('MENTOR_WARMUP') or 'enabled').strip().lower() not in ('0', 'false', 'off', 'disabled')


def resident(provider, timeout=2.0):
    """{'chat': bool, 'embedding': bool} from the engine's list of loaded models, or None when the engine
    cannot say (no /api/ps, unreachable, test double)."""
    loaded = getattr(provider, 'loaded_models', None)
    if loaded is None:
        return None
    try:
        names = loaded(timeout)
    except Exception:      # a status probe never fails the request
        return None
    if names is None:
        return None
    from app.services.mentor_provider import _same_model
    return {'chat': _same_model(provider.model, names), 'embedding': _same_model(provider.embedding_model, names)}


def state():
    with _lock:
        return dict(_state)


def _warm(provider):
    try:
        provider.load_models(WARM_TIMEOUT)
        with _lock:
            _state.update(last_error=None, last_warm_ok=True)
        log.info('mentor warm-up: models loaded')
    except Exception as error:      # background thread: record, never raise
        with _lock:
            _state.update(last_error=type(error).__name__, last_warm_ok=False)
        log.warning('mentor warm-up failed: %s', type(error).__name__)
    finally:
        with _lock:
            _state['warming'] = False


def start(provider):
    """Load the chat and embedding models in a background thread. Returns True when a load started, False
    when one is already running or the provider cannot load models."""
    if provider is None or not hasattr(provider, 'load_models'):
        return False
    with _lock:
        if _state['warming']:
            return False
        _state['warming'] = True
    try:
        threading.Thread(target=_warm, args=(provider,), name='mentor-warmup', daemon=True).start()
    except Exception as error:
        with _lock:
            _state.update(warming=False, last_error=type(error).__name__, last_warm_ok=False)
        return False
    return True


def startup():
    """Called once at application start: warm the configured local models unless MENTOR_WARMUP=disabled."""
    if not enabled():
        return False
    from app.services.mentor_provider import configuration_status
    provider, _ = configuration_status()
    loaded = resident(provider)
    if loaded and all(loaded.values()):
        return False
    return start(provider)
