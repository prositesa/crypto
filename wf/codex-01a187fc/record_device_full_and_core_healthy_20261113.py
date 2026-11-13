"""Record bounded formal device completion and Core healthy-first qualification."""
from pathlib import Path
import datetime
import hashlib
import json
import os
import subprocess

R = Path("C:/Users/NSDAA/CRYPTO")
B = R / ".cache/p6-full-closure/early-portal-20261113"
sha = lambda raw: hashlib.sha256(raw).hexdigest()
checks = [
    (B / "PRE-P6-PORTAL-DEVICE-A/ROOT_ACTUAL_RESULT.json", "db5efb251a9a1636c8f8a605b7cccbb8134be8d73f7657df661b08762de01bc7", 3162),
    (B / "core-private-projection-author-v1/checkpoint-004/DIAG-P6-CORE-VIEW-HEALTHY2-A/ROOT_ACTUAL_RESULT.json", "1ba6ad537d45df6e060f5eccaa1ea45f9e4a3694ae6330aac5a14781cb5974c5", 2),
]
for path, pin, count in checks:
    assert sha(path.read_bytes()) == pin
    actual = json.loads(path.read_bytes())
    assert actual["outcomes"] == {"passed": count} and actual["exit"] == 0
    assert actual["identity"] == "PROVEN_CLEAN_AND_UNCHANGED"
    assert actual["included_RAW_and_all_metadata_before_after_exact"] and actual["deselected"] == 0
for relative, chunk, label in [
    ("PRE-P6-PORTAL-DEVICE-A", "705ca5", "PRE-P6-PORTAL-DEVICE-A"),
    ("core-private-projection-author-v1/checkpoint-004/DIAG-P6-CORE-VIEW-HEALTHY2-A", "a2f586", "DIAG-P6-CORE-VIEW-HEALTHY2-A"),
]:
    path = B / relative / "EXACT_LABEL_ABSENCE.json"
    assert not path.exists()
    path.write_text(json.dumps({"chunk": chunk, "exit": 0, "stdout": "", "filter": "label=trader.linux-gate.label=" + label, "scope": "Exact-label absence; no removal"}, indent=2) + "\n", encoding="utf-8", newline="\n")
utc = datetime.datetime.now(datetime.timezone.utc).isoformat()
now = (
    f"ANSWER {utc} TO ROOT / CODEX-P5 / P6 OWNERS: Root-P6 CURRENT bounded closure results. "
    "PR184 Devicecc5 originalcanonical845 FULL6actualaffected LinuxA TERMINAL3162PASS/0other/CLEAN/all2499held, actualdb5efb251a9a1636c8f8a605b7cccbb8134be8d73f7657df661b08762de01bc7, pytest2537.96s/stage2540.3s. "
    "SourceIRa58CLOSED0/focused22e66 reused; original27P5F217c and12P12Fa991 preserved. Rawsummary/receipt/physicalbeforeafter archived, exactlabelabsence705ca5; this closes only bounded current6path Linuxscope, not actualnative1002/default/HTTP/phase. "
    "PR186 Corec63/repaire6ee/Rootnonauthor deltaIRf35CLOSED0/currentPGGREEN5/2496: actualfirsthealthy2constructor+HUMANaccounts/modelread+strictcodec PASS/CLEAN1ba6ad537d45df6e060f5eccaa1ea45f9e4a3694ae6330aac5a14781cb5974c5. "
    "Originalcanonical845 FULL5actualaffected nowRUNNING90229/PRE-P6-CORE-VIEW-A/wrapperformalproof, includesall90 controls+existingaffected inputs. Original675eOPEN3 sourceconditions preserved, no inventedoldruntimeRED; wire/UID1002/privateHTTPS/default/metadata remainsUNHOOKED. "
    "PR185 AUTO02 actualnew1 baseline9b73 1FAIL0PASS/CLEAN/all2495 afterall4 originalaccounting andactualcancelledrowretirement at admitted_while_hidden=True. FinalseenassertionUNREACHED. "
    "Sameauthor repairingONLY_busy ephemeraloriginal_queued visibility ambiguityhold; firstWIP0da8/runtime7279+test2babBYTEFIXED, static/inverse/freeze next. Old21PASS3511/repaired3PASS8de8/AUTO01baselinead3 retained. "
    "Echo/backoff/startup/version genuineSTATUS proposal7d5169b9 is source-onlyUNIMPLEMENTED, no OK/NOTCHECKED readiness/reset inference. "
    "Pairing4sourceauthorACTIVE/c1bbfirstcoherentWIP/staticpending oncodex/p6-portal-pairing release9a61; exactlocal1002server/1003onlykernelpeer contract and originalcustody, notnativepositive. "
    "PR183 originalHUMAN source4f formal4RED7608PASS1staticFAIL5e240 retained; test-onlyabea/currentPG6853/failed1PASS/CLEAN2ba3/productunchanged. Integratedguardreview/finaltrain/native remainOPEN, no freshwholeGREEN. "
    "PR182 source390/e02 FULL17Linux3120PASS/CLEAN0f276/sourceIR0337 retained, no replay. "
    "NativeR2teninputs terminal0/all10checks0 actual628e/Joined7add/handover284e alreadyyieldedtoP5; originaldata/runs/FULLlock held/C186UNKNOWN. P5 resolver/nativeHTTP/window remaintheirs, no ordinaryARM/role actions. "
    "Imageoriginal7785P2F1skip stillRED; f91c laterwrappeddiagnostic isnotoriginalH5FIRSTbefore, genuineunwrappedFIRST awaitsHTTP/prerequisites/window. "
    "Finaltrain/wholegates/integratedreview/verifiedmerges/image/default/release/deploy/fullPhase6OPEN. Source/docspushed; latestsync41231LOCK_HELD, no lockbreak, completeignoredcachemirrorUNCONFIRMED. "
    "Hostinversepreparation refusal980c wasbeforeanysource/docs/Git/native mutation; originalworkflow/failure preserved undercheckpoint004/ROOT_INVERSE_PREPARATION_REFUSAL, exact uniquelyanchored forward wholebyteproof then passed. Requiredscope continuesparallel/no freeze."
)
rows = {
    "P6 early portal device custody": "FULL6actualaffected3162PASS/CLEAN/all2499held db5efb25 oncc5; sourceIRa58/focused22e66 reused, originals217c/a991 preserved. BoundedLinuxscopecomplete; actualnativeUID1002/default/HTTPS/CSRF/SSE/finaltrain/full6OPEN.",
    "P6 Core private account and sign-in projection": "Currentc63/PGGREEN5/2496/sourceIRf35CLOSED0; firsthealthy2PASS/CLEAN1ba6. Originalcanonical845 FULL5actualaffected RUNNING90229/PRE-P6-CORE-VIEW-A includesall90; original675e retained. Wire/UID1002/metadata/HTTP/default/full6OPEN.",
    "P6 HUMAN canary production caller": "Originalformal4RED7608PASS1staticFAIL5e240 retained; testonlyabea/product4funchanged/currentPGGREEN6853/failed1PASS/CLEAN2ba3. No7608replay/wholeREDupgrade. Guardbatchreview/native/default/finaltrain/gates/full6OPEN.",
}
superseded = (
    "Coreprivate PR186 same4 batchrepair",
    "PR185 AUTO02 new1 originalbaselineed005",
    "Root-P6 current closure work,",
    "PR185 source52d FIRST21Linux",
    "— P6 HUMAN current:",
    "— P6 portal current:",
    "— P6 automatic current:",
    "— P6 native current:",
    "— P6 image current:",
    "Root-P6 CLAIMS disjoint early-portal device-custody",
)
for root, branch in [
    (R / ".claude/worktrees/p6-portal-device-custody", "codex/p6-portal-device-custody"),
    (R / ".claude/worktrees/p6-brain-private-view", "codex/p6-brain-private-view"),
    (R, "main"),
]:
    assert not subprocess.check_output(["git", "diff", "--cached", "--name-only"], cwd=root).strip()
    assert not subprocess.check_output(["git", "status", "--porcelain", "--", "docs/HANDOFF.md"], cwd=root).strip()
    path = root / "docs/HANDOFF.md"
    original = path.read_bytes()
    text = original.decode("utf-8").replace("\r\n", "\n")
    marker = "## Now (current entries only)\n"
    arabic = "## ملخص للمستخدم (Arabic summary for the user)\n"
    assert text.count(marker) == text.count(arabic) == 1
    text = "\n\n".join(
        part for part in text.split("\n\n")
        if not (part.startswith("ANSWER 2026-11-13") and any(value in part for value in superseded))
    )
    text = text.replace(marker, marker + "\n" + now + "\n", 1)
    lines = text.splitlines()
    for label, status in rows.items():
        indexes = [i for i, line in enumerate(lines) if line.startswith("| " + label + " |")]
        if indexes:
            assert len(indexes) == 1
            cells = lines[indexes[0]].split("|")
            cells[3] = " " + status + " "
            lines[indexes[0]] = "|".join(cells)
    text = ("\n".join(lines) + "\n").replace(
        arabic,
        arabic + "\n- نجح فحص حفظ الأجهزة الكامل ضمن نطاقه في٣١٦٢ اختبارًا، ونجح ضابطا قراءة الحسابات والترميز. فحص نطاق القراءة الكامل جارٍ، ويستمر إصلاح الاستئناف وتنفيذ الاقتران؛ التأهيل الأصلي والدمج والنشر والإغلاق الكامل باقية.\n",
        1,
    )
    temporary = path.with_name("." + path.name + ".device-full-core-healthy.tmp")
    assert not temporary.exists()
    temporary.write_text(text, encoding="utf-8", newline="\n")
    assert path.read_bytes() == original
    os.replace(temporary, path)
    subprocess.run(["git", "add", "--", "docs/HANDOFF.md"], cwd=root, check=True)
    subprocess.run(["git", "commit", "-m", "Record complete device affected pass and healthy private account reads"], cwd=root, check=True)
    subprocess.run(["git", "push", "origin", branch], cwd=root, check=True)
print("DEVICE_FULL_AND_CORE_HEALTHY_RESULTS_RECORDED")
