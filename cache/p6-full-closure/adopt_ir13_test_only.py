from pathlib import Path
import ast
import hashlib
import json
import subprocess

root = Path("C:/Users/NSDAA/CRYPTO")
repo = root / ".claude/worktrees/wf_9d669769-6a3-9"
base = root / ".cache/p6-full-closure/installed-projection-v1/router-clock-domain/ir13-guard"
ready = json.loads((base / "READY.json").read_text(encoding="utf-8"))
assert hashlib.sha256((base / "READY.json").read_bytes()).hexdigest() == "c75c4fc35fb8eecb705ba7b0d9543fe30f47dfa408f812a5d842296d21bff497"
test = repo / ready["test_path"]
assert hashlib.sha256(test.read_bytes()).hexdigest() == ready["test_sha256"]
for name, pin in ready["source_pins"].items():
    assert hashlib.sha256((repo / name).read_bytes()).hexdigest() == pin, name
tree = ast.parse(test.read_text(encoding="utf-8"))
assert sum(isinstance(node, ast.FunctionDef) and node.name == ready["selectors"][0].split("::")[1] for node in tree.body) == 1
assert not any(isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in {"skip", "xfail", "parametrize"} for node in ast.walk(tree))
amendment = {
    "contract": "8dc7c634572614a30df57350c22d0a30dd18e85c4bd0e0900619b191f793f9b4",
    "closed_list_unchanged": "17 CALL fields and exactly12 LOGIN fields; dispatch word13 was counting error, no missing field.",
    "LOGIN_staging": "Actual Core signin_start constructs only session_id/account_id and has no pre-R7 expiry; never invent an existing Core LOGIN deadline. Login context is its own finite300000ms engineering staging grant; narrow by any genuine supplied deadline. It never defines/extends CLI/R7 execution/session TTL. CALL still min(actual invocation deadline, issued+300000ms).",
    "mint_provenance": "Root captures journal.tip immediately before pure _action_target, actual same event loop before append. Optional publisher mint_tip argument must identify verifiedprefix with only journal-owned rollover records before actual signin-admin entry; exact deterministic session derivation. Not a public schema field or approval boolean.",
    "retirement": "Exact provider/Core-session retirement at cancel/terminal/sessionloss/close; failure latches admissionHELD but must not suppress actual cancel/transport cleanup. No fake successful admin reply."
}
(root / ".cache/p6-full-closure/account-custody-v1/amendment-login-staging.json").write_text(json.dumps(amendment, indent=2) + "\n", encoding="utf-8", newline="\n")
path = repo / "docs/HANDOFF.md"
original = path.read_bytes()
lines = original.decode("utf-8").splitlines()
i = next(i for i, line in enumerate(lines) if line.startswith("- **P6 integrated startup CURRENT CLAIM"))
lines[i] += " IR13TESTONLYnowadopted34ea79a7/staticc75c4fc3, actualchildguard0/077/core0 +root0511/EACCES preconditionsbeforepositiveoracle, initialnativebaselineUNRUN. Allproductionclock2/guard/main and915oldtestfiles held. AccountABIclarification: exactLOGIN12fields; own300000ms staginggrant is not pre-existingCoreLOGINexpiry/CLIexecutionTTL; CALLactualdeadline stillmandatory; journalrollover mint-tip verified rather than falseprev-only derivation."
i = next(i for i, line in enumerate(lines) if line.startswith("| P6 IR13 guarded Core clock |"))
lines[i] = "| P6 IR13 guarded Core clock | ROOT01a187fc / signedworker / win-naji | OPEN. Test-only34ea79a7/c75c4fc3 adopted, realnonrootchild actualguard +dumpable0/077/core0 androot0511/EACCES oracle. Allproduction571251ee/caa55229/guard/main and915oldtests byteexact. Initialnativebaseline next; no source repair before causalRED. Same-review889cd9b3 IR13MAJOR OPEN; no Core/ARM/P0 acceptance. |"
i = next(i for i, line in enumerate(lines) if line.startswith("- 2026-10-30 (ROOT الحالي):"))
lines[i] = "- 2026-10-30 (ROOT الحالي): شاهد حمايةCoreجاهز ومفحوص مصدرًا؛ فحصه السببي هو التالي قبل الإصلاح. نجاحات50و143والمعمارية محفوظة، والراوتر مشغول بفحص5. فريقان يربطان سياق الحسابات وHOMEالمنفصل ضمن6بملفات منفصلة؛ السادسة كاملة مفتوحة."
assert path.read_bytes() == original
path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
for command in (["git", "add", ready["test_path"], "docs/HANDOFF.md"], ["git", "commit", "-m", "test(p6): prove actual guarded Core clock measurement remains usable"], ["git", "push", "origin", "claude/p6-attestd-runkinds"]):
    subprocess.run(command, cwd=repo, check=True)
head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repo, encoding="utf-8").strip()
print(head, flush=True)
