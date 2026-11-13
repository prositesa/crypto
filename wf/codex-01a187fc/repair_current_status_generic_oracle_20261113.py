"""Apply the separately claimed one-case companion to the newly connected router."""
from pathlib import Path
import ast
import hashlib
import json
import subprocess

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/p6-current-status-startup"
E = R / ".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/root-companion-generic-oracle-v1"
name = "tests/safebox/attestd/test_current_account_status_protocol.py"
p = W / name
old = p.read_bytes()
sha = lambda raw: hashlib.sha256(raw).hexdigest()
subprocess.run(["git", "merge-base", "--is-ancestor", "2986dd0252b3885c94a69b4a04f55c1689072253", "HEAD"], cwd=W, check=True)
tracked_claim = subprocess.check_output(["git", "show", "2986dd0252:docs/HANDOFF.md"], cwd=W).decode("utf-8")
assert "ROOT CLAIM BEFORE EDIT precise companionoldtest1 " + name in tracked_claim
assert not E.exists()
before = old.decode("utf-8")
after = before
old_name = "test_request_is_exact_no_sid_data_and_generic_execution_router_stays_unhooked"
new_name = "test_request_is_exact_no_sid_data_and_generic_router_dispatches_closed_v2"
changes = [
    ('"""Explicit local STATUS string-version2 DATA; original execution routing stays held."""',
     '"""Exact STATUS string-version2 DATA and closed family routing.\n\n'
     'Native operation custody and execution acceptance are separate.\n'
     '"""'),
    ("from trader_safebox.attestd.protocol import ProtocolError, decode_request",
     "from trader_safebox.attestd.protocol import decode_request"),
    ("def " + old_name + "() -> None:", "def " + new_name + "() -> None:"),
    ("    with pytest.raises(ProtocolError):\n        decode_request(raw)\n",
     "    decoded = decode_request(raw)\n"
     "    assert type(decoded) is status.AccountStatusRequestV2\n"
     "    assert decoded == value\n"),
]
for a, b in changes:
    assert after.count(a) == 1
    after = after.replace(a, b, 1)
old_tree, new_tree = ast.parse(before), ast.parse(after)
old_functions = {n.name: n for n in old_tree.body if isinstance(n, ast.FunctionDef)}
new_functions = {n.name: n for n in new_tree.body if isinstance(n, ast.FunctionDef)}
assert set(old_functions) - {old_name} == set(new_functions) - {new_name}
assert all(ast.dump(node, include_attributes=False) == ast.dump(new_functions[n], include_attributes=False)
           for n, node in old_functions.items() if n != old_name)
assert ast.dump(ast.Module(body=old_functions[old_name].body[:-1], type_ignores=[]), include_attributes=False) == ast.dump(
    ast.Module(body=new_functions[new_name].body[:-3], type_ignores=[]), include_attributes=False)
inverse = after
for a, b in reversed(changes):
    assert inverse.count(b) == 1
    inverse = inverse.replace(b, a, 1)
assert inverse.encode("utf-8") == old
counts = []
for node in new_tree.body:
    if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"):
        count = 1
        for d in node.decorator_list:
            if isinstance(d, ast.Call) and isinstance(d.func, ast.Attribute) and d.func.attr == "parametrize":
                keys = ast.literal_eval(d.args[0])
                keys = keys.split(",") if isinstance(keys, str) else keys
                assert all(k.strip() != "request" for k in keys)
                assert isinstance(d.args[1], (ast.List, ast.Tuple))
                count *= len(d.args[1].elts)
        counts.append((node.name, count))
assert sum(n for _, n in counts) == 44
E.mkdir()
(E / "BASELINE.py").write_bytes(old)
(E / "CLAIM.json").write_text(json.dumps({
    "before_source_commit": "2986dd0252b3885c94a69b4a04f55c1689072253",
    "effective_owner": "Same c70 STARTUP vertical separately proven companion, Root only",
    "path": name, "baseline_sha256": sha(old), "scope": "One generic-router observation plus name/prose/unused import",
    "unchanged": "All first-case prefix including strict V1 refusal; all other43 cases and all literal goldens",
    "no_runtime_failure_claim": True,
}, indent=2) + "\n", encoding="utf-8", newline="\n")
p.write_text(after, encoding="utf-8", newline="\n")
results = []
for i, args in enumerate([["check", "--no-cache", name], ["format", "--check", name]]):
    command = [str(R / ".venv/Scripts/ruff.exe"), *args]
    run = subprocess.run(command, cwd=W, capture_output=True)
    (E / f"static-{i}.stdout.log").write_bytes(run.stdout)
    (E / f"static-{i}.stderr.log").write_bytes(run.stderr)
    results.append({"command": command, "exit": run.returncode})
    if run.returncode:
        break
proof = {
    "path": name, "before_sha256": sha(old), "after_sha256": sha(p.read_bytes()),
    "whole_byte_inverse_exact": True, "other43_cases_AST_exact": True,
    "first_case_prior_statements_AST_exact": True, "literal_cases": 44,
    "old_selector": name + "::" + old_name, "new_selector": name + "::" + new_name,
    "static": results, "mypy": "UNRUN pending complete paired source", "runtime": "UNRUN",
    "scope": "SOURCE_COMPANION_ONLY_NO_AUTHORITY_OR_ACCEPTANCE",
}
(E / "SOURCE_PROOF.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8", newline="\n")
print(json.dumps(proof))
raise SystemExit(next((r["exit"] for r in results if r["exit"]), 0))
