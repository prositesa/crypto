"""Check selected bounded current proof/source bytes; do not override sync filters."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys

repo = Path('C:/Users/NSDAA/CRYPTO')
here = Path(__file__).resolve().parent
label, = sys.argv[1:]
assert label.isalnum()
rev = lambda ref: subprocess.check_output(['git', 'rev-parse', ref], cwd=repo).decode().strip()
code, state = rev('origin/main'), rev('origin/sync-state')
selected = {}
def cache(path):
    selected[('state', 'cache/' + path.relative_to(repo / '.cache').as_posix())] = path
for name in ('docs/HANDOFF.md', 'docs/spec/readme-answers.md', 'src/trader/risk/engine.py',
             'src/trader_domain/risk_evaluate.py', 'src/trader_domain/risk_verify.py', 'tests/unit/risk/test_engine_feasibility.py'):
    selected[('code', name)] = repo / name
for name in ('MEMORY.md', 'project_ai-trader-desktop.md'):
    selected[('state', 'claude-memory/' + name)] = Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory') / name
selected[('state', 'router/manifest.json')] = repo / '.cache/sync-router/manifest.json'
for name in ('v5-diagnostic-candidate-packet-01a16039.json', 'v5-diagnostic-root-review-01a16039.json',
             'v5-diagnostic-peer-review-linux-mail-01a16039.json', 'router-v5-diagnostic-root-proposal-review-01a16039.json',
             'v5-diagnostic-activation-01a16039.json', 'v5-diagnostic-selected-deploy-attempt1.json',
             'router-v1-terminal-identity-01a16039.json', 'router-v4f-post-terminal-resources-01a16039.json'):
    cache(here / name)
packet = json.loads((here / 'v5-diagnostic-candidate-packet-01a16039.json').read_text())
for name in packet['candidate_pins']:
    cache(here / 'candidates-v5-diagnostic' / name)
for receipt in packet['validation']['receipts'].values():
    cache(here / receipt['path'])
    for name in receipt['raw_sha256']:
        cache(here / name)
base = repo / '.cache/p4-impl/R11/resume-20261019/minimum-feasibility-v1'
for name in ('combined-before-01a16039.json', 'combined-host-01a16039-receipt.json',
             'combined-root-audit-01a16039-v1.json', 'combined-independent-full-audit-01a16039.json'):
    cache(base / name)
for path in (repo / '.cache/linux-gate/R11-STAGEA-MINIMUM/run-0001').iterdir():
    if path.is_file():
        cache(path)
security = repo / '.cache/si-design/linux-vault-key-20261021'
for folder, key in (('secret-masker-v1', 'candidate_pins'), ('keyintake-v1', 'current_candidate_pins')):
    base = security / folder
    cache(base / 'packet.json')
    packet = json.loads((base / 'packet.json').read_text())
    for name in packet[key]:
        cache(base / 'source' / name)
cache(security / 'keyintake-v1/peer-review-01a16039-keyintake.json')
cache(security / 'secret-masker-v1/root-review-01a16039.json')
for name in ('recipe.json', 'restore.py', 'local-proof.json'):
    cache(security / 'portable-fixture-restore-01a16039' / name)
for name in ('router-v5-diagnostic-status-poll2.json', 'router-v5-terminal-identity-01a16039.json',
             'router-v5-post-failure-constraints-01a16039.json', 'router-v5-post-failure-memory-high-01a16039.json'):
    cache(here / name)
for name in ('correction-packet.json', 'root-review-01a16039.json', 'peer-addendum-01a16039.json'):
    cache(security / 'keyintake-v1/retained-wipe-oracle-v2' / name)
rows = []
for (kind, name), path in selected.items():
    ref = code if kind == 'code' else state
    local = path.read_bytes()
    done = subprocess.run(['git', 'show', ref + ':' + name], cwd=repo, capture_output=True)
    remote = done.stdout if done.returncode == 0 else None
    rows.append({'path': name, 'local_sha256': hashlib.sha256(local).hexdigest(),
                 'present': remote is not None, 'raw_exact': remote == local})
out = here / ('selected-checkpoint-publication-01a16039-' + label + '.json')
assert not out.exists()
result = {'code_ref': code, 'state_ref': state, 'selected': len(rows),
          'raw_exact': sum(row['raw_exact'] for row in rows), 'rows': rows,
          'scope': 'Selected current bounded sources/receipts only. Missing safe proof needs normal sync; no filter override or complete-cache claim.'}
out.write_text(json.dumps(result, indent=2)+'\n')
print(json.dumps({k:v for k,v in result.items() if k != 'rows'}))
print(json.dumps({'not_exact': [row for row in rows if not row['raw_exact']]}))
