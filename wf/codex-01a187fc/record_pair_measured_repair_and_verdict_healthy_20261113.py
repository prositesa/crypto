"""Record measured Pair lifecycle causes and healthy native verdict controls."""
from pathlib import Path
import datetime
import hashlib
import json
import os
import subprocess

R = Path("C:/Users/NSDAA/CRYPTO")
B = R / ".cache/p6-full-closure/early-portal-20261113"
P = B / "pairing-author-v1/pair01-02-baseline-source-v2/DIAG-P6-PAIR-LIFECYCLE-BASE4-A/ROOT_ACTUAL_RESULT.json"
V = R / ".cache/p6-full-closure/canary-verdict-20261113/DIAG-P6-VERDICT-HEALTHY2-A/ROOT_ACTUAL_RESULT.json"
sha = lambda raw: hashlib.sha256(raw).hexdigest()
assert sha(P.read_bytes()) == "e62b2ebd76bfb800ee713b191da7e797e046a8fe2dbb5d42b369d925192691d0"
assert sha(V.read_bytes()) == "1a154bb557b9ab8cd8c5cf5f0719ef30da137db50ff5a5476365a7873d77eee2"
pair, verdict = json.loads(P.read_bytes()), json.loads(V.read_bytes())
assert pair["outcomes"] == {"failed": 2, "passed": 2}
assert verdict["outcomes"] == {"passed": 2}
for actual in (pair, verdict):
    assert actual["identity"] == "PROVEN_CLEAN_AND_UNCHANGED"
    assert actual["included_RAW_and_all_metadata_before_after_exact"] and actual["deselected"] == 0
for path, label, chunk in [
    (P, "DIAG-P6-PAIR-LIFECYCLE-BASE4-A", "062a23"),
    (V, "DIAG-P6-VERDICT-HEALTHY2-A", "42c89d"),
]:
    target = path.parent / "EXACT_LABEL_ABSENCE.json"
    assert not target.exists()
    target.write_text(json.dumps({"label_filter": "label=trader.linux-gate.label=" + label, "chunk": chunk, "exit": 0, "stdout": "", "scope": "Exact label absence only; no removal"}, indent=2) + "\n", encoding="utf-8", newline="\n")
now = (
    f"ANSWER {datetime.datetime.now(datetime.timezone.utc).isoformat()} TO ROOT / CODEX-P5: PR187 actualFIRST4baseline f798 TERMINAL2PASS2FAIL/CLEAN/all2503held, actuale62b2ebd76bfb800ee713b191da7e797e046a8fe2dbb5d42b369d925192691d0. "
    "Wirehealthy+ownedendpointhealthyPASS beforecausal2; originalcancel-beforeentry finalcapturedclientmap/fd(1,22) vs(0,-1), originalcallback secondary finalnotification(False,False,False,1) vs(True,True,True,0). "
    "OriginalrealFD/Task/endpoint/custody cleanup andprimaryfacts reached beforefinalgap oracles; fixtureclosedownedleakaftercapture soCLEAN, notGCcredit/nativeadmission. LaterfixednoteassertioninsecondcaseUNREACHED untilrepairedrun. "
    "Root RELEASES samePairauthor bounded productionpairing.py ONLY cleanup/done/close ownership: retire everyresidual originalacceptedpeer onclose independentof_serve firstentry, preserveoriginalFDidentity/foreignFDs/allothercleanup. "
    "Guaranteeacceptorcancellation+_stopped notification whenlistenercleanup raisesunexpectedsecondary; retainexactworkerprimary andfixedsecondarycleanupdebt, no callbackescape/hang orsuccess. "
    "No authentication/framing/peer/timeout/mutation/persistence/replay/nativeUID/default change; all53tests56c andwire/domain/base5 BYTEFIXED. Minimalnewstate onlyifneeded/explicitlyproved; no duplicatepolicy/IOgrant. "
    "Source/static/inverse/freeze thenintegrateddelta/currentPG andfailed2ONLY; healthy2passed reused, fullaffected8 later. HTTP4final5141/staticb9c6/70UNRUN heldwhileownerfixesmeasuredPairRED. "
    "Nativeverdict56f sourceIR8324CLOSED0/currentPGGREEN4/all2498held andfirsthealthy2(actualnewcodec+genuinegen0nativeaccepted/noDECISION) PASS/CLEAN1a154bb557b9ab8cd8c5cf5f0719ef30da137db50ff5a5476365a7873d77eee2. "
    "Remainingnew37+affectedcurrentconsumersNEXT, no installedreader/release/nativeacceptance. OriginalAuto7634/Core7699/Device3162componentpasses reused. "
    "Startup/current-accountSTATUS proposalbc000495 identifiesactual22pathpairedchain/Rootexecutorunchanged; unimplemented/ownershipcoordinationrequired, no fakeHUMANlogin/cachedstatus. "
    "P5 .3maintenance/IMAGE/appsource remainsheld; allPhase6/fulltrain/merge/deployOPEN."
)
targets = [
    (R / ".claude/worktrees/p6-portal-pairing", "codex/p6-portal-pairing"),
    (R / ".claude/worktrees/p6-canary-verdict", "codex/p6-canary-verdict"),
    (R, "main"),
]
for root, branch in targets:
    assert not subprocess.check_output(["git", "diff", "--cached", "--name-only"], cwd=root).strip()
    assert not subprocess.check_output(["git", "status", "--porcelain", "--", "docs/HANDOFF.md"], cwd=root).strip()
    path = root / "docs/HANDOFF.md"
    before = path.read_bytes()
    text = before.decode("utf-8").replace("\r\n", "\n")
    marker = "## Now (current entries only)\n"
    arabic = "## ملخص للمستخدم (Arabic summary for the user)\n"
    assert text.count(marker) == text.count(arabic) == 1
    parts = [
        part for part in text.split("\n\n")
        if not (part.startswith("ANSWER 2026-11-13") and ("PR187 TESTS-ONLYnew2 frozene27" in part or "NativeCANARY_VERDICT exact8 source frozen735" in part))
    ]
    text = "\n\n".join(parts).replace(marker, marker + "\n" + now + "\n", 1)
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if line.startswith("| P6 portal operator pairing Unix transport |"):
            cells = line.split("|")
            cells[3] = " Actualbaseline4e62b2PASS2FAIL/CLEAN/2503: healthy2PASS thenexactcancelledpeerleak+missingprimarynotification. PairauthorRELEASED boundedpairing.pycleanup only; all53tests56c/sourceinputsheld. Fix+delta/PG/failed2NEXT; native/default/full6OPEN. "
            lines[i] = "|".join(cells)
        elif line.startswith("| P6 native durable canary verdict |"):
            cells = line.split("|")
            cells[3] = " Source56f/735e/IR8324CLOSED0/PGGREEN4/2498; firsthealthy2PASS/CLEAN1a154, remaining37+affectedNEXT. OriginalProbe/debt/currentness/oldgoldens held; actualreader-release/rollback/native/backoff/startup/default/full6OPEN. "
            lines[i] = "|".join(cells)
        elif line.startswith("| P6 current-device HTTP admission consumer |"):
            cells = line.split("|")
            cells[3] = " Source4final5141/staticPASSb9c6/all70UNRUN/old10inputsheld. Sameowner nowprioritizes actualPair2RED repair; source4retained. Rootpreservation/IR/architecture/nativeHTTP/TLS/Core/SSE/default/full6OPEN. "
            lines[i] = "|".join(cells)
    text = ("\n".join(lines) + "\n").replace(arabic, arabic + "\n- نجح ضابطا سجل نتيجة الفحص الأصلية. أثبت ضابطا الاقتران حالتي إنهاء الموارد المحددتين بعد نجاح المسار السليم؛ أُسند إصلاحهما المحدود إلى صاحبهما مع ثبات الاختبارات. الربط والتأهيل الأصلي والقبول الكامل باقية.\n", 1)
    temporary = path.with_name("." + path.name + ".pair-measured-verdict-healthy.tmp")
    assert not temporary.exists()
    temporary.write_text(text, encoding="utf-8", newline="\n")
    assert path.read_bytes() == before
    os.replace(temporary, path)
    subprocess.run(["git", "add", "--", "docs/HANDOFF.md"], cwd=root, check=True)
    subprocess.run(["git", "commit", "-m", "Record measured pairing lifecycle failures and healthy native verdict controls"], cwd=root, check=True)
    subprocess.run(["git", "push", "origin", branch], cwd=root, check=True)
print("MEASURED_PAIR_REPAIR_LEASE_AND_VERDICT_HEALTHY_RECORDED")
