"""Preserve the actual production source while known source-only integration gaps are fixed."""
from pathlib import Path
import ast
import hashlib
import json

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/p6-current-status-startup"
B = R / ".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1"
sha = lambda raw: hashlib.sha256(raw).hexdigest()
core_path = B / "core-runner-author-v1/checkpoint-003-source7-static/CHECKPOINT.json"
sb_path = B / "safebox-author-v1/final-source-v1/FROZEN.json"
assert sha(core_path.read_bytes()) == "6e29d34ab36f8d69b6c82db3e04c24b4ead42e05ce88aaa6d3a12442ce66b7c5"
assert sha(sb_path.read_bytes()) == "f0da73968fc6bf91528233797fdb8a8451a64fa8026c3f61d35dd665f860d92c"
core = json.loads(core_path.read_bytes())
sb = json.loads(sb_path.read_bytes())
sources = {n: row["sha256"] for n, row in core["sources"].items()}
assert len(sources) == 7 and len(sb["sources"]) == 12 and not set(sources) & set(sb["sources"])
sources.update(sb["sources"])
for n in [
    "src/trader/sys/service/server.py", "src/trader/sys/service/brain.py",
    "deploy/router/brain_account_homes.py", "tests/unit/deploy/test_brain_current_status_root.py",
    "tests/safebox/attestd/test_current_account_status_protocol.py",
    "src/trader_safebox/data/MANIFEST.toml",
]:
    sources[n] = sha((W / n).read_bytes())
assert len(sources) == 25
assert sources["src/trader_safebox/data/MANIFEST.toml"] == "62fadc2049a4829177a61abb91aeaa3e5d5c3a1fdf5b129c18087ffd9ac5a332"
assert all(sha((W / n).read_bytes()) == digest for n, digest in sources.items())
packet = B / "root-source20-wip-packet-v1"
assert not packet.exists()
packet.mkdir()
cp = packet / "CHECKPOINT.json"
cp.write_text(json.dumps({
    "sources": sources, "core_checkpoint": sha(core_path.read_bytes()),
    "safebox_freeze": sha(sb_path.read_bytes()), "scope": "SOURCE_WIP_KNOWN_OPEN_FINDINGS_NO_ACCEPTANCE",
    "source_only_open": [
        "Core definition capsule must also pin dynamic producer helpers; same author fix after preservation",
        "New current cleanup must not skip original Runtime cleanup/all provider attempts on failure; same author fix",
        "Root MyPy2 legacy Timer bool guard does not narrow new receipt union; runtime old-family guard already rejects",
        "Core new tests2 authored/static ACTIVE and not staged; all current runtime UNRUN",
    ],
}, indent=2) + "\n", encoding="utf-8", newline="\n")
consumer = "src/trader/sys/service/brain_canary_schedule.py"
raw = (W / consumer).read_bytes()
assert sha(raw) == "2c3ed73bc31458e4c7843de5a987311345161707acb2715e12332a9ee3e7b02e"
claim_dir = B / "root-timer-union-typing-companion-v1"
assert not claim_dir.exists()
claim_dir.mkdir()
(claim_dir / "BASELINE.py").write_bytes(raw)
(claim_dir / "CLAIM.json").write_text(json.dumps({
    "path": consumer, "function": "AutomaticCanaryOwner._consume_provider", "baseline_sha256": sha(raw),
    "effective_owner": "Root companion under selected c70 CS01 actual consumer census",
    "scope": "One explicit native _CompletedStatus class guard before existing bool _old_receipt guard and SID access",
    "unchanged": "All old business/old receipt check/_one/_probe_current/budget/model/payloads and existing tests",
    "finding": "Mypy union-attr/arg-type in unchanged consumer after legitimate Runtime union input; no executed runtime defect claimed",
    "required_control": "Actual new current receipt through real producer is skipped by actual automatic owner without SID access/debit; old path still counted",
}, indent=2) + "\n", encoding="utf-8", newline="\n")
event = {
    "checkpoint": str(cp.relative_to(B)).replace("\\", "/"), "checkpoint_sha256": sha(cp.read_bytes()),
    "source_key": "sources", "sha_format": "string", "evidence": "root-source20-wip-preservation-v1",
    "stage_sources": [
        "src/trader/sys/service/brain_current_status.py", "src/trader/agent/brain/runtime.py",
        "src/trader/sys/service/brain_status_current.py", "src/trader/sys/service/brain_status_query.py",
        "src/trader_harness/supervisor/control_worker.py",
        "src/trader_safebox/attestd/accounts.py", "src/trader_safebox/attestd/helper_client.py",
        "src/trader_safebox/attestd/status_core_rpc.py", "src/trader_safebox/attestd/status_current_wire.py",
        "src/trader_safebox/attestd/status_execution.py", "src/trader_safebox/attestd/status_identity_match.py",
        "tests/safebox/attestd/test_current_status_context.py", "tests/safebox/attestd/test_current_status_native_execution.py",
        "src/trader_safebox/data/MANIFEST.toml",
    ],
    "commit_message": "WIP: preserve paired startup STATUS production and SafeBox controls",
    "summary_prefix": "- حُفظ تنفيذSTATUS عند الإقلاع",
    "now": (
        "ANSWER 2026-11-13 TO ROOT / CODEX-P5 / STARTUP AUTHORS: CURRENTSTARTUP SOURCE20 WIP preserved THISCOMMIT. "
        "All20production paths nowauthored, NOT accepted; Core7cp6e29/static7PASSed5aa529 +SafeBox12FROZENf0da/static12PASS9ebe "
        "preservedwith3currenttests (Root62 +SafeBox76) ALLruntimeUNRUN. Coretests2authored/staticACTIVE/notstaged. "
        "KNOWN SOURCE_ONLY OPEN beforeanyenablement: Corehelper-definitioncapsule mustpin _owner/_startup_selection/_observe_startup; "
        "Runtime current cleanup/Owner close mustattemptall andnever skiporiginalcleanup onnewretirement failure; sameCoreauthorfix afterrelease. "
        "RootRuff-format5PASS; MyPyroot5 RED2 onlyimportedlegacyTimer union-attr/arg-type afterRuntime expandedinput, "
        "existing _old_receipt safelyrejects current but boolguard doesnotnarrow compiler. ROOTCLAIM BEFORE EDIT companionconsumer1 "
        "src/trader/sys/service/brain_canary_schedule.py::_consume_provider addnativeclass guard only, "
        "oldbusiness/_old_receipt/_one/_probe_current/tests fixed; actualgenuinecurrentreceipt+legacycontrol inCoretest2 required. "
        "OriginalRootprimary-close2b0SOURCEC0 retained; currentCorecleanupfinding separate/pending. "
        "RootMF321 updated11FILEsha+new2FILErows, inverse446f exact/allPIN-INVARIANTkind-data-orderheld/all321physicalhashes/all7locks unchanged, "
        "root-manifest-v1 proof; no locked/grant/limitrelaxation. Oldcompanion1d29/Ruff-formatPASS/44cases/other43exact retained. "
        "Timeroriginalfull4A7755PASS/CLEAN488edef2 sourcec990 remainsboundedoldinput acceptance, notexpandedRuntimeunioncredit. "
        "No current20runtime/native/cohort/default/phasecredit; no tests/gates untilcoherentfix+testfreeze. "
        "STARTUPUNHOOKED/VERSIONHELD/actualdirs/Homes/portalCore/TLS/SSE/reader/release/full6OPEN. "
        "Portal8PROPOSAL483771e0 nextAFTER20freeze/newclaim; no portal source yet. "
        "NEXT releaseCore7 forsmallcapsule/cleanupfix, Roottypedconsumercompanion, finalCoretests2, integratedbatch20review/pre-gate/healthy-first. "
        "Latestoriginalsync54326LOCK_HELD/mirrorUNCONFIRMED/no break; source/docs pushed, no .3/paid/LIVE/RouterOS/deploy."
    ),
    "row": (
        "| P6 genuine current-account STARTUP STATUS vertical | RootCodex01a1d35d-6f16 / CoreRunnertransport7 +SafeBoxcanary10 +Rootfinal3 / win-naji; "
        "codex/p6-current-status-startup | SOURCE20WIP THISCOMMIT all20prod authored NOTaccepted; Core7cp6e29/static7PASSed5 "
        "+SBox12f0da/static12PASS9ebe preserved; Root62+SBox76 ALLUNRUN/Coretests2authorstaticACTIVE/notstaged. "
        "KnownCorecapsule-helperpins+newcleanup-skips-old SOURCEfindingsOPEN/sameauthorfix. RootMypy2 importedTimerboolunionnarrowingRED, "
        "ROOTCLAIM companionconsumer1beforeedit nativeclassguardonly/no businesschange/genuinecurrentcontrolrequired. "
        "MF321 only11FILEsha/new2FILE/allPIN-INVARIANT+7lockshold/inverse446f. Rootprimary2b0SOURCEC0 retained/"
        "newCorecleanupfindingseparate. c990Timerfull4A7755PASS/CLEAN488e scopedoldinput, notunioncredit. "
        "exact20/new5+oldoracle1+consumer1/MF1/c70 incompleteUNHOOKED, no tests/gates beforefixfreeze. "
        "VERSION/default/native/Homes/cohort/portal/release/full6OPEN; nextfixes/Coretests2/batchreview/healthyqualification thenPortal8proposal. |"
    ),
    "summary": (
        "- حُفظ تنفيذSTATUS عند الإقلاع وربطCore والمشغّل والخزنة، مع اختبارات الخزنة وقواعدRoot؛ لم تُشغّل بعد. "
        "فحوص المصدر الأساسية ناجحة، وتُستكمل تصحيحات محددة لحماية الإغلاق وتوافق مستهلك التوقيت قبل التشغيل. "
        "نجاح التوقيت٧٧٥٥ محفوظ بنسخته؛ البوابة والراوتر والقبول الكامل للمرحلة٦ باقية."
    ),
}
event_path = R / "_wf/codex-01a187fc/startup_source20_wip_event_20261113.json"
assert not event_path.exists()
event_path.write_text(json.dumps(event, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
print(str(event_path))
