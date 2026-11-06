from pathlib import Path
import hashlib
import json
import runpy
import subprocess

ROOT = Path("C:/Users/NSDAA/CRYPTO")
P = ROOT / ".cache/p6-full-closure/sbox-role-installed-cohort-20261106/official-arm-proposal-v1/source-v1"
I = ROOT / ".cache/p6-full-closure/p6-safebox-vault-production-binding-20261105/authenticated-init-producer-audit-20261106"
ready = P / "final-candidate-v2/SOURCE_READY.json"
assert hashlib.sha256(ready.read_bytes()).hexdigest() == "3be995cb90e9d1a946bafc60b3cb669c55836aaf385be47409f3892f739f677b"
review = {
    "status": "ONE_INTEGRATED_NONAUTHOR_SOURCE_REVIEW_CLAIMED_BEFORE_DISPATCH",
    "owner": "Root01a187fc / UID reviewer / win-naji",
    "source": "5754390af2b66fc4e0c6052db21356cbe0281332",
    "docs_head": "8efa7ce7863f3acce9999abe68cbdaecf2d7cca3",
    "source_ready_sha256": hashlib.sha256(ready.read_bytes()).hexdigest(),
    "scope": ["scripts/linux_gate.py", "scripts/linux_si9_root_control.py",
        "tests/unit/scaffold/test_linux_gate_router.py", "tests/unit/scaffold/test_linux_si9_root_control.py"],
    "dependency_scope": "Review five claimed current-main resolution dispositions and their actual grants/MF/Web/oracle union proof in the same batch; unchanged source evidence reusable.",
    "required": "Closed ARM maintenance purpose only. One original shared lock; protected native Root source/nonce before unpack; original180 and one shared2 physical retirement; separate2 metadata cleanup only after proven physical retirement, no signal/reap. Native birth/pidfd/namespace/SCM/FD3/kernel timer source; no generic Root command/path/PID/FD/pytest, process or foreign-state adoption. All uncertainty marker and orphan/escaped child cases must stay truthful/BUSY. Current fresh8-field packet schema must derive actual fullGit source and exact package+3 inputs/ARM4/lock/purewheel/census; old156 refusal preserved. Source/mount before-after and exact parser/judge/output/conditional cleanup are part of review.",
    "limits": "No tests/native/userdata/keys/GHposts/source edits by reviewer. Author may run first new/actually affected ordinary grammar/failure controls in parallel after proper frozen-source AST checks. NativeARM remains held until source review, producer and ordinary required checks close.",
}
(P / "ROOT_INTEGRATED_ROLE_SOURCE_REVIEW_CLAIM.json").write_text(json.dumps(review, indent=2) + "\n", encoding="utf-8")
proposal = I / "PRIVATE_CORE_SINGLELINK_TRANSITION_PROPOSAL_V2.json"
assert hashlib.sha256(proposal.read_bytes()).hexdigest() == "a9b223aed343974ed3b788ccd07f8b718a229dbe63843f00c97fa5b0e46bb5ed"
data = json.loads(proposal.read_text(encoding="utf-8"))
paths = data["minimum_cohesive_lease_proposal"]
exact = paths["core_existing5"] + paths["root_existing5"] + paths["new_kit_fragment2_Root_owned"]
assert len(exact) == len(set(exact)) == 12
claim = {
    "status": "COHESIVE_PRIVATE_SOURCE_AND_NATIVE_QUIESCENCE_PRODUCER_CLAIM_BEFORE_BRANCH_CODE",
    "owner": "Root01a187fc / E11 author / win-naji",
    "branch": "codex/p6-private-vault-migration-source",
    "worktree": "C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-private-vault-migration-source",
    "base": "2650c4837b646cf6c2272746574eea9891d9eebf",
    "proposal_sha256": hashlib.sha256(proposal.read_bytes()).hexdigest(),
    "exact_paths": exact,
    "effective_inputs": data["effective_plan_hashes"],
    "goal": "One usable pre-SI9 private Core source preparation, reached through actual Root lifecycle/FD3/uid1001 CLI. No extra vault or unused initializer.",
    "ingress": "V0 remains read-only. In V1: stop Brain, invoke fixed Root stop/prepare while VPS PID1/SSH/original custody lives, then stop VPS before V2. This interim L9 migration capability must ship/gate before SI9 invocation under QSI3A3. The new file is a bounded V1 fragment, not the whole missing SI9 RSC kit.",
    "kernel": "Use existing control.sock with three closed Root-only requests and native Root0+positive birth/same namespace checks independent of old status/restart. No callerPID/argv/path/FD/hash/ready, no key-bearing RPC. Register actual external key borrower before PID1 key read; block new registration after durable latch. Genuine registered Core/portal trees must retire; live/escaped/unowned/ambiguous Core UID work holds. Never UID-wide kill/adopt or treat leader exit as all workers reaped.",
    "custody": "Keep original native Root custody and SSH until actual fixed internal uid1001/FD3 prep completes. No env/key read by agent, new key transport, signer, arbitrary child command or program permission from metadata.",
    "storage": "Under original EX private vault.lock and five-second acquisition budget, authenticate every record, publish identical bounded ciphertext to a new private0600 inode, fsync and replace only primary, fsync parent/prove singlelink. No reseal/generation/schema/namespace change, plaintext stage, backup/prev unlink/prune or automatic uncertain retry. Already valid singlelink is a no-write result.",
    "durability": "Fixed private /data/root-control/si9-source-preparation needs native Root-owned nonwritable ancestors/nofollow/nlink/mode/identity. Refuse foreign paths without chmod/adoption. Persist latch before effects; actual startup/tick and wrapper paths must honor it. Failure/unknown remains held with SSH management. A future genuinely immutable keyless architecture policy may bypass only the legacy writer latch with correct inputs; not env/caller flag/missing record. Final SI9 keyless policy is explicitly separate, not already implemented.",
    "unchanged": "File format/KeyManager/Vault Protocol/Secret/Masker/process_guard/key intake, old seven CLI verbs/options, old status/restart auth, SOURCE SF1 guards and unrelated supervisor/lifecycle/clock oracles. Relay test edit only the conditional actual kernel hash literal after final source; no probe/rootpolicy lease takeover.",
    "workflow": "Inspect existing task PR first. Create only this claimed branch/worktree, own HANDOFF claim/commit/sync before code. Ordinary current-main dependency integration is required; preserve stages and stop before unclaimed conflict edits. One concrete draft PR, meaningful source/native checks, one integrated nonauthor review, no auto-merge/actual router or user data.",
    "not_closed": "Native positive Root/1010 import, complete SI9 kit, initializer/pins/state_id/approved slot/normal startup/current full gates/release/deployment/Phases5/6.",
}
(I / "ROOT_PRIVATE_SOURCE_TRANSITION_CLAIM.json").write_text(json.dumps(claim, indent=2) + "\n", encoding="utf-8")
helper = runpy.run_path(str(ROOT / ".cache/continuation-20261024/record_terminal_20261105.py"), run_name="helper")
arm = (
    "Author froze the closed installed-role ARM source5754390af/docs8efa7ce78. Four-file statics pass; all99 old test functions remain exact and42 new functions are unrun. "
    "UID now owns ONE integrated nonauthor source review, including five-path dependency resolution evidence. "
    "Author may run only new and genuinely affected ordinary grammar/failure controls on a frozen source; Root owns the fresh pure/census producer. "
    "Fresh packet format is strict trader.sbox-role-artifacts.v2 with eight fields and actual fullGit/source inventory; current161 package files plus builder/verifier/lock derive164 inputs. ARM4 are retained unchanged. "
    "The native pack excludes bootstrap.toml through the original filter; disclose fullGit versus pack counts. "
    "Original180 plus shared2 physical retirement stay fixed. Separate post-fetch2 is metadata-only after proven physical retirement; it cannot signal or erase uncertainty. "
    "Native ARM remains held until review, producer and ordinary checks close; fullIMAGE/init/slot/phase acceptance do not follow. "
    "Review claim: official-arm-proposal-v1/source-v1/ROOT_INTEGRATED_ROLE_SOURCE_REVIEW_CLAIM.json."
)
init = (
    "PR135 SF1 remedy and new4 controls are source-reviewed and frozen. Actual private single-link source preparation is still needed. "
    "Root now claims E11's cohesive12-path source/Root lifecycle/CLI producer on codex/p6-private-vault-migration-source, based on2650c4837. "
    "V0 stays read-only; V1 stops Brain, performs native Root quiescence/identical private preparation while VPS/SSH/custody lives, then stops VPS before V2. "
    "All key borrowers must be observed before key read; durable latch blocks restart/new borrowing, and unknown workers hold. No arbitrary PID/UID kill or caller proof. "
    "This is the L9 interim capability under A3 and must be genuinely shipped before SI9; the two-file kit fragment is not a complete RSC kit. "
    "Exact12 paths, native/crypto/crash rules and exclusions are in ROOT_PRIVATE_SOURCE_TRANSITION_CLAIM.json under authenticated-init-producer-audit-20261106. "
    "No new code/native result yet. Actual import/init/pins/state_id/slot/normal startup and full gates/deployment remain open."
)
head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, encoding="utf-8").strip()
main = helper["update"](
    ROOT, head, "docs: claim integrated ARM review and real private vault source transition",
    [
        ("- **P6 native ARM installed role control CURRENT", "- **P6 native ARM installed role control CURRENT (Root01a187fc / UID integrated reviewer / P6 author frozen / win-naji):** " + arm),
        ("| P6 native ARM installed role control |", "| P6 native ARM installed role control | Root01a187fc / UID integrated reviewer / P6 frozen author / win-naji | Candidate5754/docs8efa. Statics pass;99 old functions exact,42 new unrun. Integrated review claimed; fresh producer/ordinary checks/native ARM still pending. |"),
        ("- **P6 SI9 authenticated initialization and recovery CURRENT", "- **P6 SI9 authenticated initialization and recovery CURRENT (Root01a187fc / E11 private transition author / win-naji):** " + init),
        ("| P6 SI9 authenticated initialization and recovery |", "| P6 SI9 authenticated initialization and recovery | Root01a187fc / E11 private transition author / win-naji | Import SF1 fixed and reviewed. Cohesive12-path private source/quiescence producer now claimed before code. Actual import/init/pins/slot/whole acceptance open. |"),
    ],
    "- ROOT فحص تشغيل الخزنة على الراوتر دخل المراجعة المستقلة، وتجهيز مصدر الخزنة قبل النقل صار له نطاق تنفيذ محدد يحفظ التشفير والنسخ الاحتياطية. الفحوص الجزئية محفوظة؛ باقي التشغيل الفعلي والتهيئة والربط والنشر والقبول الكامل.",
    cleanup_root_summaries=True,
)
(I / "ROOT_PRIVATE_SOURCE_TRANSITION_CLAIM_RECORD.json").write_text(json.dumps({"main": main,
    "claim_sha256": hashlib.sha256((I / "ROOT_PRIVATE_SOURCE_TRANSITION_CLAIM.json").read_bytes()).hexdigest()}, indent=2) + "\n", encoding="utf-8")
