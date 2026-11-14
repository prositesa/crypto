"""Preserve two source-review findings and the current whole-P6 queue."""
from __future__ import annotations

import hashlib
import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path

root = Path("C:/Users/NSDAA/CRYPTO")
base = root / ".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1"
out = base / "portal-http-runtime-next-v1/integrated-review-v1/DISABLE_SOURCE3_FINDINGS.json"
assert not out.exists()


def run(*args: str) -> str:
    return subprocess.run(args, cwd=root, check=True, capture_output=True, encoding="utf-8").stdout.strip()


source = "c90671ac776ef1ad3c1ca499fb8d1644b1bb098c"
sources = {
    name: run("git", "show", f"{source}:src/trader_dash/{name}.py")
    for name in ("app", "core", "security")
}
assert "_HTTP_WRITE_CLOSURE[0].cell_contents" in sources["security"]
assert "if type(reply) is aw.AdminRefusedV2:" in sources["app"]
assert "await self._finish(writer, endpoint)\n            return reply" in sources["core"]
assert "_DISABLE_WIRE" in sources["core"]
now = datetime.now(UTC).isoformat()
data = {
    "observed_at": now, "source_head": source,
    "origin": "Author source findings independently checked against frozen source3 by Root; no runtime test",
    "status": "OPEN_OWNER_SOURCE7_CORRECTIONS_AUTHORIZED_BEFORE_EDIT",
    "findings": [
        {"id": "DISABLE-IR-01", "severity": "error-mapping", "source": "security.http_source_declarations",
         "reason": "Empty contextmanager closure cell raises ValueError; generic malformed classification can replace the required held-source classification.",
         "bounded_correction": "Catch only cell-read ValueError into original CustodyHeldError; preserve original closure/code/bindings and add empty/replaced-cell controls."},
        {"id": "DISABLE-IR-02", "severity": "incorrect-success", "source": "core.disable after _finish / app._disable after await",
         "reason": "The original refused reply can survive cleanup await while aw.AdminRefusedV2 binding changes; the App identity branch can then fall through into HTTP200 encoding.",
         "bounded_correction": "Capture original two replyclasses, require identity in original source helper and recheck after cleanup plus before App classification; actual cleanup-await mutation must prove503/no200 and one original HUMAN effect without retry."},
    ],
    "unchanged_requirements": ["old read/pair/business bodies and payloads", "one fixed disable command", "original custody/current-CSRF checks", "owned cleanup/first primary", "no new generic network grant"],
    "owner": "p6_safebox_failure on codex/p6-portal-disable source7",
    "review_closed": False, "runtime_credit": False, "native_credit": False,
}
out.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
sha = hashlib.sha256(out.read_bytes()).hexdigest()
assert run("git", "diff", "--cached", "--name-only") == ""
head = run("git", "rev-parse", "HEAD")
hf = root / "docs/HANDOFF.md"
before = hf.read_bytes()
lines = before.decode("utf-8").splitlines(keepends=True)
nl = "\r\n" if b"\r\n" in before else "\n"


def replace(predicate, value: str) -> None:
    indexes = [i for i, line in enumerate(lines) if predicate(line)]
    assert len(indexes) == 1, indexes
    lines[indexes[0]] = value + nl


replace(lambda s: s.startswith("ANSWER ") and "Phase6 OPEN, sameCodex01a1d35d-6f16/win-naji; delegated verification-wave" in s,
    f"ANSWER {now} TO ROOT / CODEX-P5: PHASE6 FULL CLOSURE CURRENT OPEN; sameRootCodex01a1d35d-6f16/win-naji. Priority queue is finish actual VERSION29/Disable7 source corrections and meaningful controls while firstHTTPNORMAL66A runs; preserve all previous bounded Core7699/Device3162/Auto7634/Verdict7675/Admission3253/DATA8907/Timer7755 successes on their ORIGINAL sources and historical RED failures. Portal194 source0ab has actual12536PASS/CLEAN in eachNORMAL64A/B; docs-carrier964453 preserves source45. HTTP195 sourceeac169/T02de/2542 currentPG66GREEN97e2, firstnormalA SAMEoriginal845 RUNNING/F observed/no terminalcause yet, Gate exclusiveHTTPW lease/B conditional actualGREEN. VERSION196 WIP55a20/source26 with Root3source findings correction/controls/static pending, native reader8 release STOP. Disable7 WIP22eed/source3c906 and newtests33UNRUN; originalscanner12findings qualified9a268, bounded arch2 authoractive. Two original source findings are OPEN under sameowner, evidence DISABLE_SOURCE3_FINDINGS.json SHA{sha}: empty WRITEcell must mapHOLD; replyclass substitution duringcleanupawait must never turn originalrefusal intoHTTP200. Both precise source7 deltas/controls authorized beforeedit, no genericgrant/role waiver. NEXT qualify final owned sources/close integrated deltas then originalPG/focused new-failed-affected scopes; preserve Green/no routine replay. Remaining earlyL12health/marketSSE/Arabicassets and B11account/settings/signin consumers, original supervisor/IMAGE/SI9/native1001-1003/cohort/defaultTLS/errorlogger/canary, mutations/requiredfullgates/oneintegratedbatch/currentmaincarrier/nativeA-B/verifiedmerges/release/deploy and currentHF/sharedmemory all OPEN. P9 productive metrics/discussion/readview and P17 fullReact retain actual planowners, shared dependencies explicit/no blanket phase transfer. Real provider signin/Kimi renewal/captures/canaries/probes BLOCKEDuntilP7P8acceptancestep, not waivedGREEN/no earlyask. P5app/IMAGE/.3 held by separateRoot01a1d35d-362d, no native/RouterOS/paid/LIVE act fromP6. Latest originalsync56810LOCKHELD1/earlier51615LOCKHELD1;20616partial0 with refused18448deletions, no lockbreak/deletionwaiver/fullmirrorclaim. Named4public results exact atobservedsync-state3be11df5 only; ordinary source/docs pushed. Selected GitHub reference14cases/16selectors/28captures retained asREFERENCE_ONLY with explicit own native debt, no scopefreeze/newframeworkadoption.")
replace(lambda s: s.startswith("| Phase 6 full closure (then 7, then 8) |"),
    "| Phase 6 full closure (then 7, then 8) | RootCodex01a1d35d-6f16 on existing P6 tasks / win-naji; P5 separate01a1d35d-362d | OPEN. Portal64A/B12536each retained; firstHTTP66A RUNNING/Fobserved/no terminalcause/Bconditional. VERSION29/Draft196 WIP+IR3; Disable7 source/arch/controls active+IR2OPEN. NEXT final owned source qualification/new-failed-affected checks, then earlyconsumers/nativeIMAGEcohort/defaultTLS/requiredgates/integratedreview/currentmain/verifiedmerges/release/deploy/HFmemory. RealaccountsBLOCKEDP7P8; P9/P17 originalowners/shareddependencies explicit; no partial completion/earlymerge/LIVE. |")
replace(lambda s: s.startswith("ANSWER ") and "PORTALDISABLE7 SOURCE ACTIVE;" in s,
    next(s.rstrip("\r\n") for s in lines if s.startswith("ANSWER ") and "PORTALDISABLE7 SOURCE ACTIVE;" in s).replace(
        "Empty WRITE closure cell ValueError mapping narrow security/control delta authorized before edit, app/core remain frozen.",
        f"Source review2OPEN SHA{sha}: empty WRITE closure cell must mapHOLD and changed replyclass during cleanupawait must not convert refusal toHTTP200. Narrow security+app/core source7 corrections/real causal controls authorized BEFORE edit and ownerrecords amendment; no frozen old read/pair/business edit."))
replace(lambda s: s.startswith("- نجح ربط البوابة في الجزأينA وB"),
    "- نجح ربط البوابة في الجزأينA وB بـ١٢٥٣٦ اختبارًا لكل جزء، وHTTP٥٢ والمعمارية٢٢ عبر إيصالين. الفحص الأوسع لـHTTP جارٍ وأظهر علامة فشل دون نتيجة نهائية أو سبب مثبت بعد. مصدرVERSION في الطلب١٩٦ غير مكتمل وتصحيح مراجعته وضوابطه جارٍ. مراجعة التعطيل كشفت موضعين لتصنيف الرفض والتحقق من نوع الرد بعد الانتظار؛ أُسند إصلاحهما وضوابطهما قبل التشغيل والاعتماد. لا إعادة لما نجح ولا أمر تداول أو صلاحيةLIVE.")
after = "".join(lines).encode("utf-8")
assert run("git", "rev-parse", "HEAD") == head and hf.read_bytes() == before
hf.write_bytes(after)
run("git", "diff", "--check", "--", "docs/HANDOFF.md")
run("git", "add", "--", "docs/HANDOFF.md")
assert run("git", "diff", "--cached", "--name-only") == "docs/HANDOFF.md"
run("git", "commit", "-m", "docs: preserve disable source findings and Phase 6 closure queue")
run("git", "push", "origin", "main")
print(json.dumps({"head": run("git", "rev-parse", "HEAD"), "review_sha256": sha}, ensure_ascii=False))
