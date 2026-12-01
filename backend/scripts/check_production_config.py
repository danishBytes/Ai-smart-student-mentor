"""Read-only, secret-free production configuration audit. Never opens a database connection."""
import json
import os
from pathlib import Path
import sys
from urllib.parse import urlsplit

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
values = {**dotenv_values(ROOT / '.env'), **os.environ}
from app.services.mentor_code_check import execution_mode

from app.services.mentor_provider import FREE_CLOUD_HOSTS

provider = (values.get('MENTOR_PROVIDER') or '').strip().lower()
cloud_hosts = [urlsplit((values.get(k) or '').strip()).hostname
               for k in ('MENTOR_BASE_URL', 'MENTOR_EMBEDDING_BASE_URL', 'MENTOR_FALLBACK_BASE_URL') if values.get(k)]
checks = {
    'environment_is_production': (values.get('APP_ENV') or '').lower() in ('prod', 'production'),
    # Either the local Ollama host, or (hosted deployment) only free-tier cloud hosts with a key.
    'free_model_provider': (provider == 'ollama' and urlsplit(
        values.get('MENTOR_BASE_URL') or 'http://localhost:11434').hostname in ('localhost', '127.0.0.1', '::1'))
        or (provider == 'cloud' and bool(cloud_hosts) and all(h in FREE_CLOUD_HOSTS for h in cloud_hosts)
            and bool((values.get('MENTOR_API_KEY') or '').strip())),
    'approved_models': provider == 'cloud' or (values.get('MENTOR_MODEL', 'qwen2.5:3b') == 'qwen2.5:3b' and
                       values.get('MENTOR_EMBEDDING_MODEL', 'nomic-embed-text').split(':')[0] == 'nomic-embed-text'),
    'accepted_timeout_60_seconds': float(values.get('MENTOR_TIMEOUT') or 60) == 60,
    'academic_uploads_persistent': (values.get('ACADEMIC_STORAGE') or '').strip().lower() == 'supabase',
    'https_frontend_origin': (values.get('FRONTEND_PUBLIC_URL') or '').startswith('https://'),
    'signing_secret_at_least_32_characters': len(values.get('JWT_SECRET_KEY') or '') >= 32,
}
os.environ.update(APP_ENV='production', MENTOR_CODE_EXECUTION='restricted',
                  MENTOR_CODE_EXECUTION_ACK='not-a-sandbox-single-tenant')
checks['production_execution_cannot_be_enabled_by_ack'] = execution_mode()[0] == 'disabled'
os.environ.update(APP_ENV='development', MULTI_TENANT='true')
checks['multi_tenant_execution_disabled'] = execution_mode()[0] == 'disabled'
result = {'checks': checks, 'production_configuration_ready': all(checks.values()),
          'database_contacted': False, 'configuration_modified': False,
          'note': 'Development configuration is preserved. Human teaching acceptance and hardened hosting remain separate gates.'}
print(json.dumps(result, indent=2))
sys.exit(0 if result['production_configuration_ready'] else 1)
