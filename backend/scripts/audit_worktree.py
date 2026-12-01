"""Classify every changed file and scan candidate text without printing secret values."""
import hashlib
import json
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[2]
git = ['git', '-c', f'safe.directory={ROOT.as_posix()}']
status = subprocess.check_output([*git, 'status', '--porcelain=v1', '-z', '--untracked-files=all'], cwd=ROOT).decode()
entries, findings = [], []
rules = {
    'private_key': re.compile(r'-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----'),
    'jwt_literal': re.compile(r'eyJ[A-Za-z0-9_-]{20,}\.[A-Za-z0-9_-]{20,}\.[A-Za-z0-9_-]{20,}'),
    'github_token': re.compile(r'(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,})'),
    'credential_url': re.compile(r'(?:postgres(?:ql)?|https?)://[^\s/:]+:[^\s/@]{4,}@'),
}
for record in status.split('\0'):
    if not record:
        continue
    state, name = record[:2], record[3:]
    path = ROOT / name
    category = ('project documentation' if path.suffix in ('.md', '.sql') else
                'dependency manifest' if path.name in ('package.json', 'package-lock.json', 'requirements.txt') else
                'test/verification tooling' if '/tests/' in name or '/e2e/' in name or '/scripts/' in name else
                'source/configuration' if path.suffix in ('.py', '.ts', '.tsx', '.cjs', '.mjs', '.css', '.json') or
                path.name in ('.gitignore', '.env.example') else 'requires classification')
    row = dict(path=name, status=state, classification=category)
    if path.is_file():
        data = path.read_bytes()
        row.update(bytes=len(data), sha256=hashlib.sha256(data).hexdigest())
        try:
            text = data.decode('utf-8-sig')
        except UnicodeDecodeError:
            row['classification'] = 'binary artifact: exclude pending review'
        else:
            for label, rule in rules.items():
                for match in rule.finditer(text):
                    findings.append(dict(path=name, rule=label, line=text[:match.start()].count('\n') + 1))
    entries.append(row)
out = ROOT / 'docs/completion-evidence/current-2026-11-26/worktree-audit.json'
out.write_text(json.dumps(dict(files=entries, findings=findings), indent=2), encoding='utf-8')
print(json.dumps(dict(files=len(entries), findings=findings,
                     unclassified=[r['path'] for r in entries if r['classification'] == 'requires classification']), indent=2))
