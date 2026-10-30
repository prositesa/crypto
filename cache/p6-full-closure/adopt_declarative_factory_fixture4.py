from pathlib import Path
import hashlib
import json
import subprocess

root = Path("C:/Users/NSDAA/CRYPTO")
repo = root / ".claude/worktrees/wf_9d669769-6a3-9"
base = root / ".cache/p6-full-closure/account-custody-v1/core-startup-recovery"
ready_path = base / "source-repair/actual-fixture4-repair/declarative-ready.json"
ready = json.loads(ready_path.read_text(encoding="utf-8"))
assert ready["state"] == "FROZEN_STATIC_READY_NATIVE_AND_COMMIT_PENDING"
assert all(item["exit"] == 0 for item in ready["static"].values())
for name, item in ready["files"].items():
    assert hashlib.sha256((repo / name).read_bytes()).hexdigest() == item["after"]
for name, pin in {
    "src/trader/sys/service/brain.py": "e5512412e47972bb5a9a3e8ebb2958fd7a35599106478ec54a31ed34c9de49ea",
    "src/trader/sys/service/brain_account_context.py": "68907dc10cc0cb15b8bb17aa86c5d989dccd4a06cc8d4b5611cf74b04b3d5497",
}.items():
    assert hashlib.sha256((repo / name).read_bytes()).hexdigest() == pin
proposal = json.loads((base / "source-repair/oldfactory-fixture-proposal-v1/PROPOSAL.json").read_text(encoding="utf-8"))
arm_selectors = [f'{row["path"]}::{item["name"]}' for row in proposal["files"] for item in row["changed_functions"]]
prior = json.loads((base / "temporary-collision/nonce-source-repair/ready-static.json").read_text(encoding="utf-8"))["selectors"]["old_affected_factory_nodeids"]
x86_selectors = list(dict.fromkeys(item.split("[", 1)[0] for item in prior))
assert len(arm_selectors) == 8 and len(x86_selectors) == 11
selectors = {
    "ARM_failed17_plus_new_fixture_dependency3": {"cases": 20, "selectors": arm_selectors},
    "x86_affected_old25_first": {"cases": 25, "selectors": x86_selectors},
    "why_three_more": "True/reader/publisher now acquire new explicit fixture dependency; current input changed, not unchanged GREEN replay",
    "no_ARM_replay": "Five already-profiled cases unchanged and passed934; newIR15seven/TEMPone passed934; directNoReplaceone priorpassed",
}
(base / "source-repair/actual-fixture4-repair/first-selectors.json").write_text(json.dumps(selectors, indent=2) + "\n", encoding="utf-8", newline="\n")
path = repo / "docs/HANDOFF.md"
original = path.read_bytes()
lines = original.decode("utf-8").splitlines()
replacements = {
    "- **P6 integrated startup CURRENT CLAIM":
    "- **P6 integrated startup CURRENT CLAIM (ROOT01a187fc / win-naji):** Whole6 OPEN then7then8; PR48draft/unready/noauto-merge/no maincode acceptance. "
    "CoreSOURCE2e551/68907 committed93409/2017/ZIP18f1703c: actualjournal/Add/Signin/mintSID proof revokes only ownedLOGIN before Admin/server; unknownfiles untouched, nonce128bit private temp/no fallback. "
    "ActualARM strictarch5PASS00409737 +IR15seven/TEMPone=8PASS5fd796d8/cleanuptrue; externalall2017+ZIP/2016expectedpack identity independentlyqualifiedeb4c5fee, SAMEreviewa5a70dc3 TEMPfindingclosedbounded/IR15integrationOPEN. "
    "Actualx86arch5PASS0487f412/imageb04/Py3.14.8/sourceheld; x86failed8RUNNING oncommitted934. "
    "ActualARMold93422=17FAIL5PASS71597bcd preservedRED/noskip/sourceheld. Fourtestfixture repair adopted THIScommit:8explicitusefixtures marks+3fixturealiasimports, originalsignatures/params/decorators/bodies/assertions wholeAST held afterremovingonlynewmarks/imports. "
    "Ruff/format/mypy4GREEN/declarative-ready; original14lintRED and verifierlastargassumptionfailure preserved, no lint/productwaiver. NEXT freshcommittedfreeze, ARMfailed17+newfixturedependency3=20 only(retain5), x86affectedold25first; no ARM8/NoReplace replay. "
    "PARALLELhelperworker SOURCE3supervisor/supervisor_image/brain_spawn_helper+NEWtest_brain_helper_barrier ONLY perclaimdb4/preflight9708 Brain854cAMEND6/SIfef0SI6A/Linux3991AMEND6: actualprivateFD4+marker/EOF/currentlivehelpergeneration gatesattestd/runners, invalidation+boundedreap/SSHindependent; oldFD3/defaultCore/VPS/authority/budgets held. "
    "Newactualcallgraph gap: IMAGE BRAIN_STATE root0 but kernel934serve requires1001. CLAIMcausalNEWtest usingoriginalKernelAPI/currentguardbeforeanyrepair; rootguard expansion NOTreleased untilactualfailure. No calleruid/flag trust/defaultCoreRootstate bypass. "
    "CLOCKRoot3e282 positiveHELD/negative2PASSb557 remainsRED/exactcauseUNKNOWN; diagnosticprepared919b onlyfailedpeer/closed__context__/samecaps/no productionpatch. PureZIPclean2017 created; extra-logsource proofRED2a916 retained. "
    "RetainedIR14e282B16PASSa126/reviewclosed; oldSBoxfixtureB25PASS9920; ARM28f B29qualified417a/originalwrapperheadunknownUNQUAL preserved/retained395+fresh29 separatebasis; actual25imagecontextDATA976 held. "
    "PublishedmainPR41/52 integrated39d/exactgrantVENunion/arch45PASS249a retained. Remaining full6: IR15affectedproof/finalbatch, helperbarrier, HUMANselectioncaller, approvedbaseline/SI9confirmedpublisher+DBseq, actualRoot/Core1001/1120/crosscontainerRO/P0/target/currentwheel/offlinepayload/image/fullgates/mutations/verifiedmerge/release/deploy. "
    "Claude85437152 owns5/linux_gate.py; Kimiusage-stopped/no messages. Latestmanualsync92663LOCK_BUSY respected; latestsuccessful46944/up4042/conflicts0/refused18443deletions respected/no override/deploy. Canonicalcoordination/cache/sharedmemory only; currentworkerSource3WIP excludedfromsource934/newtest4 freezes.",
    "| P6 IR15 actual Core startup orphan recovery |":
    "| P6 IR15 actual Core startup orphan recovery | ROOT01a187fc / win-naji | SOURCE2e551/68907 committed934, ARMsevenPASS within8PASS5fd7 and x86arch5PASS0487; baseline7FAILb08f retained. SAMEreviewa5a sourceaccepted/causequalified but integrationOPEN pendingoldfactoryproof. Actualold22=17FAIL5PASS7159; fixture4 THIScommit/staticGREEN8usefixtures+3imports/alloriginalASTheld. NEXT ARM20 failed17+newinput3 and x86old25first; prior5 unchangedARMretained. No auto-login/CLIcleanup/nativeRoot/Core1001/P0/fullphase claim. |",
    "| P6 Core private temporary collision |":
    "| P6 Core private temporary collision | ROOT01a187fc / win-naji | SOURCE68907 nonce-only128bit/no unknownfileaccess, ARMfailedTEMP1PASS within8PASS5fd7; SAMEreviewa5a boundedfindingCLOSED. Originaldd7 B1FAIL1PASS35f0 retained, directnativeNoReplace1 successreused/no replay; DATA/notactualPIDreuse. X86failed8 stillRUNNING. Whole6 OPEN. |",
    "| P6 affected Core factory custody fixtures |":
    "| P6 affected Core factory custody fixtures | ROOT01a187fc / win-naji; test4 ONLY | ActualARM934old22=17FAIL5PASS71597bcd/sourceheld/noskip/cleanuptrue, preservedRED. THIScommit8explicitusefixtures+3aliasimports; originalsignatures/bodies/assertions/parameterdecorators held wholeAST. Ruff/format/mypy4GREEN; proposal14RuffRED+verifierassumptionRED preserved/no waiver. NEXT ARM20=17repaired+3newfixturedependency(True/reader/publisher); previous5 unchanged retained; x86old25first. No production/MF/authority change. |",
    "| P6 native target frozen validation |":
    "| P6 native target frozen validation | ROOT01a187fc / win-naji | ActualARM934/2017/ZIP18f arch5PASS00409737+changed8PASS5fd796d8/strictGREEN/cleanuptrue/externalallsource+ZIP/pack basis independentlyqualifiedeb4c5fee. Old22=17FAIL5PASS71597bcd; test4 repairedTHIScommit/staticGREEN, NEXT freshfreeze/ARM20only. Prior28f failed29PASS35dc independentlyqualified417a, original553fUNQUAL/headunknownunchanged; first395PASS29FAIL2aa61 retainedRED/separatebasisunion/notfresh424. Validationcopy934currentlyclean, preserveofficialresultscanonically beforeFF. No Root/Core1001/P0/fullphase acceptance. |",
}
for prefix, value in replacements.items():
    indexes = [i for i, line in enumerate(lines) if line.startswith(prefix)]
    assert len(indexes) == 1, prefix
    lines[indexes[0]] = value
at = next(i for i, line in enumerate(lines) if line.startswith("| P6 IMAGE helper generation readiness barrier |"))
lines[at] += " Newroot-statecallgraphgap recorded: NEWcausaltestoriginalAPI/guard first; productionrootstateguardrepair notyetreleased, no broadrootstate/flag waiver."
at = next(i for i, line in enumerate(lines) if line.startswith("- 2026-10-30 (ROOT الحالي):"))
lines[at] = (
    "- 2026-10-30 (ROOT الحالي): نجحت شواهد الإصلاح الثمانية على الراوتر والمعمارية٥علىالراوتر و٥علىLinuxاللابتوب. "
    "حُفظت نتيجة١٧إخفاقًا و٥نجاحات في الشواهد القديمة؛ أُصلحت تهيئتها فقط ونجحت فحوص المصدر الأربعة، "
    "مع بقاء التواقيع والتوكيدات والبيانات الأصلية. يأتي فحص٢٠حالة متأثرة. "
    "ربط جاهزية المساعد يجري بالتوازي؛ صلاحياتRoot المطلوبة والقبول الكامل والإصدار والنشر باقية، والسادسة مفتوحة."
)
assert path.read_bytes() == original
path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
paths = list(ready["files"])
for args in (
    ["git", "add", *paths, "docs/HANDOFF.md"],
    ["git", "commit", "-m", "test(p6): request real account custody before existing factory controls"],
    ["git", "push", "origin", "claude/p6-attestd-runkinds"],
):
    subprocess.run(args, cwd=repo, check=True)
head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repo, text=True).strip()
print(json.dumps({"head": head, "ready_sha256": hashlib.sha256(ready_path.read_bytes()).hexdigest(),
                  "testfiles": ready["files"], "selectors": selectors}))
