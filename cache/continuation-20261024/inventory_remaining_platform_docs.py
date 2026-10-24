from pathlib import Path
import collections
import hashlib
import json
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
tree = Path('C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO')
out = root / '.cache/continuation-20261024/linux-runtime-reconciliation/remaining-doc-inventory'
out.mkdir(exist_ok=True)
proc = subprocess.run(['rg', '-n', '-i', '-e', 'windows|credential manager|dpapi|job object|task scheduler|powershell|laptop|windowsvault', 'docs', 'AGENTS.md', 'pyproject.toml', '-g', '*.md', '-g', '*.toml'], cwd=tree, capture_output=True, text=True, encoding='utf-8')
assert proc.returncode in (0, 1), proc.stderr
(out / 'raw.txt').write_text(proc.stdout, encoding='utf-8', newline='\n')
groups = collections.defaultdict(list)
for line in proc.stdout.splitlines():
    name, number, text = line.split(':', 2)
    name = name.replace('\\', '/')
    groups[name].append({'line': int(number), 'text': text})
owned = {'docs/master-prompt.md', 'docs/spec/master-prompt.md', 'docs/ARCHITECTURE.md', 'docs/SECURITY.md', 'docs/DEPLOYMENT_DESKTOP.md', 'docs/GLOSSARY.md', 'docs/HANDOFF.md', 'docs/spec/readme-answers.md', 'docs/spec/RULES-PRECEDENCE.md', 'AGENTS.md', 'pyproject.toml'}
for name, rows in sorted(groups.items()):
    if name not in owned and not name.startswith('docs/evidence/'):
        print(json.dumps({'path': name, 'hits': len(rows), 'samples': [{'line': r['line'], 'text': r['text'][:220]} for r in rows[:6]]}))
print('COUNTS', json.dumps({name: len(rows) for name, rows in groups.items()}, ensure_ascii=False))
(out / 'inventory.json').write_text(json.dumps({'raw_sha256': hashlib.sha256(proc.stdout.encode()).hexdigest(), 'groups': groups}, indent=2, ensure_ascii=False), encoding='utf-8', newline='\n')
text = (tree / 'pyproject.toml').read_text(encoding='utf-8')
labels = [line.split('=', 1)[1].strip().strip('"') for line in text.splitlines() if 'only the admin package may reach' in line]
for label in labels:
    hit = subprocess.run(['rg', '-n', '-F', label, 'tests'], cwd=tree, capture_output=True, text=True, encoding='utf-8')
    print('CONTRACT_LABEL_REFERENCES', hit.stdout)
