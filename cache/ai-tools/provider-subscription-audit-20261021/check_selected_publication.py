"""Compare selected safe current files to fetched main/sync-state blobs, without dumping them."""
import hashlib
import json
import subprocess
from pathlib import Path

root = Path(__file__).resolve().parent
repo = root.parents[2]
output = root / 'selected-final-publication.json'
assert not output.exists(), 'Preserve old audit result; use explicit next receipt'

def git(*args):
    return subprocess.check_output(['git', *args], cwd=repo, stderr=subprocess.PIPE)

main = git('rev-parse', 'origin/main').decode().strip()
state = git('rev-parse', 'origin/sync-state').decode().strip()
rows = []

def compare(local, reference, remote_path):
    actual = Path(local).read_bytes()
    item = {'path': str(local), 'ref': reference, 'remote_path': remote_path,
            'local_sha256': hashlib.sha256(actual).hexdigest()}
    try:
        remote = git('show', reference + ':' + remote_path)
        item.update(remote_sha256=hashlib.sha256(remote).hexdigest(), exact=actual == remote)
    except subprocess.CalledProcessError:
        item.update(exact=False, status='NOT_PRESENT_IN_FETCHED_REF')
    rows.append(item)

for relative in ('docs/HANDOFF.md', 'docs/research/ai-providers.md', 'docs/spec/readme-answers.md'):
    compare(repo / relative, main, relative)
selected = [
    'install_verified_dsh.py', 'test_install_verified_dsh.py', 'adoption-receipt.json',
    'router-manifest-addition-receipt.json', 'independent-installer-review-v1.json',
    'independent-installer-review-v2.json', 'independent-v2-runtime-result-review.json',
    'installer-v2-linux-tests-receipt.json', 'installer-v2-linux-tests.stdout.txt',
    'installer-v2-linux-tests.stderr.txt', 'installer-v2-offline-real-receipt.json',
    'installer-v2-offline-real.stdout.txt', 'installer-v2-offline-real.stderr.txt',
    'qwen-independent.json', 'mistral-independent.json', 'kimi-independent.json',
    'claude-agy-independent.json', 'codex-copilot-reviewed.json', 'grok-reviewed.json',
    'selected-deploy-receipt.json', 'router-install-readback.json',
    'selected-deploy-attempt2-receipt.json', 'selected-deploy-attempt3-receipt.json',
    'router-install-readback-attempt2.json', 'own-autodeploy-withdrawal.json',
    'router-manifest-no-site-rearm.json', 'router-no-site-ready-check.json',
    'router-interpreter-diagnostic.json', 'router-minimal-readiness.json',
    'adoption-v3-receipt.json', 'independent-installer-review-v3.json',
    'independent-v3-runtime-result-review.json', 'installer-v3-linux-tests-receipt.json',
    'installer-v3-linux-tests.stderr.txt', 'installer-v3-offline-real-receipt.json',
    'installer-v3-offline-real-run2-receipt.json', 'installer-v3-offline-real-run2.stdout.txt',
    'installer-v3-offline-real-run2.stderr.txt', 'router-staged-two-entry-manifest.json',
    'staged-selected-deploy-receipt.json', 'staged-selected-deploy.stdout.txt',
    'validate_staged_deploy_inputs.py',
    'router-staged-versioned-target-manifest.json', 'independent-staged-manifest-review.json',
    'staged-selected-deploy-attempt2-receipt.json', 'staged-selected-deploy-attempt2.stdout.txt',
    'router-install-readback-attempt3.json',
]
for name in selected:
    local = root / name
    if local.exists():
        compare(local, state, 'cache/ai-tools/provider-subscription-audit-20261021/' + name)
compare(repo / '.cache/sync-router/manifest.json', state, 'router/manifest.json')
compare(repo / '.cache/brain-design/PLAN.md', state, 'cache/brain-design/PLAN.md')
memory = Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_ai-trader-desktop.md')
compare(memory, state, 'claude-memory/project_ai-trader-desktop.md')
receipt = {'main': main, 'sync_state': state, 'scope': 'Only the explicitly listed files; not all cache or large downloadable artifacts',
           'exact': sum(row['exact'] for row in rows), 'count': len(rows), 'files': rows}
output.write_text(json.dumps(receipt, indent=2) + '\n')
print(json.dumps({k:v for k,v in receipt.items() if k != 'files'}, indent=2))
print(json.dumps([row for row in rows if not row['exact']], indent=2))
raise SystemExit(0 if receipt['exact'] == receipt['count'] else 1)
