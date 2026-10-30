from pathlib import Path
import ast
import hashlib
import json
import subprocess

root = Path("C:/Users/NSDAA/CRYPTO")
repo = root / ".claude/worktrees/wf_9d669769-6a3-9"
base = root / ".cache/p6-full-closure/account-custody-v1"
path = base / "cleanup-test-first/READY.json"
assert hashlib.sha256(path.read_bytes()).hexdigest() == "7af8755341f0b6223d51c11a9a06ecb215a60846bc7cf5e3e18136824f629512"
test = "tests/unit/brain/test_account_context_cleanup.py"
assert hashlib.sha256((repo / test).read_bytes()).hexdigest() == "4e61bcc7b5184792433f03e2694b8d1f32f19d920c4cd06051d024074fa75f88"
assert hashlib.sha256((repo / "src/trader/agent/brain/runtime.py").read_bytes()).hexdigest() == "ae99c29801a90cb406f018d605b818f127cdae08f447760791f3c4a140f96469"
tree = ast.parse((repo / test).read_text(encoding="utf-8"))
assert sum(isinstance(node, ast.FunctionDef) and node.name == "test_existing_provider_cleanup_survives_another_provider_retirement_debt" for node in tree.body) == 1
owner = base / "production-wiring-ownership.json"
before = owner.read_bytes()
(base / "production-wiring-before-daemon-preflight.json").write_bytes(before)
claim = json.loads(before)
claim["IMAGE_factory_helperworker"] = ["deploy/router/brain_root_policy.py", "deploy/router/brain_spawn_helper.py", "tests/unit/deploy/test_brain_account_composition.py"]
claim["daemon_preflight_correction"] = "brain_startup.observe is VERSION producer, not daemon. Keep it unchanged. Real daemon is brain_spawn_helper._main; ONLY that caller and required factory Protocol/type additions released now. Existing CLOCK dispatcher/cleanup/worker code held. RootPolicy.production_from_paths supplies actual ClockProbe/same-loadedHome adapter. No inventory dependency expansion."
owner.write_text(json.dumps(claim, indent=2) + "\n", encoding="utf-8", newline="\n")
path = repo / "docs/HANDOFF.md"
original = path.read_bytes()
lines = original.decode("utf-8").splitlines()
i = next(i for i, line in enumerate(lines) if line.startswith("- **P6 integrated startup CURRENT CLAIM"))
lines[i] += " CleanupTESTONLY4e61bcc7/static7af87553 nowadopted nativebaselineUNRUN, Runtimeae99unchanged. IMAGEpreflightCORRECTION: brain_startup.observe is VERSIONonly, staysreadonly; truehelperdaemon brain_spawn_helper._main mustuseproduction_from_paths. Helperworker lease corrected toRootpolicy+helper_main+newcompositiontest; priorwrongpathclaimhistoricalcache preserved, no erroneousstartupedit applied."
i = next(i for i, line in enumerate(lines) if line.startswith("| P6 IMAGE actual account production wiring |"))
lines[i] = "| P6 IMAGE actual account production wiring | ROOT01a187fc / helperworker / win-naji | CORRECTED CLAIM aftersourcepreflight: Rootpolicy.production_from_paths actualClockProbe+same-loadedHome adapter andbrain_spawn_helper._main actualdaemoncaller; NEWtest_brain_account_composition.py. brain_startup.observe/inventory VERSIONpaths stayREADONLY unchanged. OtherCLOCK dispatcher/cleanup/worker AST held. Source/static/native pending; RootDocker/context/mountglueOPEN. |"
i = next(i for i, line in enumerate(lines) if line.startswith("| P6 cross-provider context cleanup |"))
lines[i] = "| P6 cross-provider context cleanup | ROOT01a187fc / reviewer-testauthor / win-naji | TESTONLY4e61bcc7/static7af87553 adopted: realtwo-providerDATA-runtime/channel, A retirementfailsandlatchesadmission, B alreadyWAITING_USER mustlookup/cancel/emitCANCEL whilecode/start/foreignstillrefuse. InitialnativebaselineUNRUN; runtimeae99READONLYuntilcausalRED, no flagmock/debtclear. Testauthor notself-approvingindependentreview. |"
i = next(i for i, line in enumerate(lines) if line.startswith("- 2026-10-30 (ROOT الحالي):"))
lines[i] += " شاهد إلغاءالمزودالثانيجاهز للفحص، وصُحح مسار الربط إلى مدخلخدمةhelperالفعلي قبل التنفيذ."
assert path.read_bytes() == original
path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
for command in (["git", "add", test, "docs/HANDOFF.md"], ["git", "commit", "-m", "test(p6): preserve cleanup when another provider retirement fails"], ["git", "push", "origin", "claude/p6-attestd-runkinds"]):
    subprocess.run(command, cwd=repo, check=True)
print(subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repo, encoding="utf-8").strip(), flush=True)
