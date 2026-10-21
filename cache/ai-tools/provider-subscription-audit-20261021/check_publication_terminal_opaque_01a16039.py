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

for name in ('src/trader/risk/paper_config.py', 'src/trader/risk/memory_store.py',
             'src/trader/admin/ctl/virtual_account.py', 'tests/unit/ctl/test_paper_fee_wiring.py',
             'tests/unit/ctl/test_native_risk_policy_binding.py', 'tests/unit/ctl/test_stage_a_wiring.py'):
    selected[('code', name)] = repo / name
binding = repo / '.cache/p4-impl/R11/resume-20261019/native-configured-binding-v1'
for name in ('actual-adoption-six-v1.json', 'actual148-before-v1.json',
             'actual148-root-audit-v1.json', 'actual148-independent-completed-audit-v1.json',
             'whole-before-01a16039.json', 'whole-host-01a16039-receipt.json',
             'whole-root-audit-01a16039-v1.json', 'whole-independent-completed-audit-01a16039-v1.json'):
    path = binding / name
    if path.is_file():
        cache(path)
for folder in ('R11-CONFIGURED-BINDING-ACTUAL148', 'R11-CONFIGURED-BINDING'):
    for path in (repo / '.cache/linux-gate' / folder / 'run-0001').iterdir():
        if path.is_file():
            cache(path)
for folder in ('vault-contract-v1', 'file-header-v1'):
    base = security / folder
    for name in ('packet.json', 'root-review-01a16039.json'):
        cache(base / name)
for name in ('src/trader_safebox/vault/fileformat.py', 'src/trader_safebox/vault/errors.py',
             'src/trader_safebox/vault/vault.py', 'src/trader_safebox/vault/memory.py',
             'tests/safebox/vault/test_file_header.py', 'tests/safebox/vault/test_portable_contract.py'):
    cache(security / 'file-header-v1/source' / name)
for name in ('v6-startup-candidate-packet-01a16039.json',
             'v6-startup-root-review-01a16039.json',
             'v6-startup-peer-review-linux-mail-01a16039.json',
             'v6-startup-diagnostic-design-01a16039.json'):
    path = here / name
    if path.is_file():
        cache(path)
for path in (here / 'candidates-v6-startup').iterdir():
    if path.is_file() and path.suffix in ('.py', '.json'):
        cache(path)
for name in ('v6-v2-local-packet-01a16039.json', 'v6-v2-frozen-pins-01a16039.json',
             'v6-v2-source-test-reuse-proof-01a16039.json', 'v6-v2-harness-epoch-addendum-01a16039.json',
             'v6-v2-root-review-01a16039.json', 'v6-v2-peer-review-linux-mail-01a16039.json',
             'router-v6-startup-proposed-manifest-01a16039.json',
             'validate_v6_startup_deploy_inputs_01a16039.py',
             'router-v6-startup-root-proposal-review-01a16039.json',
             'v6-v2-manifest-proposal-peer-linux-mail-01a16039.json',
             'v6-startup-activation-01a16039.json', 'v6-startup-selected-deploy-attempt1.json'):
    path = here / name
    if path.is_file():
        cache(path)
for name in json.loads((here / 'v6-v2-deploy-evidence-pins-01a16039.json').read_text())['pins']:
    cache(here / name)
for name in ('packet.json', 'root-review-01a16039.json',
             'source/src/trader_safebox/vault/subkeys.py', 'source/tests/safebox/vault/test_subkeys.py',
             'api-run0001/receipt.json', 'mutation-run0001/receipt.json'):
    cache(security / 'subkeys-v1' / name)
for run in ('run0002', 'run0003', 'run0004'):
    base = security / 'subkeys-v1/runs' / run
    cache(base / 'receipt.json')
    for path in base.glob('*.txt'):
        cache(path)

for name in ('router-v6-watch262-deploy-01a16039.json',
             'read_router_v6_startup_01a16039.py', 'read_v6_terminal_identity_01a16039.py',
             'read_v6_post_failure_resources_01a16039.py', 'analyze_v6_terminal_01a16039.py',
             'router-v6-startup-status-poll1.json', 'router-v6-startup-status-poll2.json',
             'router-v6-startup-status-poll3.json', 'router-v6-terminal-identity-final1.json',
             'router-v6-completed-sample-analysis-01a16039.json',
             'router-v6-post-failure-resources-snapshot1.json',
             'router-v6-terminal-peer-review-worker-01a16039.json',
             'terminal-opaque-checkpoint-01a16039.json', 'checkpoint_terminal_opaque_01a16039.py'):
    cache(here / name)
base = security / 'authenticated-payload-v1/nonce-callback-v2'
packet = json.loads((base / 'packet.json').read_text())
for name in ('packet.json', 'root-review-01a16039.json', 'review_root_01a16039.py',
             'review_root_01a16039-initial-count-stop.py'):
    cache(base / name)
new_sources = {packet['source'], packet['tests'], 'src/trader_safebox/vault/errors.py'}
for name in packet['evidence_pins']:
    if not name.startswith('source/') or name.removeprefix('source/') in new_sources:
        cache(base / name)
for record in packet['history_pins']:
    cache(security / record['path'])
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
