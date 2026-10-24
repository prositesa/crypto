from pathlib import Path
import ast
import hashlib
import json
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
tree = Path('C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO')
base = root/'.cache/continuation-20261024'
out = base/'linux-runtime-reconciliation/core-format-checkpoint'
assert not out.exists()
out.mkdir()
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def git(t, *a):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *a], cwd=t, text=True, encoding='utf-8').strip()
receipt = base/'windows-runtime-audit/linux-vault-recovery/format-key-candidate/proof/source-ready.json'
assert sha(receipt) == '356235687054edb6d62a1f62795ad85188b4b8893c811cc17130a1fd33d230f1'
proposal = json.loads(receipt.read_text(encoding='utf-8'))
source = Path(proposal['cache_source'])
records = []
assert not git(tree, 'status', '--porcelain')
for name, details in proposal['files'].items():
    original = source/name
    target = tree/name
    assert not target.exists(), name
    assert sha(original) == details['sha256'], name
    if name.endswith('.py'):
        ast.parse(original.read_text(encoding='utf-8'))
    records.append({'path': name, 'candidate': str(original), 'after_sha256': details['sha256'], 'before_sha256': None})
errors = base/'windows-runtime-audit/linux-vault-recovery/transaction-owner-candidate/src/trader/admin/vault/errors.py'
assert sha(errors) == 'dcdb5bae4ba24c8660d57b6f4e01871ad022d9b289a6519165140369b7a2992d'
assert sha(tree/'src/trader/admin/vault/errors.py') == 'ef412390d06e43cb4af8c6a652c9f89dca58d8d64ac487b582abb91dd99c1100'
ast.parse(errors.read_text(encoding='utf-8'))
records.append({'path': 'src/trader/admin/vault/errors.py', 'candidate': str(errors), 'before_sha256': sha(tree/'src/trader/admin/vault/errors.py'), 'after_sha256': sha(errors)})
assert len(records) == 13
metadata = ['tests/architecture/rules/scope.py', 'tests/architecture/test_tripwires.py', 'tests/unit/boundary/test_scope_rule.py', 'pyproject.toml', 'tests/architecture/rules/contracts.py']
metadata_preimages = {name: sha(tree/name) for name in metadata}
for rec in records:
    target = tree/rec['path']
    if target.exists():
        dest = out/'originals'/rec['path']
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(target.read_bytes())
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(Path(rec['candidate']).read_bytes())
updates = []
for number, t in enumerate((tree, root)):
    p = t/'docs/HANDOFF.md'
    raw = p.read_bytes()
    hand = raw.decode('utf-8')
    (out/f'{number}.HANDOFF.before.md').write_bytes(raw)
    old = '  KR4 exact12 candidate35623568 is frozen, Ruff/format GREEN; actual-worktree mypy/native0.\n  Handoff_audit owns exact4 transaction/error/IO/state files, candidate under review, not accepted.\n'
    new = ('  KR4 exact12 format/key source35623568 plus frozen errorsdcdb5bae are now applied to the\n'
           '  actual task worktree in this source checkpoint.94mapped source nodes/399assertions and\n'
           '  public KAT retained; Ruff/format GREEN, actual-worktree mypy/native0. No fullL6 claim.\n'
           '  Handoff_audit owns exact4 transaction/error/IO/state files; only the coordinated errors\n'
           '  dependency is applied, public writer/IO/state tests still cached and under peer review.\n'
           '  ROOT now CLAIMS exact5 functional architecture/contract metadata paths listed in the\n'
           '  core-format-checkpoint receipt. After successfulsync add only the authorized one-row\n'
           '  LINUX_PORT_GRANTS and AEAD/HKDF import fences/pins; preserve all generic scanner rules.\n')
    assert hand.count(old) == 1
    hand = hand.replace(old, new, 1)
    hand = hand.replace('- **NEXT:** documentation PR17 is merged and received on the active branches. Update the same\n  shared memory, review/apply the sealed Linux vault components, and continue real CLI integration\n  with focused meaningful Linux/ARM checks; no full-migration claim before acceptance.', '- **NEXT:** sync this source checkpoint and exact5 metadata claims; implement the authorized\n  architecture/contract integration, review the public FileVault/CLI proposals and claim their\n  exact remaining integration files. Run meaningful actual Linux checks on the changed CORE\n  namespace, without replaying the old SI3 campaign. Full runtime migration remains OPEN.')
    a = hand.index('|---|---|---|\n', hand.index('## Work board ('))+len('|---|---|---|\n')
    assert '| Linux L6 functional scope and import contracts |' not in hand
    hand = hand[:a]+'| Linux L6 functional scope and import contracts | win-naji; Codex01a16a93 ROOT; codex/linux-runtime-reconciliation | CLAIMED exact5 scope.py/test_tripwires.py/tests-unit-boundary-test_scope_rule.py/pyproject.toml/contracts.py, detailed core-format-checkpoint receipt. Source AFTER successfulsync: one explicit authorized fileformat CRED row, AEAD/HKDF import fences and independent pins. No generic scanner, unrelated grant, financial rule or existing Windows fence relaxed. |\n'+hand[a:]
    lines = hand.splitlines()
    for i, line in enumerate(lines):
        if line.startswith('| Linux L6 CORE format/key reuse (A3) |'):
            parts = line.split('|')
            parts[3] = ' SOURCE CHECKPOINT exact12 candidate35623568 plus coordinated errorsdcdb5bae applied in task worktree.94mappedsource nodes/399assertions/sharedKAT retained; Ruff/format GREEN. ActualWT mypy/native0 and publicwriter/CLI/architecture/fullL6 acceptance OPEN; no old1429 replay. ROOT owns Git/integration, KR4 independent writer review. '
            lines[i] = '|'.join(parts)
    hand = '\n'.join(lines)+'\n'
    assert p.read_bytes() == raw
    p.write_text(hand, encoding='utf-8', newline='\n')
    paths = [*[r['path'] for r in records], 'docs/HANDOFF.md'] if t == tree else ['docs/HANDOFF.md']
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'diff', '--check', '--', *paths], cwd=t, check=True)
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'add', '--', *paths], cwd=t, check=True)
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'commit', '-m', 'vault: recover native Linux format and key foundation with exact provenance'], cwd=t, check=True)
    branch = git(t, 'branch', '--show-current')
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'push', 'origin', branch], cwd=t, check=True)
    updates.append({'branch': branch, 'head': git(t, 'rev-parse', 'HEAD')})
result = {'updates': updates, 'source_paths': records, 'new_ROOT_metadata_claim': metadata_preimages, 'metadata_source_release': 'WAIT_SUCCESSFUL_SYNC', 'functional_native_or_product_imports': 0, 'actual_WT_mypy': 'PENDING', 'full_L6_or_runtime_migration': 'OPEN'}
(out/'receipt.json').write_text(json.dumps(result, indent=2), encoding='utf-8', newline='\n')
print(json.dumps({'updates': updates, 'source_paths': len(records), 'metadata_claim_paths': len(metadata), 'native': 0, 'source_release': 'WAIT_SUCCESSFUL_SYNC'}), flush=True)
