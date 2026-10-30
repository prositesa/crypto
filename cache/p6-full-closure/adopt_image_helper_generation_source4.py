from pathlib import Path
import hashlib
import json
import subprocess

root = Path("C:/Users/NSDAA/CRYPTO")
repo = root / ".claude/worktrees/wf_9d669769-6a3-9"
base = root / ".cache/p6-full-closure/installed-projection-v1/helper-generation-source-v1"
ready_path = base / "READY.json"
assert hashlib.sha256(ready_path.read_bytes()).hexdigest() == "528bf3fb0dc069a9933e4c44f3b4986525d70a691896f7669196db3f01bf2915"
ready = json.loads(ready_path.read_text(encoding="utf-8"))
assert ready["status"] == "SOURCE4_FROZEN_STATIC_READY_NATIVE_UNRUN_NOT_PHASE_ACCEPTANCE"
for name, pin in ready["source_pins"].items():
    assert hashlib.sha256((repo / name).read_bytes()).hexdigest() == pin, name
selector_path = base / "source-proof-selectors.json"
assert hashlib.sha256(selector_path.read_bytes()).hexdigest() == "2cf6ac6220b4f1b9af6b7fa999945dbc3a5e584faffa0870b473d9bf9da81fb0"
assert all(value in ("PASS", "EXACT") for value in ready["static"].values())
assert ready["new_tests"]["literal_cases"] == 52
mf = (repo / "src/trader_safebox/data/MANIFEST.toml").read_text(encoding="utf-8")
assert all(name not in mf for name in ready["source_pins"])
path = repo / "docs/HANDOFF.md"
original = path.read_bytes()
lines = original.decode("utf-8").splitlines()
at = next(i for i, line in enumerate(lines) if line.startswith("- **P6 integrated startup CURRENT CLAIM"))
lines[at] += (
    " SOURCE4ADOPTEDTHIScommit/staticREADY528bf3fb: kernel788a29f5/image110af082/helper8d14ef14/"
    "test5271f5b5, KERNEL_SHA exact788a; Ruff/format/mypy4/ASTGREEN/sourcebeforeafterheld. "
    "ActualFD4privateFIFO Rootwriter marker+EOF afterstartup+sweep+protectedlisten beforeworkerfork; "
    "parentlivepidfd/ownedgeneration/protectedendpoint gatesattestd/runners, lossinvalidates+boundedreaps "
    "beforefreshhelper; Nonebudgetholdsallbrainroles/SSHindependent. "
    "IR16narrowexactBrainRoot0graph/nativeSafeDirectory repaired(no free-name/uidflag/globalRootacceptance), "
    "ordinaryCore/VPS1001 held; typedprotectedsetuprefusal->exactSSH-only/no defaults, bugspropagate. "
    "Root4sixauthored3386functionsASTheld; allotherhelperUID/caps/clock/protocol/cleanupASTheldexceptdeclaredlifecycle3. "
    "NEW26functions52ordinarycases firstnativeUNRUN; fourRootRequiredordinarybranchesnotRootproof. "
    "Rootclosednative4state+2actualhelperstartuprequired; originalcausalRoot2FAIL2denyPASS1ebf/d251/7d1 preserved. "
    "Oldtests/MF/grants/budgets/core/privateSBoxunchanged; MFnoSource4rows. "
    "Knownoldinputs argv/__new__/composer lackingload/error+SSHonlyrequireactualREDthenROOTclaimno productionwaiver. "
    "NEXT freezecommittedSOURCE4, affectedimageidentity/architecture first thenNEW52/actualRoot6/"
    "affectedoldcohorts37544map exactAST onfrozen. Sameintegratedreview/fullgates/target/P0/artifactrefresh/"
    "verifiedmerge/release/deploy remainOPEN."
)
at = next(i for i, line in enumerate(lines) if line.startswith("| P6 IMAGE helper generation readiness barrier |"))
lines[at] = (
    "| P6 IMAGE helper generation readiness barrier | ROOT01a187fc / helperworker / win-naji; SAMEPR48 | "
    "SOURCE4ADOPTEDTHIScommit staticREADY528bf3fb: kernel788a/image110a/helper8d14/newtest5271(26functions52cases). "
    "Ruff/format/mypy4/ASTGREEN/KERNEL_SHA788a; actualownedFD4markerEOF afterstartup+sweep+protectedlisten, "
    "livepidfd/currentChild+endpoint beforeconsumers; invalidate+boundedreap beforehelperrestart, Nonebudgetholdsbrain/"
    "SSHresponsive. IR16exactBrainRoot0state/nativeDirrepair, Core/VPS1001+malformedgraphdenials retained; "
    "Root4originalsixASTheld, closedactualRoot6 stillUNRUN. OriginalRootstate2FAIL2denyPASS1ebf/d251/"
    "7d1+originalwrapperUNQUAL retained. NEXT firstimageidentity/new52/Root6+affectedold ASTscopes, "
    "actualoldinputfailuresbeforefixtureclaim; no oldtest/MF/grant/budget/sourceCoreSBox edits. "
    "Review/wholegates/target/P0/artifacts/merge/release/deploy OPEN; no fullphaseacceptance. |"
)
at = next(i for i, line in enumerate(lines) if line.startswith("- 2026-10-30 (ROOT الحالي):"))
lines[at] = (
    "- 2026-10-30 (ROOT الحالي): اكتمل إصلاح الاستعادة والتعارض وفحوصه ومراجعته ضمن نطاقه. "
    "حُفظ الآن ربط جاهزية جيل المساعد وإصلاح حيازة حالةBrainالمقيد؛ فحوص المصدر ناجحة، "
    "وأضيفت٥٢حالة وضوابطRootفعلية يلزم تشغيلها. جميع أدلة الإخفاق الأصلية محفوظة. "
    "السادسة كاملة والقبول والإصدار والنشر ما زالت مفتوحة."
)
assert path.read_bytes() == original
path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
for args in (
    ["git", "add", *ready["source_pins"], "docs/HANDOFF.md"],
    ["git", "commit", "-m", "feat(p6): gate brain consumers on actual owned helper generation readiness"],
    ["git", "push", "origin", "claude/p6-attestd-runkinds"],
):
    subprocess.run(args, cwd=repo, check=True)
head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repo, text=True).strip()
(base / "adopted-source4.json").write_text(json.dumps({
    "head": head, "source_pins": ready["source_pins"], "ready_sha256": hashlib.sha256(ready_path.read_bytes()).hexdigest(),
    "native": "UNRUN", "phase6": "OPEN",
}, indent=2) + "\n", encoding="utf-8", newline="\n")
print(json.dumps({"head": head, "source4": ready["source_pins"], "native": "UNRUN"}))
