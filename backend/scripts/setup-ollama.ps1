# Configure the AI Mentor for a local Ollama server (see docs/ollama-mentor-setup.md).
# Run from backend/ AFTER installing Ollama:  powershell -ExecutionPolicy Bypass -File scripts\setup-ollama.ps1
# Idempotent: existing MENTOR_* lines in .env are left untouched (an old MENTOR_PROVIDER=openai_compatible
# pointing at http://localhost:11434/v1 keeps working; MENTOR_PROVIDER=ollama is preferred).
# Everything runs locally and free: no API key is needed and hosted AI APIs are refused by the backend.
param(
    [string]$ChatModel = 'qwen2.5:3b',
    [string]$EmbeddingModel = 'nomic-embed-text'
)
$ErrorActionPreference = 'Stop'
$python = Join-Path $PSScriptRoot '..\..\backend-venv\Scripts\python.exe'
$envFile = Join-Path $PSScriptRoot '..\.env'

if (-not (Get-Command ollama -ErrorAction SilentlyContinue)) {
    throw 'Ollama is not installed. Install it first: winget install Ollama.Ollama'
}
try { Invoke-RestMethod http://localhost:11434/api/tags -TimeoutSec 5 | Out-Null }
catch { throw 'Ollama server is not reachable on http://localhost:11434. Start Ollama from the Start menu.' }

ollama pull $ChatModel
ollama pull $EmbeddingModel

# Server-wide context window and keep-alive (take effect after Ollama restarts).
if ($env:OLLAMA_CONTEXT_LENGTH -ne '8192') { setx OLLAMA_CONTEXT_LENGTH 8192 | Out-Null; $restart = $true }
if ($env:OLLAMA_KEEP_ALIVE -ne '30m') { setx OLLAMA_KEEP_ALIVE 30m | Out-Null; $restart = $true }

$settings = [ordered]@{
    MENTOR_PROVIDER        = 'ollama'
    MENTOR_BASE_URL        = 'http://localhost:11434'
    MENTOR_MODEL           = $ChatModel
    MENTOR_EMBEDDING_MODEL = $EmbeddingModel
    MENTOR_TIMEOUT         = '60'
    MENTOR_NUM_CTX         = '8192'
    MENTOR_KEEP_ALIVE      = '30m'
    MENTOR_MAX_CONTEXT     = '8000'
}
$current = Get-Content $envFile -Raw
$added = @()
foreach ($key in $settings.Keys) {
    if ($current -notmatch "(?m)^\s*$key=") { $added += "$key=$($settings[$key])" }
}
if ($added) {
    Add-Content -Path $envFile -Encoding utf8 -Value (@('', '# AI Mentor - local Ollama') + $added)
    Write-Host "Added to .env: $($added -join ', ')"
} else { Write-Host '.env already has MENTOR_* settings; left unchanged.' }

if ($restart) { Write-Host 'Quit Ollama from the tray and reopen it so the new context window applies, then re-run this script to verify.' }

Push-Location (Join-Path $PSScriptRoot '..')
try {
    & $python -m app.commands.check_mentor
    if ($LASTEXITCODE -ne 0) { throw 'Live Mentor check failed; see message above.' }
    & $python -m app.commands.sync_mentor_knowledge --dry-run
    Write-Host 'Next: restart uvicorn (it does not reload .env), then run'
    Write-Host '  ..\backend-venv\Scripts\python.exe -m app.commands.sync_mentor_knowledge'
    Write-Host 'or use Admin > Mentor documents > "Sync catalog to Mentor".'
} finally { Pop-Location }
