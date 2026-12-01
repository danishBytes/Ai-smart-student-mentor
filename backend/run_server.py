"""Start the API with the provisioned least-privilege runtime credentials."""
from pathlib import Path
from dotenv import load_dotenv

if __name__ == '__main__':
    root = Path(__file__).resolve().parent
    runtime = root / '.env.runtime'
    if not runtime.exists():
        raise SystemExit('Missing .env.runtime. Run scripts/setup_runtime_access.py after verifying a primary backup.')
    load_dotenv(root / '.env')
    load_dotenv(runtime, override=True)
    import uvicorn
    uvicorn.run('app.main:app', host='127.0.0.1', port=8000)
