from pathlib import Path
import ast
import copy
import hashlib
import json
import subprocess

root = Path("C:/Users/NSDAA/CRYPTO")
repo = root / ".claude/worktrees/wf_9d669769-6a3-9"
base = root / ".cache/p6-full-closure/account-custody-v1/cleanup-test-first"
relative = "src/trader/agent/brain/runtime.py"
before = subprocess.check_output(["git", "show", "HEAD:" + relative], cwd=repo)
current = (repo / relative).read_bytes()
assert hashlib.sha256(before).hexdigest() == "ae99c29801a90cb406f018d605b818f127cdae08f447760791f3c4a140f96469"
test = "tests/unit/brain/test_account_context_cleanup.py"
assert hashlib.sha256((repo / test).read_bytes()).hexdigest() == "898a64df84519cdd4312f8c139adbccd5353da1c8d35327b61f60af1f938cbe9"
old_tree, new_tree = ast.parse(before.decode("utf-8")), ast.parse(current.decode("utf-8"))
old_class = next(n for n in old_tree.body if isinstance(n, ast.ClassDef) and n.name == "BrainRuntime")
new_class = next(n for n in new_tree.body if isinstance(n, ast.ClassDef) and n.name == "BrainRuntime")
changed = ["_open_signin", "signin_account", "signin_cancel"]
old_methods = {n.name: n for n in old_class.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
new_methods = {n.name: n for n in new_class.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
assert old_methods.keys() == new_methods.keys()
for name in changed:
    assert ast.dump(old_methods[name]) != ast.dump(new_methods[name])
    index = new_class.body.index(new_methods[name])
    new_class.body[index] = copy.deepcopy(old_methods[name])
assert ast.dump(old_tree) == ast.dump(new_tree), "Unexpected change outside the three leased methods"
expected = before.decode("utf-8").replace(
    "def _open_signin(self, provider: ProviderId, session_id: str) -> _SignIn:",
    "def _open_signin(\n        self, provider: ProviderId, session_id: str, *, cleanup: bool = False\n    ) -> _SignIn:",
).replace("            not self.available\n            or view is None", "            self._closed\n            or (not cleanup and not self.available)\n            or view is None").replace(
    "return self._open_signin(provider, session_id).account_id", "return self._open_signin(provider, session_id, cleanup=True).account_id"
).replace("    def signin_cancel(self, provider: ProviderId, session_id: str) -> None:\n        view = self._open_signin(provider, session_id)", "    def signin_cancel(self, provider: ProviderId, session_id: str) -> None:\n        view = self._open_signin(provider, session_id, cleanup=True)")
assert ast.dump(ast.parse(expected)) == ast.dump(ast.parse(current.decode("utf-8")))
python = root / ".venv/Scripts/python.exe"
checks = [
    [str(python), "-I", "-m", "ruff", "check", "--no-cache", relative],
    [str(python), "-I", "-m", "ruff", "format", "--check", relative],
    [str(python), "-I", "-m", "mypy", "--strict", relative],
]
for i, command in enumerate(checks):
    result = subprocess.run(command, cwd=repo, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    (base / f"repair-static-{i}.log").write_bytes(result.stdout)
    print(result.stdout.decode("utf-8", "replace"), flush=True)
    assert result.returncode == 0, command
receipt = {
    "state": "SOURCE_STATIC_ONLY_NATIVE_REPAIR_UNRUN_WHOLE6_OPEN",
    "owner": "ROOT01a187fc / win-naji",
    "before": hashlib.sha256(before).hexdigest(), "after": hashlib.sha256(current).hexdigest(),
    "only_methods": changed, "all_other_module_ast_held": True,
    "only_internal_cleanup_bypass": True, "closed_provider_current_runner_session_state_checks_held": True,
    "admission_and_retirement_debt_never_cleared": True, "test_byte_exact": test,
    "causal_red": "03346bc0e2f580446cbeb8810f043163c219937eec28cbfcb50b6fe3d79f7232",
    "earlier_fixture_failure": "BB6e remains UNQUALIFIED; not causal proof",
    "native": "UNRUN",
}
(base / "repair-source-static.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8", newline="\n")
path = repo / "docs/HANDOFF.md"
original = path.read_bytes()
lines = original.decode("utf-8").splitlines()
i = next(i for i, line in enumerate(lines) if line.startswith("- **P6 integrated startup CURRENT CLAIM"))
lines[i] += " Cleanup runtime3repair SOURCE/staticGREEN: _open_signin internalcleanupTrue only signin_account/signin_cancel; !closed/exactcurrentrunner/provider/session/pendingstate held, newstart/code/invocation andretirementdebt unchanged. OriginalcausalRED03346held; test898abyteexact/nativefailed+affectedscopeUNRUN."
i = next(i for i, line in enumerate(lines) if line.startswith("| P6 cross-provider context cleanup |"))
lines[i] = "| P6 cross-provider context cleanup | ROOT01a187fc / win-naji | SOURCE runtime3-onlycleanup bypass; exactmoduleASTotherwiseheld/test898a byteexact/staticGREEN repair-source-static.json. !closed/provider/session/currentrunner/finalstate fences retained; no debtclear/admissionexpansion. Actualvalidbaseline84d B1FAIL03346 preservedcausalRED, BB6efixturefailureUNQUAL. NEXT frozenfailed1+affectedcancel/code/currentrunner checks; nativeUNRUN/whole6OPEN. |"
i = next(i for i, line in enumerate(lines) if line.startswith("- 2026-10-30 (ROOT الحالي):"))
lines[i] = "- 2026-10-30 (ROOT الحالي): أُصلح مسار إلغاء جلسة مزود آخر عند فشل تنظيف إذن، مع بقاء بدء الجلسات والأوامر الجديدة موقوفًا؛ فحوص المصدر ناجحة والشاهد الفاشل محفوظ، ويليه التحقق الأصلي المحدد. مصانع التشغيل وصورة الملفات قيد الدمج؛ السادسة كاملة مفتوحة."
assert path.read_bytes() == original
path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
for command in (
    ["git", "add", relative, "docs/HANDOFF.md"],
    ["git", "commit", "-m", "fix(brain): retain owned sign-in cleanup when new admission is held"],
    ["git", "push", "origin", "claude/p6-attestd-runkinds"],
):
    subprocess.run(command, cwd=repo, check=True)
