"""Create the expressly delegated never-merge branch, claim documents only."""
from pathlib import Path
import hashlib
import json
import subprocess

C = Path('C:/Users/NSDAA/CRYPTO')
R = C / '.claude/worktrees/p6-b6-pipe-mutant-01a20b61-never-merge'
BR = 'codex/p6-b6-pipe-mutant-01a20b61-never-merge'
H = 'e191dd12a31089c465ce56c54016e378a58c9b56'
CLAIM = 'a175cf06a1ff80b498b13eb3f48ba39403c6755c'
I = C / '.cache/integration/p6-scaffold-reconcile-01a20b61/b6-partial-pipe-mutant-v1'
O = I.parent / 'b6-partial-pipe-mutant-actual-v1'
git = lambda *args: subprocess.check_output(['git', '-C', str(C), *args])
sha = lambda raw: hashlib.sha256(raw).hexdigest()
assert sha((I / 'MANIFEST.json').read_bytes()) == '61613524199029a0963cf0115c713d24c846a50341597b72c5a0741c08fe009f'
assert sha((I / 'B6_PARTIAL_PIPE_NEVER_MERGE.full-index.patch').read_bytes()) == 'a8850a211c298cfd1d1d0db55a3347a36c6b01231d18dfac043042b95a21860a'
assert 'P6-B6-ACTUAL-SOURCE-JOIN-AND-CAUSAL-MUTANT-CLAIM-20261125' in git('show', CLAIM + ':docs/HANDOFF.md').decode()
assert not R.exists() and not O.exists()
probe = subprocess.run(['git', '-C', str(C), 'show-ref', '--verify', '--quiet', 'refs/heads/' + BR], capture_output=True)
assert probe.returncode == 1
subprocess.run(['git', '-C', str(C), 'worktree', 'add', '-b', BR, str(R), H], check=True, capture_output=True)
g = lambda *args: subprocess.check_output(['git', '-C', str(R), *args])
assert g('rev-parse', 'HEAD').decode().strip() == H and not g('status', '--porcelain').strip()
entries = {
'docs/HANDOFF.md': '- **P6-B6-PIPE-MUTANT-ISOLATED-CLAIM-20261125:** Codex01a20b61 / p6_scaffold_reconcile / win-naji claims ONLY tests/unit/deploy/test_brain_spawn_helper.py::_b6_start_worker on NEW isolated codex/p6-b6-pipe-mutant-01a20b61-never-merge from exacte191, delegated Root maina175cf06/postclaim sync19110 TERMINAL LOCK_HELD preserved. Claim docs commit/push+normal sync terminal BEFORE mutation. Adopt verified CACHEmanifest61613524/patcha8850a21 to restore original pre-fix body only; oracle entirefile/current22/default/Kernel/55/Gate/allothercode remain byte-held, native fixture pin stays a3e4 so mutant intentionally NOTnativeeligible. Explicit Root GO ONE original x86 DIAG selector test_partial_worker_pipe_acquisition_retires_the_first_owned_pair, label DIAG-P6-B6-PIPE-MUTANT-20261125, expected live-owned-FD identity assertion before fork. Existing fixed21/archivea5ae reused, no replay. NEVER MERGE, no independent source review/fullqual/native/SSH/Rootcase/provider/phase/deploy. Original receipt/archive/owned container cleanup must precede any attached-source cleanup; preserve shared caches and all failures.\n\n',
'docs/spec/mistakes-ledger.md': '## 2026-11-25 - Claim one never-merge B6 partial-pipe regression probe\n\nRoot claim a175cf06 delegates only the pre-fix _b6_start_worker body restoration from preserved CACHE, on an isolated exact-e191 never-merge branch. Fixed actual ordinary21 GREEN/archivea5ae and SAMEcbaa source review remain bounded evidence and are reused. The current real first-own-UID-pipe/second-EMFILE/no-fork/identity-finally oracle stays byte-held. Claim docs commit and normal sync terminal precede mutation; only one original x86 DIAG may then execute. Expected causal bite is the FD identity assertion, not collection/source-pin/Root/UID/capability/deadline refusal. Native fixture pin a3e4 remains unchanged and makes the mutant intentionally ineligible for native. This claim records no mutation result or acceptance.\n\n'
}
docs = {}
for name, text in entries.items():
    p = R / name
    before = p.read_bytes()
    if name.endswith('HANDOFF.md'):
        after = text.encode() + before
    else:
        at = before.index(b'\n\n') + 2
        after = before[:at] + text.encode() + before[at:]
    assert after.replace(text.encode(), b'', 1) == before
    p.write_bytes(after)
    docs[name] = {'before_sha256': sha(before), 'after_sha256': sha(after), 'old_history_byte_held': True}
assert set(g('diff', '--name-only', H).decode().splitlines()) == set(entries)
O.mkdir(parents=True)
(O / 'CLAIM.json').write_bytes((json.dumps({'source_base': H, 'root_claim': CLAIM, 'root_sync19110': 'TERMINAL LOCK_HELD exit1 preserved', 'worktree': str(R), 'branch': BR, 'documents': docs, 'code_changed': False, 'runtime': 'UNRUN'}, indent=2, sort_keys=True) + '\n').encode())
print(json.dumps({'worktree': str(R), 'branch': BR, 'docs_only_claim_ready': True}))
