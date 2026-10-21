"""Read-only independent review of additive v5 proposal, not an activation."""
import hashlib
import json
from pathlib import Path

here = Path(__file__).resolve().parent
root = here.parents[2]
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
live = root / '.cache/sync-router/manifest.json'
proposed = here / 'router-v5-diagnostic-proposed-manifest.json'
assert sha(live) == '47627a64f80aba7bc5165673c9028e4bea255ebe630c889a165845ae2cbd6bc4'
assert sha(proposed) == '4aecec18300089d89596e4a5dd37c8a2de621fb187d3d46471dadd87fd24a6a3'
before = json.loads(live.read_bytes())
after = json.loads(proposed.read_bytes())
assert len(before['entries']) == 14 and len(after['entries']) == 15
assert after['entries'][:14] == before['entries']
assert {k: v for k, v in after.items() if k != 'entries'} == {k: v for k, v in before.items() if k != 'entries'}
entry = after['entries'][-1]
assert entry == {
 'name': 'dsh_runtime_verified_rc2_installer_v5_diagnostic',
 'src': 'cache/ai-tools/provider-subscription-audit-20261021/candidates-v5-diagnostic/install_verified_dsh.py',
 'dst': '/home/trader/ai-setup/install_verified_dsh_v5_diagnostic.py', 'mode': '0644',
 'test': {'cwd': 'cache/ai-tools/provider-subscription-audit-20261021',
          'argv': ['{python}', '-I', '-S', '-B', 'validate_v5_diagnostic_deploy_inputs_01a16039.py']},
 'after': ['/usr/local/bin/python3', '-I', '-S', '-B', '/home/trader/ai-setup/install_verified_dsh_v5_diagnostic.py', '--start-staged-install'],
 'restart': None}
assert sha(here / 'candidates-v5-diagnostic/install_verified_dsh.py') == '7188ab7141132a61a6e0c1341b84d608acc96ab46b43e737f742aa067cd97529'
assert sha(here / 'validate_v5_diagnostic_deploy_inputs_01a16039.py') == '9c2fbcfc42aaedf949fade817128d2248793e36f84a1520468bceac82e75f162'
assert sha(here / 'v5-diagnostic-root-review-01a16039.json') == '2b7e9f2ab26760ef47140388b103ee62000374eaa259477d1ef0305fd5436972'
target = here / 'router-v5-diagnostic-root-proposal-review-01a16039.json'
assert not target.exists()
target.write_text(json.dumps({'status': 'CLEAR_ADDITIVE_INACTIVE_PROPOSAL',
 'original14_entries_and_all_settings_exact': True, 'live_manifest_raw_unchanged': True,
 'proposal_sha256': sha(proposed), 'precopy_helper_sha256': sha(here / 'validate_v5_diagnostic_deploy_inputs_01a16039.py'),
 'review': 'One separately named script only, immutable candidate source pinned. Original14 destinations remain exact. Precopy pins wheel, all76 local cases and immutable Linux76/CLI raw proofs. New after only asks guarded async one-shot start; no restart. Pure status must establish any terminal outcome. Normal synchronizer tests/copy/after/rollback remain mandatory.',
 'pending': 'Second independent source/lifecycle review before activation. Precopy not yet run. No router launch or installation acceptance asserted.'}, indent=2)+'\n')
print(json.dumps({'receipt': str(target), 'sha256': sha(target)}))
