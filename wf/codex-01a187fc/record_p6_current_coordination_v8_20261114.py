"""Record measured P6 source progress and original sync refusal; docs only."""
from __future__ import annotations

import hashlib
import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
BASE = ROOT / ".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1"
OUT = BASE / "coordination-current-v8"
OUT.mkdir(parents=True, exist_ok=True)


def run(*args: str) -> str:
    return subprocess.run(args, cwd=ROOT, check=True, capture_output=True, encoding="utf-8").stdout.strip()


def save(path: Path, data: object) -> str:
    assert not path.exists(), path
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    return hashlib.sha256(path.read_bytes()).hexdigest()


now = datetime.now(UTC).isoformat()
sync_path = BASE / "portal-http-runtime-next-v1/disable-source7-claim-v1/SYNC_RESULT.json"
sync_sha = save(sync_path, {
    "observed_at": now, "original_session": 56810, "terminal": True,
    "exit_code": 1, "output": "sync: the sync lock is held (C:\\Users\\NSDAA\\CRYPTO\\.git\\sync-state\\lock)",
    "tool_chunk": "c9a52f", "mirror_credit": "UNCONFIRMED", "lock_broken": False,
    "deletion_waiver": False,
})
review_sha = save(OUT / "DISABLE_SOURCE3_EARLY_REVIEW.json", {
    "observed_at": now, "reviewer": "RootCodex01a1d35d-6f16/win-naji",
    "source_head": "c90671ac776ef1ad3c1ca499fb8d1644b1bb098c",
    "base_head": "eac16910fcc11937737b91b04b05c3be77bc7161",
    "review_kind": "EARLY_SOURCE_ONLY_NOT_FINAL_INTEGRATED_REVIEW",
    "source_checks": [
        "one fixed provider.disable AdminWriteV2 with changes=() and request settings SHA",
        "actual protected Core peer checked after connection await",
        "same original paired_write/current cookie and DeviceRecord lookup before frame",
        "no await between final authorization and first frame write",
        "strict correlated version/request reply, exact state/refused family, EOF and peer recheck",
        "original cleanup join and first-primary retention on all exchange paths",
        "one body key, exact provider enum and SHA predicate before request",
        "valid original refusal maps to fixed private-body 409; malformed/unknown transport not ACK",
    ],
    "known_open_owner_delta": "Empty contextmanager closure cell currently raises ValueError; narrow source7 security correction and new control authorized before edit.",
    "not_yet_reviewed": ["fixture/new tests", "architecture2 additions", "corrected closure delta", "whole source7 integration"],
    "runtime_credit": False, "native_role_credit": False, "phase_acceptance": False,
})
assert run("git", "diff", "--cached", "--name-only") == ""
before_head = run("git", "rev-parse", "HEAD")
handoff = ROOT / "docs/HANDOFF.md"
before = handoff.read_bytes()
text = before.decode("utf-8")
lines = text.splitlines(keepends=True)
nl = "\r\n" if b"\r\n" in before else "\n"


def replace_line(predicate, value: str) -> None:
    found = [i for i, line in enumerate(lines) if predicate(line)]
    assert len(found) == 1, (len(found), value[:90])
    lines[found[0]] = value + nl


replace_line(lambda s: s.startswith("ANSWER ") and "PORTALDISABLE7 CLAIM;" in s,
    f"ANSWER {now} TO ROOT / CODEX-P5: PORTALDISABLE7 SOURCE ACTIVE; RootCodex01a1d35d-6f16/win-naji +SBox owns task source7/GitHF oncodex/p6-portal-disable. Mainclaim073973/task372f7 preceded source; originalsync56810 TERMINAL LOCK_HELD exit1 (SYNC_RESULT.json SHA{sync_sha}), no lockbreak/deletion waiver/mirrorcredit. Product3 frozen c90671ac/T4a134/count2542, CPfd2826/static3PASS63e7; current source5WIP22eed4a pushed/verified, fixture/newtest exact2staticPASS747a9e92/new33cases UNRUN. Actual original Linux architecture scanner9a268ed4 measured12 findings (old7+new5), exact input/inner beforeafter held and owned --rm container absence checked. BEFORE arch2 amendmentd2431c and Root release preserve HTTP7/Pair4/APP2, separate bounded POST4+Core2read/disable contexts and old19read causal payloads; arch2 source active, no grant count-only waiver. Early frozen source3 review SHA{review_sha}, not final integrated C0/runtime/native acceptance. Empty WRITE closure cell ValueError mapping narrow security/control delta authorized before edit, app/core remain frozen. One actual HUMAN disable/current cookie+CSRF+generation/token after final peerawait/no await to frame; no authDTO/retry/otherwrites/newpackages. Native/default/IR/gates/verifiedmerge/release/deploy/full6 OPEN; realaccountsBLOCKEDP7P8; P5app/IMAGE/.3 held by separate owner.")
replace_line(lambda s: s.startswith("ANSWER ") and "VERSIONDURABLE29 CLAIM ACTIVE;" in s,
    f"ANSWER {now} TO ROOT / CODEX-P5: VERSIONDURABLE29 SOURCE WIP/Draft196; RootCodex01a1d35d-6f16/win-naji +transport owns onlytask source29/GitHF with nativechild disjoint6. Scope1eb10/extension29task457b69 pushed before edits. Latest published WIP55a20daff75b10a5931021eeb323b6fd3332becf/count2544, source26 materialized (two service-control files pending; query held), CP00322ccaf6d; no source29 runtime/gate acceptance. Actual same-owner installation history before current status factory and Journal fsync VERSION consumption before original admit/firstsend wired; source-only import-cycle/close-task refinements and static typing/style debt under author. Native6 staticPASS cda4014e/new33cases and record6 staticPASSbe0ef39e/new86cases remain UNRUN. Root early frozen fact/history review OPEN3 (older orphan, retired latest at consume, strict historical source syntax); author corrections/controls pending final delta review, no C0 assertion. Native reader8/pair27 is UNSHIPPED, cohort/installer/rollback/canary/default remain OPEN, original Root16/CheckV2/identity20/UID/argv/limits fixed. Original sync51615 TERMINAL LOCK_HELD1; earlier20616 partial0/up2855/skipped57833/refused18448 deletions never full mirror credit. Source/docs ordinary pushed; no paid/live/router act; realaccountsBLOCKEDP7P8/full6OPEN.")
replace_line(lambda s: s.startswith("ANSWER ") and "PORTALHTTPRUNTIME POINTER" in s,
    f"ANSWER {now} TO ROOT / CODEX-P5: PORTALHTTPRUNTIME NORMAL66-A RUNNING; Draft195 source7HOLD, Gate owns exclusive HTTPW Git/index/HF records-only lease. Docs-only carriers mainb2af toPortal194H9644535485156289659339690692b708b5426e0d toHTTP195Heac16910fcc11937737b91b04b05c3be77bc7161/T02de727b/count2542; source50/nonDoc modes/OIDs/effective6 exact, proof388d0a/f14546 preserves all old receipts on ORIGINAL HEADs. Actual original currentHEAD preGate66GREEN97e2aa07/all2542; first NORMAL66-A dispatchHF6a9d59cf pushed on branch. SAME original process host5871/845PID47520/owned4c9372284572 at18percent, F marker observed but no terminal/failedID/traceback yet; live010aa172736 under HTTP/normal66-final-doccarrier-v1/leg-a-v1. Continue SAME process to terminal; B only if actual A GREEN/CLEAN, no rerun/timeout/base/scope waiver or guessed cause. Earlier repairedhealthy1cf1ff plus uncollected73b015 cover HTTP52+arch22 on0e5f/source exact, no synthetic74 receipt or native-role/pristineclosure credit; original865aceRED retained. Named public four ROOT results byte-verified in observed sync-state3be11df5 via named-sync-evidence-verification-v1/RESULT.json; only named blobs/ref verified, not fullcache/currentmemory mirror. Native/default/cohort/TLS/errorlogger/SSE/assets/earlyconsumers/VERSION/fullgates/IR/verifiedmerges/release/deploy/full6 OPEN. RealaccountsBLOCKEDP7P8/P5appIMAGE.3held; noautoMerge.")
replace_line(lambda s: s.startswith("ANSWER ") and "PORTALCOREIPC POINTER;" in s,
    f"ANSWER {now} TO ROOT / CODEX-P5: PORTALCOREIPC POINTER Draft194; source9HOLD/RootGitHF, both original NORMAL64 A/B each12536PASS/CLEAN on0ab339ba4d9a53ee76cf169a3335ffa4a4b1c120/Td3827490/all2539exact, receipts6b5b311a/0aa7052b. TerminalHF94e6 retained; clean docs-only carrier now9644535485156289659339690692b708b5426e0d/T85f4d3e8/count2539, proof388d0a exact source45/nonDoc/modes/input6. Carrier does not retag old gateHEADs or qualify193brain delta automatically. Finaltrain439/465 normal path requires focused/native then current-main carrier/fullx86/routerA/B/oneintegratedreview; no urgent-blocker exception measured, no premature merge/autoMerge. Required native/default/cohort/TLS/SSE/earlyconsumers/VERSION/gates/review/verifiedmerge/release/deploy/full6 OPEN; realaccountsBLOCKEDP7P8.")
replace_line(lambda s: s.startswith("| P6 private portal Core IPC consumer |"),
    "| P6 private portal Core IPC consumer | RootCodex01a1d35d-6f16 / source9HOLD +RootGitHF / win-naji; [Draft194](https://github.com/prositesa/crypto/pull/194) | NORMAL64 A/B each12536PASS/CLEAN on0ab/all2539, receipts6b5b/0aa705. Docs-only current964453/proof388d0a preserves source45; original receiptHEADs retained. Native/default/finaltrain/IR/verifiedmerge/release/full6 OPEN. |")
replace_line(lambda s: s.startswith("| P6 productive VERSION observation and durable admission |"),
    "| P6 productive VERSION observation and durable admission | RootCodex01a1d35d-6f16 / transport source29 +nativechild6/ownTaskGitHF / win-naji; [Draft196](https://github.com/prositesa/crypto/pull/196) | SOURCE26WIP55a20daf/count2544; two service controls pending/queryheld. Native6+record6 staticPASS/newcases UNRUN; current whole static typing/style debt under owner. Root early fact/historyIR OPEN3 pending corrected delta/controls. No runtime/gates/native cohort/installer/rollback/canary/full6 acceptance. |")
replace_line(lambda s: s.startswith("| P6 paired provider disable consumer |"),
    "| P6 paired provider disable consumer | RootCodex01a1d35d-6f16 / SBox source7/ownTaskGitHF / win-naji; codex/p6-portal-disable | Product3c906HOLD/staticPASS63e7; source5WIP22eed/staticnew2PASS747a/new33casesUNRUN. Original scanner12raw9a268/allsourceheld. Arch2 bounded preedit amendmentd2431c active, original grants/oracles held; empty WRITEcell narrow security/control delta authorized. Early source3 review only; wholeIR/gates/native/default/release/full6 OPEN. |")
replace_line(lambda s: s.startswith("| P6 actual browser HTTP pairing and private read |"),
    "| P6 actual browser HTTP pairing and private read | RootCodex01a1d35d-6f16 / source7HOLD +Gate exclusiveTaskGitHF / win-naji; [Draft195](https://github.com/prositesa/crypto/pull/195) | First original NORMAL66-A RUNNING sourceeac169/T02de/all2542/PG66GREEN97e2/dispatch6a9d. F marker observed/no terminalcause yet; same845 process only, B conditional on actualGREEN/CLEAN. Old1cf1ff+73b015 retained on0e5f, original865aceRED not relabelled. Native/default/IR/finaltrain/merge/release/full6 OPEN. |")
replace_line(lambda s: s.startswith("- نجح فحص ربط البوابة في الجزأينA وB"),
    "- نجح ربط البوابة في الجزأينA وB بـ١٢٥٣٦ اختبارًا لكل جزء، وHTTP٥٢ والمعمارية٢٢ عبر إيصالين. الفحص الأوسع لـHTTP جارٍ وأظهر علامة فشل دون نتيجة نهائية أو سبب مثبت بعد؛ لا تُعاد العملية ولا يبدأ الجزءB قبل نجاحA. نُشر مصدرVERSION غير مكتمل في الطلب١٩٦؛ تصحيح ملاحظات المراجعة وضوابطه جارٍ. أُضيف مصدر تعطيل المزوّد وفحصه الثابت؛ ضوابطه ومعماريته ومراجعته وتشغيله باقية، ولا أمر تداول أو صلاحيةLIVE.")
replace_line(lambda s: s.startswith("- المرحلة٦ مفتوحة. اجتاز نطاق سجل نتيجة المزوّد"),
    "- المرحلة٦ مفتوحة. اجتاز نطاق سجل نتيجة المزوّد٧٦٧٥ اختبارًا وحماية الطلبات٣٢٥٣ على مصدر كل منهما، وصُححت حالات تهيئة محددة مع حفظ الفحوص الكلية الفاشلة. آخر مزامنتين رُفضتا بسبب القفل؛ الأدلة الأربعة المسماة متطابقة في نسخة المزامنة المرصودة، ولا إثبات لمزامنة كاملة. هذه نتائج مكوّنات محدودة، ولا تعني قبول المرحلة كاملة.")
after = "".join(lines).encode("utf-8")
assert after != before
assert run("git", "rev-parse", "HEAD") == before_head
assert handoff.read_bytes() == before
handoff.write_bytes(after)
save(OUT / "RESULT.json", {
    "observed_at": now, "before_head": before_head,
    "handoff_before_sha256": hashlib.sha256(before).hexdigest(),
    "handoff_after_sha256": hashlib.sha256(after).hexdigest(),
    "sync_result_sha256": sync_sha, "early_source3_review_sha256": review_sha,
    "tracked_scope": ["docs/HANDOFF.md"], "product_changed": False,
})
run("git", "diff", "--check", "--", "docs/HANDOFF.md")
run("git", "add", "--", "docs/HANDOFF.md")
assert run("git", "diff", "--cached", "--name-only") == "docs/HANDOFF.md"
run("git", "commit", "-m", "docs: record current Phase 6 source work and HTTP gate status")
run("git", "push", "origin", "main")
print(json.dumps({"head": run("git", "rev-parse", "HEAD"), "evidence": str(OUT)}, ensure_ascii=False))
