from pathlib import Path
import hashlib
import json
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8")
root = Path("C:/Users/NSDAA/CRYPTO")
repo = root / ".claude/worktrees/wf_9d669769-6a3-9"
base = root / ".cache/p6-full-closure/account-custody-v1/clock-probe-root-first/ephemeral-observer-production-preflight-v1/source5"
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
assert not subprocess.check_output(["git", "status", "--porcelain"], cwd=repo, text=True).strip()
assert sha(repo / "deploy/router/supervisor.py") == "ed092982bec018a29bde526e90c1447018a54c1fdc6293b54466951ed648c74d"
new_test = "tests/unit/deploy/test_brain_child_census.py"
assert not (repo / new_test).exists()
claim = base / "CLAIM-IR22-guarded-native-proc-census-production.json"
assert not claim.exists()
data = {
    "format": "p6.IR22-guarded-native-proc-census-production-claim.v1",
    "owner": "ROOT01a187fc / p6_core_invocation / win-naji",
    "base": "5ebde5478c0b928faa5f79e97a1284ae170f053c",
    "effective_inputs": {
        "Brain_PLAN": sha(root / ".cache/brain-design/PLAN.md"),
        "SI_PLAN": sha(root / ".cache/si-design/PLAN.md"),
        "answers": sha(repo / "docs/spec/readme-answers.md"),
        "precedence": sha(repo / "docs/spec/RULES-PRECEDENCE.md"),
        "amendments": "Current6 takeover/priority, actualrouter tests only, SI3 A3 interimCorevault preserved; newer Kimi17-20 scope has no Root6 effect. No new capabilities, no sourceRootMATRIX/grant/UID/cap/ceiling or publicprotocol expansion.",
    },
    "actual_failure": {"ARM64": "21eb9872/rawb91b", "diagnostic1": "ece125a0/raw045b", "cause": "fixed children leaf ENOENT2 onactualaarch64, selfnativeview/uid1000/dumpable1/procowner good, source/job/removal held"},
    "write_preimage": {"deploy/router/supervisor.py": sha(repo / "deploy/router/supervisor.py")},
    "new_test": new_test,
    "agent_scope": "Only native child-census layer: replace _native_children authority; narrow _proc_group_read enhancement and new fixed native/pure helpers as required to attest proc view/mount/records. Do not change _HelperGroup/Supervisor admission/reap/kill/birth semantics, timers or other production. All existing tests incldiagnosticab493 frozen; newtestmodule only. ROOT alone updates supervisor_image.KERNEL_SHA exact newkernel after READY.",
    "design": [
        "Use guarded complete native procfs enumeration as authoritative own-child census, not optional/racy children file. Kernel docs say it can omit living children during exits; no Linux-only fastpath relying on it. No UID-wide sweeps or candidate-supplied PID authority.",
        "Hold /proc native nofollow dirFD, fstatfs PROC_MAGIC and 64bitABI, stable FD/path structural dev/ino/mode/uid/gid before-after (not mutable root nlink). Verify this proc view is the actual PID namespace: fixed proc self link/native own stat PPID/PGRP/SID must agree with OS getters. Do not follow arbitrary user links or paths.",
        "Require a demonstrably complete/unfiltered proc mount: correlate held FD mnt_id and current matching mountinfo with root=/, mountpoint=/proc, proc type/device; reject missing/ambiguous/changed/hidden/masked/hidepid1/2/4/unknown filtered views. hidepid absent or0/off only, with exact stable native mount/source fences; unknown never means empty. Fixed self mountinfo/fdinfo reads need the same nofollow/procfs/FD-path protections, no broad reader API.",
        "Enumerate canonical numeric PID entries from held native rootFD. Parse raw stat with opaque comm, numeric PPID first so unrelated kernel threads with PGID/SID0 do not poison census. Fully validate selected own child tuple with existing strict record decoder, PPID=current native owner, stable identity/start and nonconsuming wait ownership. No live PID/start/UID/FD/stat facts mocked in a positive native witness.",
        "A candidate that vanishes may be skipped only with native P_PID WNOWAIT observation proving ECHILD/not this owner's unreaped child. If an owned live/zombie child has unavailable/changed/denied metadata, or any completeness/namespace/mount fact is unknown, raise and retain debt. Never consume waits here; actual Supervisor remains sole consumer, PIDfd/held leader and group authority stay intact. Do not merely ignore ENOENT/EACCES or return empty.",
        "Keep PID/group/session authority bounded to the existing exact birth and current native own children. No new signal by scanned numeric PID; _HelperGroup's existing verified pidfd path stays sole owner. Existing static pre-PDEATHSIG worker gap is separate, not scope expansion here.",
    ],
    "primary_sources": ["https://www.man7.org/linux/man-pages/man5/proc_tid_children.5.html", "https://docs.kernel.org/filesystems/proc.html"],
    "tests": "New meaningful native unprivileged own-child/zombie/group regression and negative completeness/namespace/mount/ownership/denied/vanished/unknown tests. DATA seams may model unavailable interfaces or malformed mount records only, never fake native PID/stat/UID/pidfd/ready/emptiness authority. Literal AST/reservedrequest preflight, scopedRuff/format/strictmypy, full oldAST held outside this layer. No production fakes/config/mutation waiver.",
    "native_by": "ROOT only after static review/pins/coherent freeze. First actualrouter diagnostic1 and impactednativegroup scope on newsource; affectedARM64 after primary fix and correct jointinputs. X86/newnegative controls +affectedhelpers as changedinput. Preserve allredoriginals; oldx86IR20/21 remainbounded. SI5/main merge5eb changedGate/manifest/etc requires separate architecture/composition qualification before expensivegates.",
    "classification": "Existing IMAGE lifecycle correctness/native platform producer. Private semantic refinement/manualclassifier and existing SIZE/SI925/fullgates/batchreview debt remainopen; not a new public API/privileged permission. No dumpable/fsuid/credential setters or extra caps to make proofs pass.",
    "native_or_phase_ready": False,
}
claim.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8", newline="\n")
claim_sha = sha(claim)
path = repo / "docs/HANDOFF.md"
before = path.read_bytes()
lines = before.decode("utf-8").splitlines()
at = next(i for i, line in enumerate(lines) if line.startswith("- **P6 integrated startup CURRENT CLAIM"))
lines[at] += f" IR22 production2 claim{claim_sha[:8]} NOW published BEFORE code: Kernelnativecensus/readlayer only+newchild_census test; ROOTImageKERNEL_SHA companion reserved, diagnosticab493/alloldtests/otherprod frozen. Replace unavailable/racychildren authority with guardedcomplete native procfs PPID census, actualPIDnamespace/unfilteredstablemount+fdpath/nativeownership/WNOWAIT proof; unavailable owned child or unknown visibility retainsHELD, neverempty. Peer/sourcefulldiff/statics then ROOTactualNative only. VerifiedSI5/main imported5eb, no source/gate PASS inferred; newGatefc59/manifest/journal inputs requirequalify before expensivegate."
at = next(i for i, line in enumerate(lines) if line.startswith("| P6 CLOCK ephemeral observer lifetime |"))
lines[at] = f"| P6 CLOCK ephemeral observer lifetime | ROOT01a187fc / Coreauthor / win-naji; PR48 DRAFT | IR22 nativeactualchildrenENOENT ece125a0/raw045b confirms missing interface, ARM64RED21eb preserved. Source5eb importsverifiedSI5/main. Production2 claim{claim_sha[:8]} BEFORE Kernelcensuslayer+newtests only, ROOTImagepin reserved; no otherprod/oldtest/diagnostic edits, no setters/falseempty/guard/timer/UID waiver. NEXT guardedcompleteProc census static review then exactnative1/affectedscope; SI5changedinputs separatequalify. Priorx86IR20/21 boundedpasses retained; target/group/daemon/P0/SIZE/fullgates/whole6 OPEN. |"
at = next(i for i, line in enumerate(lines) if line.startswith("- 2026-10-30 (ROOT الحالي"))
lines[at] = "- 2026-10-30 (ROOT الحالي؛ تحديث2026-10-31): دُمج SI5 في فرع السادسة من main مع حفظ شروط الاختبارات، والتحقق من مدخلات الربط باقٍ. اعتمادات الخامسة المتبقية تخص الميثاق المعتمد SI7 والتصدير وتسلسله SI9. خطأ الراوتر عندي مؤكد: واجهة حصر الأبناء غير موجودة؛ إصلاح محدد بدأ للحصر عبر procfs موثوق مع إبقاء الحالة مجهولة عند نقص الإثبات. لا قبول أو نشر كامل بعد؛ الربط التشغيلي وباقي البوابات متبقية."
assert path.read_bytes() == before
path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
for command in (
    ["git", "add", "docs/HANDOFF.md"],
    ["git", "commit", "-m", "docs(p6): claim guarded native process census after verified SI5 integration"],
    ["git", "push", "origin", "claude/p6-attestd-runkinds"],
):
    subprocess.run(command, cwd=repo, check=True)
print(json.dumps({"claim_sha256": claim_sha, "head": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repo, text=True).strip()}))
