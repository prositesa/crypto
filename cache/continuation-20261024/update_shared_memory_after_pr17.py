from pathlib import Path
import hashlib
import json

root = Path('C:/Users/NSDAA/CRYPTO')
p = Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_pr-workflow.md')
out = root/'.cache/continuation-20261024/linux-runtime-reconciliation/shared-memory-after-pr17'
assert not out.exists()
out.mkdir()
raw = p.read_bytes()
(out/'project_pr-workflow.before.md').write_bytes(raw)
old = raw.decode('utf-8')
a = old.index('## 2026-10-25 current handoff policy, Linux-only runtime defect and frozen continuation')
b = old.index('name: pr-workflow', a)
new = '''## 2026-10-25 current handoff, merged Linux documentation and real runtime continuation

Read sync + the single current HANDOFF summary/Now/board before coding. PR16 is merged:
every meaningful repair, result, review or merge updates those three current sections in
the same commit, with source/evidence/owner/blocker/NEXT. Old claims belong in history.
All three agents received this rule; do not invent a live Claude/Kimi messaging channel.

USER PRIORITY: the complete product belongs on Linux in the CCR2116 containers, preserving
the separate vps/brain/sbox/workshop boundaries. The laptop is development/build/Linux-test/
sync/browser only. Laptop shutdown must not stop the finished deployment. Deployment remains
incomplete; that does not authorize Windows runtime. No real credential access or migration.

PR17 ACTUALLY MERGED (GitHub readback merged=true, 2026-10-24T22:18:41Z), reviewed head
fad0dfb63729d79c1c9c3d6b185d23b10506ffbe, main1fecfae8456a7123c86d128d89fa5a6baee958fd.
It corrects master/ARCH plus16 platform references and contract display guidance; original
Windows research/answers are locally historical, not current instructions or Linux evidence.
ROOT/MV independent review971fd1c9; reference05018c31, secondaryv3faad866a. One final trailing
space only removed by ROOT. All runtime source is unchanged; TOML differs only by one name
and three guidance strings, matching fixture AST by one literal. No functional test replay.
docs/README.md DOES exist in main/canonical; older absence conclusions are superseded.

PR17 was ordinarily received on all six active branches, runtime Git entries unchanged and
the two uncommitted UserEvent files byte exact. Propagation receipt is in the shared cache:
linux-runtime-reconciliation/main-docs-propagation/receipt.json. Canonical current branch is
claude/project-status-remaining-dd262f at a736f7f0c; Linux task branch at2e6297dcf;
PR10 at3ee5ad49d, PR14 atcf1f39d4e, PR13 at71b71fdf2, PR15 at84e83e6a7.

Actual WindowsVault dependency remains OPEN in ctl/entry.py and vault/__main__.py; audit
a4761f4a found real Win32 imports, not just prose. Continue in the existing managed review
worktree C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO; canonical CRYPTO
owns coordination/cache/this SAME memory. No provider-specific memory or second active project.
Q-SI3-1/A3 (readme800-808, decisions179-199) explicitly permits CORE Linux vault/KeyManager
untilSI9 plus a separately implemented SI3 vault, shared format/KAT DATA only, no cross-import,
shim/TMP-SB-L6 or locked invariant exception. SI9 migrates data and removes the CORE copy.
KR4 exact12 format/key candidate35623568 is frozen,94mapped source nodes/399assertions retained,
Ruff/format GREEN; actual-worktree mypy/native still pending. Handoff_audit owns exact4 public
FileVault/errors/IO/state candidates, reusing authenticated reader/private atomic kernels;
public CRUD/init/rotation/prev+10backups/restore and real5s flock evidence still need review
and native acceptance. The old SI3 candidate1429 is not CORE acceptance. Manual claim sync
88210 EXIT0 atb4e88a1a covers released claims. MV prepares a cache-only exact CLI seam proposal;
ROOT must claim/sync actual CLI/process_guard/integration/functional metadata before source.

Phase4 stays CLOSED/PUBLISHED/MERGED PR9 bcdf167c2; retain97e nativepair/40x10k/H4/ARMqualified/
literal exit API. PublicCHECK REJECTED is honest; no LIVE. PR10 original gate is RED6StageA;
selected6 diagnosticPASS is nonreproduction, not repair. PR14 is RED2uniqueR12; E0 one-file
observereb93 remains cache-only/unclaimed/native0. No old whole-gate restart or passed replay.
PR13 bounded server65PASS (53new12affected)/1360pins and prior149/8/70/145/97/2327 retained;
full IMAGE/SF1/charter/attestation/authority ledger/tool observer/context/Phase6 OPEN.
PR15 qualified models148union (143retained+5fixed),IDs94,write426+2OP4x10k retained. Frozen
UserEvent2 c46eb815/a574dfb6, source-ready9c0276d9/peer58054ea2/staticGREEN,133expected/native0;
STREAM78c4b21f and VenueEvents97534bb0 proposals unapplied. Full Phase5 remains OPEN.

Accounts/subscriptions are deferred until the end; no login/switch/paid calls/fake captures,
release pin/attestation/LOCKDOWN/LIVE. Router changes ONLY sync_state.py deploy. Preserve
refused7697 cache deletions/1338 recovery blobs; no lock breaking or bulk cache restore.
NEXT: review/apply sealed Linux vault components and exact CLI integration, meaningful changed
code Linux/ARM checks, update current HANDOFF/memory and sync; never claim full migration early.

'''
text = old[:a]+new+old[b:]
assert p.read_bytes() == raw
p.write_text(text, encoding='utf-8', newline='\n')
result = {'existing_memory': str(p), 'before_sha256': hashlib.sha256(raw).hexdigest(), 'after_sha256': hashlib.sha256(p.read_bytes()).hexdigest(), 'same_file_updated_in_place': True, 'canonical_cache_owner': str(root), 'sync': 'PENDING'}
(out/'receipt.json').write_text(json.dumps(result, indent=2), encoding='utf-8', newline='\n')
print(json.dumps(result), flush=True)
