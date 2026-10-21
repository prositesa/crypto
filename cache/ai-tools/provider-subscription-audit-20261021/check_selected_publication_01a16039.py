"""Verify selected known safe code/evidence/memory against pinned published refs."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys

root = Path('C:/Users/NSDAA/CRYPTO')
here = Path(__file__).resolve().parent
label, = sys.argv[1:]
assert label.isalnum()
target = here / ('selected-publication-01a16039-' + label + '.json')
assert not target.exists()
rev = lambda name: subprocess.check_output(['git', 'rev-parse', name], cwd=root).decode().strip()
code, state = rev('origin/main'), rev('origin/sync-state')
selected = []
for relative in ('src/trader/risk/engine.py', 'src/trader_domain/risk_evaluate.py',
                 'src/trader_domain/risk_verify.py', 'tests/unit/risk/test_engine_feasibility.py',
                 'docs/HANDOFF.md', 'docs/spec/readme-answers.md'):
    selected.append((code, relative, root / relative))
memory = Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory')
for name in ('MEMORY.md', 'project_ai-trader-desktop.md'):
    selected.append((state, 'claude-memory/' + name, memory / name))
names = ['install_verified_dsh.py', 'test_install_verified_dsh.py', 'frozen-v4f-pins.json',
         'installer-v4f-tests-receipt.json', 'installer-v4f-tests.stderr.txt',
         'installer-v4f-missing-v2-receipt.json', 'installer-v4f-missing-v2.stdout.txt',
         'installer-v4f-full-receipt.json', 'installer-v4f-full.stdout.txt',
         'independent-v4f-review-01a16039.json', 'v4f-runtime-peer-01a16039-final.json',
         'v4f-proposal-precopy-peer-01a16039.json', 'v4f-selected-deploy-attempt1-receipt.json',
         'router-watch225-v4f-observation.json', 'router-ssh-phase-01a16039.json',
         'router-v1-terminal-identity-01a16039.json', 'router-v4f-post-terminal-resources-01a16039.json']
for name in names:
    p = here / name
    selected.append((state, 'cache/' + p.relative_to(root / '.cache').as_posix(), p))
for relative in ('minimum-feasibility-v1/focused-root-audit-run0001.json',
                 'minimum-feasibility-v1/focused-root-audit-run0002.json',
                 'minimum-feasibility-v1/fixture-root-audit-run0001.json',
                 'minimum-feasibility-v1/compat-root-audit-run0001.json',
                 'minimum-feasibility-v1/r11-minimum-red-peer-01a16039.json',
                 'minimum-feasibility-v1/r11-minimum-fixture-peer-01a16039-final.json'):
    p = root / '.cache/p4-impl/R11/resume-20261019' / relative
    selected.append((state, 'cache/' + p.relative_to(root / '.cache').as_posix(), p))
selected.append((state, 'router/manifest.json', root / '.cache/sync-router/manifest.json'))
rows = []
for ref, remote_path, local_path in selected:
    local = local_path.read_bytes()
    result = subprocess.run(['git', 'show', ref + ':' + remote_path], cwd=root, capture_output=True)
    published = result.stdout if result.returncode == 0 else None
    row = {'local': str(local_path), 'ref': ref, 'published_path': remote_path,
           'local_sha256': hashlib.sha256(local).hexdigest(), 'present': published is not None,
           'raw_exact': published == local}
    if published is not None:
        row['published_sha256'] = hashlib.sha256(published).hexdigest()
        if not row['raw_exact']:
            row['LF_normalization_only'] = local.replace(b'\r\n', b'\n') == published.replace(b'\r\n', b'\n')
    rows.append(row)
receipt = {'code_ref': code, 'state_ref': state, 'selected_count': len(rows),
           'raw_exact_count': sum(row['raw_exact'] for row in rows),
           'all_selected_raw_exact': all(row['raw_exact'] for row in rows), 'rows': rows,
           'scope': 'Only explicitly selected paths; not a claim for entire cache, accounts, final gate or installed provider health.'}
target.write_text(json.dumps(receipt, indent=2)+'\n')
print(json.dumps({k: v for k, v in receipt.items() if k != 'rows'}))
print(json.dumps({'not_raw_exact': [row for row in rows if not row['raw_exact']]}))
