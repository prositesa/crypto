from pathlib import Path
import hashlib
import json
import subprocess

root = Path("C:/Users/NSDAA/CRYPTO")
repo = root / ".claude/worktrees/wf_9d669769-6a3-9"
base = root / ".cache/p6-full-closure/account-custody-v1"
ready = base / "cleanup-test-first/READY.json"
assert hashlib.sha256(ready.read_bytes()).hexdigest() == "870ee1e7b8e3e32f7272a66fd0c442458c581c2a4e3fb94cbeaf4f26e9664dad"
test = "tests/unit/brain/test_account_context_cleanup.py"
assert hashlib.sha256((repo / test).read_bytes()).hexdigest() == "898a64df84519cdd4312f8c139adbccd5353da1c8d35327b61f60af1f938cbe9"
frozen = base / "clock-root-native-first"
clock = json.loads((frozen / "P6-CLOCK-ROOT-FIRST-5e1-result.json").read_text(encoding="utf-8"))
failed = json.loads((frozen / "P6-ACCOUNT-CLEANUP-BASELINE-5e1-result.json").read_text(encoding="utf-8"))
assert clock["qualified"] and clock["summary"]["steps"]["pytest-B"]["report"]["outcomes"] == {"passed": 62}
assert clock["log_sha256"] == "653ee4679da4ec5f57e0802aec78e2b99a94a217858b41870ee9773c19dfb7d6"
assert failed["exit"] == 1 and not failed["qualified"] and failed["log_sha256"] == "bb6e69c3201c7c5b81beb3dc3e2235ee99bbdb9b74ef011b475824478e468c87"
assert hashlib.sha256((repo / "src/trader/agent/brain/runtime.py").read_bytes()).hexdigest() == "ae99c29801a90cb406f018d605b818f127cdae08f447760791f3c4a140f96469"
(base / "cleanup-test-first/first-failure-disposition.json").write_text(json.dumps({
    "head": failed["head"], "raw": failed["log_sha256"], "RED_preserved": True, "qualified_causal_proof": False,
    "cause": "invalid fixture A account_id a*64 failed native SignInStart validation before retirement scenario; not production failure or IR14 proof",
    "repair": "ONLY real account_id_of import +GENESIS_HASH import +A fixtureconstant; all function/class/scenario/assertion AST exact",
    "corrected_test": "898a64df84519cdd4312f8c139adbccd5353da1c8d35327b61f60af1f938cbe9",
    "next": "rerun only previously unreached selector; do not replay qualified newCLOCK62",
}, indent=2) + "\n", encoding="utf-8", newline="\n")
(base / "production-safebox-test-ownership.json").write_text(json.dumps({
    "owner": "ROOT source / signedworker TEST ONLY / win-naji",
    "ROOT_source": "src/trader_safebox/attestd/runtime.py",
    "worker_write_only": "tests/safebox/attestd/test_production_inputs.py",
    "scope": "Actual _production_composition constructs one protected-budget HelperClient, real SboxClient shared Charter/Attest, actual AccountBindings identity=helper on same ownedClock/profiles. Default run after release_identity, HelperExecution accounts wired, no guessed defaults/dummyports; resource failures/stop close identity anchors and listener. Test real owner types/sameclock/budget refusal/teardown; synthetic release/metadata fixtures explicitly not nativeUID1120/RO/P0 or approval proof.",
    "old_tests_readonly": True, "native": "UNRUN",
}, indent=2) + "\n", encoding="utf-8", newline="\n")
path = repo / "docs/HANDOFF.md"
original = path.read_bytes()
lines = original.decode("utf-8").splitlines()
i = next(i for i, line in enumerate(lines) if line.startswith("- **P6 integrated startup CURRENT CLAIM"))
lines[i] += " ActualRootCLOCKnewB62PASS653ee467/source5e1/1959/ZIP7b874 sourceZIPimageheld. CleanupbaselineBB6eRED was invalid A fixture a*64 rejectedbySignInStart BEFOREretirement; UNQUALIFIEDprecondition, noIR14/sourcefix. FixtureONLYnativeaccount_id_of(A,GENESIS_HASH) correction898a64df/static870ee1, allscenario/function/assertionASTheld; rerunpreviouslyunreachedone only. Runtimeae99stillheld. ROOTdefaultSBoxruntimefactory WIP createsactualbudget/helper/SboxClient+AccountBindings/sameClock andpassesaccounts+closesidentitycache; signedworkernewtest_production_inputs.py TESTONLYclaim; nofactoryacceptanceuntilqualification."
i = next(i for i, line in enumerate(lines) if line.startswith("| P6 cross-provider context cleanup |"))
lines[i] = "| P6 cross-provider context cleanup | ROOT01a187fc / reviewer-testauthor / win-naji | First5e1/1959/ZIP7b874 B1FAILbb6e preservedUNQUALIFIED: A fixture a*64 invalidnativeaccountID, targetretirepathunreached. ONLYAconst+realaccount_id_of/GENESISimports corrected898a/static870e; wholefunction/class/assertions unchanged. Runtimeae99READONLY; nextonlyunreached1baseline, noIR14proofyet. |"
row = "| P6 SAFEBOX actual input production wiring | ROOT01a187fc source runtime.py; signedworker test1 / win-naji | CLAIM production-safebox-test-ownership.json: actualprotectedbudgets/HelperClient/SboxClient+AccountBindings identity=helper, oneClock/profiles afterreleaseidentity, HelperExecutionaccountport; close_identity onfailure/shutdown. Newtest_production_inputs.py TESTONLY; nofakeCharter/account/namespace/READY. RootsourceWIP/static/nativepending, actualapprovedstate/Rootpeer/RO/P0debtOPEN. |"
assert not any(line.startswith("| P6 SAFEBOX actual input production wiring |") for line in lines)
i = next(i for i, line in enumerate(lines) if line.startswith("| Phase 6 full closure ("))
lines.insert(i + 1, row)
i = next(i for i, line in enumerate(lines) if line.startswith("- 2026-10-30 (ROOT الحالي):"))
lines[i] = "- 2026-10-30 (ROOT الحالي): نجحت62حالةCLOCKجديدة. شاهد إلغاءالمزودالثانيأخفق بسببمعرّفاختباريغيرمطابققبلوصوله للحالة؛ أُصلحت بياناتهفقطوسيُعاد وحده. الربط الإنتاجي الفعلي ودفعة المصانع مستمران، والسادسة كاملة مفتوحة."
assert path.read_bytes() == original
path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
for command in (["git", "add", test, "docs/HANDOFF.md"], ["git", "commit", "-m", "test(p6): use the native account identifier in cleanup control"], ["git", "push", "origin", "claude/p6-attestd-runkinds"]):
    subprocess.run(command, cwd=repo, check=True)
print(subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repo, encoding="utf-8").strip(), flush=True)
