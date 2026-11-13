from pathlib import Path
import difflib
import hashlib
import json
import subprocess

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/p6-current-status-startup"
B = R / ".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1"
sha = lambda raw: hashlib.sha256(raw).hexdigest()
cp_path = B / "safebox-author-v1/rpc2-denied-implementation-v1/checkpoint-001-source-wip/CHECKPOINT.json"
assert sha(cp_path.read_bytes()) == "7932dd556a333834084357b8787f2c3b9c5239c88da7c499634b47ecd40c14a6"
cp = json.loads(cp_path.read_bytes())
selected = [
    "src/trader_safebox/attestd/status_core_rpc.py",
    "src/trader_safebox/attestd/status_current_wire.py",
    "src/trader_safebox/attestd/status_execution.py",
]
source = {n: cp["sources"][n]["sha256"] for n in selected}
assert all(sha((W / n).read_bytes()) == digest for n, digest in source.items())
packet = B / "root-denial-source3-wip-v1"
assert not packet.exists()
packet.mkdir()
packet_cp = packet / "CHECKPOINT.json"
packet_cp.write_text(json.dumps({
    "sources": source, "parent_checkpoint": sha(cp_path.read_bytes()),
    "scope": "SOURCE_WIP_NOT_STATIC_OR_RUNTIME_QUALIFIED",
    "known_source_finding": "Dedicated denial raised inside core_custody skips generator's normal-exit result.check; move raise outside after preservation",
}, indent=2) + "\n", encoding="utf-8", newline="\n")
answers = "docs/spec/readme-answers.md"
old = (W / answers).read_bytes()
latest = (R / answers).read_bytes()
assert sha(old) == "21c695268a06e200420ba9426f770908cb86cded12bfb00a92145daa5658cd5c"
assert sha(latest) == "3a4328dfd8e6f21398abd31b7feab3b4fcef4f33a93082c020573ee95d899b7a"
assert subprocess.check_output(["git", "show", "4a85291eb528a9ac8c8a77edcf2fe644fa5b62f7:" + answers], cwd=R) == old
assert subprocess.check_output(["git", "show", "HEAD:" + answers], cwd=W) == old
diff = "".join(difflib.unified_diff(old.decode("utf-8").splitlines(keepends=True),
    latest.decode("utf-8").splitlines(keepends=True), fromfile="branch-inherited21c", tofile="canonical3a"))
added = [line[1:] for line in diff.splitlines() if line.startswith("+") and not line.startswith("+++")]
removed = [line[1:] for line in diff.splitlines() if line.startswith("-") and not line.startswith("---")]
assert not any(line.strip() for line in removed)
assert all(any(tag in "\n".join(added) for tag in ("DOCUMENT-EVERY-ACTION-20261113", "Execution feedback and clock clarification", "P6-QUALITY-WITHOUT-FREEZE-20261113")) for _ in [0])
recon = B / "answers-reconciliation-v1"
assert not recon.exists()
recon.mkdir()
(recon / "BASE_BRANCH21c.md").write_bytes(old)
(recon / "CANONICAL3a.md").write_bytes(latest)
(recon / "EXACT.diff").write_text(diff, encoding="utf-8", newline="\n")
qualification = {
    "branch_old_sha256": sha(old), "canonical_effective_sha256": sha(latest),
    "branch_base4a_exact21c": True, "current_branch_HEAD_exact21c": True,
    "decision_delta": [
        "Document every action in Phase5 repeats existing per-step documentation",
        "Clock publication clarification grants no Clock/risk/timeout/gate/acceptance waiver",
        "Phase6 quality-without-freeze continues the same complete scope, already binding this session",
    ],
    "no_nonblank_removed": True, "product_STATUS_schema_or_scope_expansion": False,
    "effective_inputs": "Original c70 selected canonical3a correctly; branch inheritedolder21c. Reconcile SAME path to actual canonical bytes before seal.",
    "reuse": "Source-only Ruff/format/Mypy016 code unchanged; document effective preflight/final architecture checks, no false new runtime pass",
    "failure_retained": "Author scope seal refused before final CHECKPOINT/readiness artifact; no hash stripping/guessing used",
}
(recon / "QUALIFICATION.json").write_text(json.dumps(qualification, indent=2) + "\n", encoding="utf-8", newline="\n")
assert (R / answers).read_bytes() == latest and (W / answers).read_bytes() == old
(W / answers).write_bytes(latest)
agents = W / "AGENTS.md"
t = agents.read_text(encoding="utf-8")
rule = "- Effective-scope pins must name the authoritative current amendment bytes and the task checkout's actual inherited bytes separately. On mismatch, preserve both and qualify the exact Git/source delta before reconciling the same path; never strip text or repin a hash merely to satisfy a preflight.\n"
assert rule.strip() not in t
agents.write_text(t.rstrip() + "\n\n" + rule, encoding="utf-8", newline="\n")
ledger = W / "docs/spec/mistakes-ledger.md"
t = ledger.read_text(encoding="utf-8")
title = "### 2026-11-13 Codex / Phase6: inherited amendment bytes and denial post-custody exit"
assert title not in t
ledger.write_text(t.rstrip() + "\n\n" + title + "\n\n"
    "Current9 scope seal refused because its source checkout inherited readme-answers21c from base4a while "
    "the existing c70 effective contract selected current canonical3a. Exact Git and preserved bytes show "
    "21c is older, not an unexplained new amendment. The 21c→3a additions are existing documentation, "
    "clock/no-waiver clarification and Phase6 no-freeze instructions already applied here. No nonblank "
    "answer is removed and no STATUS product scope/schema changes. Root reconciles the same file to "
    "exact canonical3a with both originals/diff/qualification retained; no hash stripping or green replay.\n\n"
    "SafeBox denied source3 WIP7932 is preserved separately before its next correction: raising the new "
    "dedicated denial inside a generator context would skip its normal-exit custody result.check. It must "
    "leave the actual core_custody context normally, then raise only after final native checks. This is "
    "SOURCE_ONLY; original positive and generic unknown failures remain unchanged; no executed failure "
    "or actual cleanup/authorization claim. Evidence answers-reconciliation-v1 and root-denial-source3-wip-v1.\n", encoding="utf-8", newline="\n")
event = {
    "checkpoint": str(packet_cp.relative_to(B)).replace("\\", "/"),
    "checkpoint_sha256": sha(packet_cp.read_bytes()), "source_key": "sources", "sha_format": "string",
    "evidence": "root-denial-answers-preservation-v1",
    "extra_stage_files": ["AGENTS.md", "docs/spec/mistakes-ledger.md", answers],
    "commit_message": "WIP: preserve typed denial and reconcile authoritative amendments",
    "summary_prefix": "- حُفظ تنفيذSTATUS عند الإقلاع",
    "now": (
        "ANSWER 2026-11-13 TO ROOT / CODEX-P5 / STARTUP AUTHORS: CURRENTSTARTUP THISCOMMIT preserves SafeBoxdeniedsource3 "
        "WIP7932 (ASTcompileONLY/staticruntimeUNRUN) beforeknownpost-custodyraise correction; originalf0da/9ebe preserved. "
        "Rootreconciles SAMEreadme-answers path inherited21c (exactbase4a/currentHEAD) toauthoritativecanonical3a alreadyselectedbyc70. "
        "Bothraws/exactdiff/qualification answers-reconciliation-v1: onlyexistingDOCUMENT-EVERY-ACTION, clock-no-waiver andP6QUALITY-NO-FREEZE "
        "additions, no nonblank removal/STATUS productscopechange. Author9seal preflightrefusal preserved, no strip/repinhack; "
        "code static016 sourceunchanged mayreuse, exacteffectivepin now3a beforeseal/denialcoding. "
        "KnownSOURCE denied error mustraise AFTER normal core_custody exit/finalnativecheck, notinsideyield; SBoxsource3releasedafterpreservation "
        "tofix/addtypeddenialcausalcontrols withinCLAIMdb4a, genericunknownHOLDcontrolunchanged. Core3 denialclassifier/query+Core2 "
        "controlsACTIVE aftereffectivepreflightseal; ALLruntimeUNRUN. "
        "Coreclock-map/notification/send/clientprimary sourcefixes static016 priorsealedsourcepacketpending/reviewACTIVE. "
        "Rootfactoryrecover_statuses source80d1/7b8c/inverse58c1, realfactoryrestartcontrolUNRUN. "
        "MF32162f nowSTALEunderdenialdelta, RootmustrepinFILEhashesafterfinalsource/tests; no tests/gates beforecoherentfreeze. "
        "OldTimer7755 sourcec990 boundedGreen, notnewunionacceptance; STARTUPUNHOOKED/VERSIONHELD/default/native/Homes/cohort/"
        "portal/release/full6OPEN. Latest54326syncLOCK_HELD/mirrorUNCONFIRMED/no break. "
        "NEXT releaseSBox3 finalcustody/cases/static, Corecurrent9seal thenpaireddenialimplementation, finalMF/batchreview/pre-gate/healthy."
    ),
    "row": (
        "| P6 genuine current-account STARTUP STATUS vertical | RootCodex01a1d35d-6f16 / CoreRunnertransport7 +SafeBoxcanary10 +Rootfinal3 / win-naji; "
        "codex/p6-current-status-startup | THISCOMMIT SafeBoxdenied3WIP7932 ASTonly preserved/post-custodyraise correctionpending. "
        "Inheritedanswers21c/base4a reconciled SAMEpath exactcanonical3a withrawdiff/qualifiedexistinginstructions/no newSTATUSscope; "
        "9sealpreflightrefusalretained/code016staticreusevalid/effective3aactual. Coretypeddeny+new2active/SBox3+new2released/"
        "ALLruntimeUNRUN/batchreviewACTIVE. MF32162fSTALEafterdelta/Rootrepinbeforegates; positive20/request/RootABI/codecs/limitsheld. "
        "Recovery80d1sourcewired/testUNRUN/a6econsumer/oldoracle1d29 retained. c9907755oldscopeGreen only; "
        "STARTUPUNHOOKED/VERSION/default/native/cohort/portal/release/full6OPEN. NEXT finalsource/cases/MF/review/pre-gate/healthy. |"
    ),
    "summary": (
        "- حُفظ تنفيذSTATUS عند الإقلاع وإصلاحاته، وطُوبقت تعليمات المستخدم الحالية مع نسخة العمل مع حفظ الفرق كاملًا. "
        "إشارة الرفض الموثقة واختباراتها قيد الإكمال، ولا يُقبل إنهاء دين قبل التنظيف الحقيقي. "
        "التشغيل الفعلي والبوابة والراوتر والقبول الكامل للمرحلة٦ باقية."
    ),
}
out = R / "_wf/codex-01a187fc/startup_denial_answers_event_20261113.json"
assert not out.exists()
out.write_text(json.dumps(event, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
print(str(out))
