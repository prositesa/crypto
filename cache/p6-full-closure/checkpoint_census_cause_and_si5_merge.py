from pathlib import Path
import hashlib
import json
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8")
root = Path("C:/Users/NSDAA/CRYPTO")
repo = root / ".claude/worktrees/wf_9d669769-6a3-9"
base = root / ".cache/p6-full-closure/account-custody-v1/clock-probe-root-first/ephemeral-observer-production-preflight-v1/source5"
p = base / "native-census-diagnostic-source/native-arm1-dispatch2/result.json"
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(p) == "ece125a036a849f04fba886f9a049ccb63977c7bf58d1fd8165c177e1cd461b4"
d = json.loads(p.read_text(encoding="utf-8"))
assert d["source_after_held"] and d["summary"]["router"]["removed"] is True
assert d["observations"][-1]["stage"] == "self_children" and d["observations"][-1]["errno"] == 2
assert d["observations"][-1]["dumpable_GET"] == 1 and d["observations"][-1]["own_proc_owner_matches"] is True
evidence = base / "IR22-native-child-census-portability"
evidence.mkdir(exist_ok=False)
finding = {
    "format": "p6.IR22-native-child-census-source-finding.v1",
    "owner": "ROOT01a187fc/win-naji",
    "severity": "MAJOR",
    "actual": "Official ARM diagnostic1 on sourcee96f/2029/ZIP4cd7: self native PPID/PGID/SID view passed, UID/GID1000 allslots/dumpableGET1/ownprocowner matching. _native_children->_proc_group_read failed at fixed own task children leaf os.open with ENOENT2. No primitive fork occurred. Nativejob/venv/sourcebeforeafter/removal held. This confirms missing runtime interface, not a credential/permission failure, unsupported-kernel-config remains inference/not measured.",
    "result_sha256": sha(p), "raw_sha256": d["log_sha256"],
    "prior_ARM64": "21eb9872/rawb91b53callPASS7callFAIL38ERROR preserved; no accepted target component pass",
    "primary_sources": {
        "https://www.man7.org/linux/man-pages/man5/proc_tid_children.5.html": "The file is optional under CONFIG_PROC_CHILDREN in newer kernels; it can omit still-live children during exits unless tasks are frozen. Do not rely on it as complete census in this running supervisor.",
        "https://docs.kernel.org/filesystems/proc.html": "Native procfs metadata must stay tied to its mount and PID namespace. hidepid1/2/4 can conceal records; no complete-census conclusion on filtered views. An open dead-process FD cannot silently refer to a new reused PID.",
    },
    "repair_required": "Replace optional/racy children authority with a complete guarded native procfs own-child census; never return empty or clear debt because enumeration is unsupported/denied/unknown. Preserve held leader, pidfds, actual central reaper and all admission/UID/grant/cap/time limits.",
    "phase_or_merge_ready": False,
}
(evidence / "finding.json").write_text(json.dumps(finding, indent=2) + "\n", encoding="utf-8")
finding_sha = sha(evidence / "finding.json")
path = repo / "docs/HANDOFF.md"
before = path.read_bytes()
lines = before.decode("utf-8").splitlines()
at = next(i for i, line in enumerate(lines) if line.startswith("- **P6 integrated startup CURRENT CLAIM"))
value = lines[at]
value = value.replace("Cause UNKNOWN", "Native cause now confirmed below")
value += f" Actual diagnostic1 ece125a0/raw045bdfb5 on e96f/2029/ZIP4cd7 establishes fixedself/task/children missing ENOENT2 atreader830; own nativeview/uid1000/dumpable1/procowner pass, jobremoved/sourceheld. IR22 MAJOR finding{finding_sha[:8]} saved with primaryLinux refs; children also not reliable complete census during exits, so replacement must be guarded/fullnativeProc census with namespace/mount/hidepid completeness and exact child ownership, notempty-on-error/fakeflags/setters or timeout increase. OriginalARM64 and local-s dispatchrefusal kept. New sharedKimi17-20 doc87d6 changes noRoot6 scope. SI5 actualPR49 now VERIFIED MERGED58f5bcec0/head4ea23a2e at2026-10-31T04:46:46Z; canonicaloldhandover waiting49 is stale. It no longer waits for source merge; next integrate exactcurrentmain by ordinary merge with evidence/conflict preservation, then claim narrow IR22Kernel+newcensus tests/ROOTImagepin only. SI7approvedcharter and SI9confirmedexport/DBseq stillopen, RootownSTATUS/target/daemon/P0/gates/release work alsoopen."
lines[at] = value
at = next(i for i, line in enumerate(lines) if line.startswith("| P6 CLOCK ephemeral observer lifetime |"))
lines[at] = f"| P6 CLOCK ephemeral observer lifetime | ROOT01a187fc / win-naji; PR48 DRAFT | X86 scoped unit/Root30f/40e86/cc4f retained. ActualARM64 RED21eb/rawb91b kept. Diagnostic1 ece125a0/raw045b e96f2029ZIP4cd7 confirms missing fixed task children ENOENT2, ownuid1000/dumpable1/view good; IR22 MAJOR finding{finding_sha[:8]}. Nativejob/source/removal held, no targetPASS. NEXT integrate mergedSI5/main then guardedcomplete nativecensus replacement; no empty/flag/timer/UID/grant relaxation. Group/daemon/targetRoot/P0/SIZE/gates/release/whole6 OPEN. |"
at = next(i for i, line in enumerate(lines) if line.startswith("| P6 Phase5 authority producer dependencies |"))
lines[at] = "| P6 Phase5 authority producer dependencies | Claude85437152 sourceowner5 / ROOT01a187fc integration6 | SI5 PR49 VERIFIED MERGED58f5bcec0/head4ea23a2e (04:46:46Z); no longer pending source merge. ROOT imports current main through ordinary merge and qualifies changed inputs. ActualPR66 OPEN/DRAFT0b78 still leaves charter.py and latestClaudehandover SI9 notbuilt: approvedcharterbaseline+confirmed export/DBsequence producers open. Existingceilings/consent/permissions/keycustody credited. No Phase5 takeover or handRouterOS/production.2 tests. |"
at = next(i for i, line in enumerate(lines) if line.startswith("- 2026-10-30 (ROOT الحالي"))
lines[at] = "- 2026-10-30 (ROOT الحالي؛ تحديث2026-10-31): SI5 اندمج فعليًا في #49 ولم يعد بانتظار الدمج؛ أدمج تبعيته في فرع السادسة وأتحقق من الربط. بقي من الخامسة الميثاق المعتمد SI7 والتصدير المؤكد وتسلسله SI9. السادسة نفسها مفتوحة: تشخيص الراوتر أكد أن ملف حصر الأبناء غير موجود، مع سلامة الصلاحيات؛ إصلاح موثوق للحصر مطلوب قبل القبول، دون تحويل الفشل لنجاح أو رفع المهلة. نجاحات x86 وشاهد Root المحدد محفوظة، والربط التشغيلي والبوابات والإصدار والنشر باقية."
assert path.read_bytes() == before
path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
for command in (
    ["git", "add", "docs/HANDOFF.md"],
    ["git", "commit", "-m", "docs(p6): confirm native census cause and verified SI5 prerequisite merge"],
    ["git", "push", "origin", "claude/p6-attestd-runkinds"],
):
    subprocess.run(command, cwd=repo, check=True)
print(json.dumps({"finding_sha256": finding_sha, "head": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repo, text=True).strip()}))
