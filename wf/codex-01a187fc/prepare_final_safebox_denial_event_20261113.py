from pathlib import Path
import hashlib
import json

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/p6-current-status-startup"
B = R / ".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1"
sha = lambda raw: hashlib.sha256(raw).hexdigest()
p = B / "safebox-author-v1/rpc2-denied-implementation-v1/final-source-v1/FROZEN.json"
assert sha(p.read_bytes()) == "06a45f75d5552b0239f859b60e7e7d5fa996496b6dfdcc8f757adb62c1607123"
frozen = json.loads(p.read_bytes())
source = dict(frozen["sources"])
assert all(sha((W / n).read_bytes()) == digest for n, digest in source.items())
mf = "src/trader_safebox/data/MANIFEST.toml"
source[mf] = sha((W / mf).read_bytes())
assert source[mf] == "e43c5fe38b26f5c7341c583e20375b97a7ca744e8f3fc1994714db889ac91798"
E = B / "root-final-safebox-denied-packet-v1"
assert not E.exists()
E.mkdir()
cp = E / "CHECKPOINT.json"
cp.write_text(json.dumps({
    "sources": source, "source_frozen_sha256": sha(p.read_bytes()),
    "source_static": frozen["static_full12_sha256"],
    "composed_dependency_gate": "OPEN Runtime changed after own static; fresh final pre-gate needed",
    "runtime": "ALL100UNRUN", "scope": "SOURCE_ONLY_NO_NATIVE_OR_PHASE_ACCEPTANCE",
}, indent=2) + "\n", encoding="utf-8", newline="\n")
event = {
    "checkpoint": str(cp.relative_to(B)).replace("\\", "/"), "checkpoint_sha256": sha(cp.read_bytes()),
    "source_key": "sources", "sha_format": "string", "evidence": "root-final-safebox-denied-preservation-v1",
    "stage_sources": [
        "src/trader_safebox/attestd/status_core_rpc.py", "src/trader_safebox/attestd/status_execution.py",
        "tests/safebox/attestd/test_current_status_context.py", "tests/safebox/attestd/test_current_status_native_execution.py", mf,
    ],
    "commit_message": "WIP: preserve authenticated deny-only status cleanup controls",
    "summary_prefix": "- حُفظ تنفيذSTATUS عند الإقلاع",
    "now": (
        "ANSWER 2026-11-13 TO ROOT / CODEX-P5 / STARTUP AUTHORS: CURRENTSTARTUP THISCOMMIT preserves SafeBoxdeniedfinal12 "
        "FROZEN06a45f75/static12PASS3ca58fe6 onheldown+then-dependencyinputs, new24+old76=100ALLruntimeUNRUN/22functions. "
        "CoreRuntime changedAFTERthatstatic, sofinalcomposedinputpre-gateOPEN, neverreuseascurrentwholeGREEN. "
        "Source3denialtype onlyafteractualcore_custody normalexit/finalnativecheck, originalrequest/positivewireprefixfixed; "
        "typedauthenticatednegativeafterrealterminalEOFHelperSession.close usesactualownedcancel/outputstopCANCELLED/"
        "originalEXITED; genericoldprooflossHOLD unchanged. Actualrevoke/forwardUNKNOWN/prestartnoRoot/unknowncleanup/"
        "latecustody-mutant controls sourceonlyUNRUN. IdentityRPC ec01/status_protocol8d/prefixf6b andotherold76 ASTbytes unchanged. "
        "RootMF321 repinnedONLY5FILE hashes toe43c5fe3, inverse62f/all321physicalhashes/PIN-INVARIANTkindsdataorder+7locks exact "
        "root-manifest-denied-v2. CoreimmutableBASE9a928/static5775/60UNRUN preserved4a73 viaindex-only, NOTcurrentliveCore3/held/lifetime "
        "qualification; sameauthor currentCore3denied +typedoriginalAccountOpheld/wake +obsoleteboundproof controlsACTIVE. "
        "Rootfactoryrecovery80d1sourcewired/actualfactoryrestartcontrolUNRUN; a6econsumer/1d29oracle/primary2b0sourceC0 retained. "
        "ONEindependentbatchACTIVE/finalCore packet+addedcontrolsreviewpending. c990Timerfull4A7755PASS488e scopedoldinputonly. "
        "Allsource20+companions NOTaccepted/STARTUPUNHOOKED/VERSIONHELD/default/native/Homes/cohort/portal/release/full6OPEN. "
        "NEXT finalCore10+new2 seal, freshcomposedstatic/pre-gate/realhealthy thenaffectedqualification; Portal8proposal4837afterfreeze. "
        "Latest54326syncLOCK_HELD/mirrorUNCONFIRMED/no break; source/docs pushed."
    ),
    "row": (
        "| P6 genuine current-account STARTUP STATUS vertical | RootCodex01a1d35d-6f16 / CoreRunnertransport7 +SafeBoxcanary10 +Rootfinal3 / win-naji; "
        "codex/p6-current-status-startup | THISCOMMIT SBoxdeniedfinal12FROZEN06a45/static3ca58 PASSatheldinputs/"
        "CoreRuntimechangedafter→freshcomposedpre-gateOPEN;22functions100UNRUN(old76exact+new24). "
        "Typeddenialafterfinalcustody/actualnativecleanup;genericprooflossHOLD/requestpositivefixed. MF321e43c ONLY5FILEsha/"
        "inverse62f/321physicalhashes/PIN-INVARIANT+7lockshold. CorehistoricalBASE9a928/60UNRUN preserved4a73, "
        "currentCore3denial+AccountOpheld/wake+boundlifetime fixes/controlsACTIVE/finalCorepacketpending. "
        "Rootrecovery80d1/a6e/1d29/2b0retained/integratedbatchACTIVE/allruntimeUNRUN. "
        "c9907755oldscopeGreenonly; Source20+companionsUNHOOKED/VERSION/default/native/cohort/portal/release/full6OPEN. "
        "NEXT finalCorefreeze/freshpre-gate/healthy/affected thenPortal8. |"
    ),
    "summary": (
        "- حُفظ تنفيذSTATUS عند الإقلاع وضوابط الرفض الموثق بالخزنة:١٠٠ حالة غير مشغّلة، مع إبقاء الحالات٧٦ السابقة مطابقة. "
        "تُستكمل ضوابطCore والانشغال والتعافي قبل الفحص المتكامل والتشغيل. نجاح التوقيت٧٧٥٥ محفوظ؛ البوابة والراوتر والقبول الكامل للمرحلة٦ باقية."
    ),
}
out = R / "_wf/codex-01a187fc/startup_final_safebox_denial_event_20261113.json"
assert not out.exists()
out.write_text(json.dumps(event, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
print(str(out))
