"""Immutable canonical cache static/AST check only; never import product or run tests."""
import ast
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
RESUME = HERE.parent
EXPECTED = {
    "src/trader/admin/ctl/virtual_account.py": (HERE / "native.candidate.py", "e73c9158c32f878df85d04a89b5310a1dfc673600f2eca2ddef0bf70e82e79a5"),
    "tests/unit/ctl/test_paper_config_wiring.py": (HERE / "native-test.candidate.py", "954ca7d47947bfd6b0127d53aba4e494f8358964b0f14f07c08980bb7d4633ea"),
    "src/trader_domain/paper_config.py": (RESUME / "next-risk-projection-domain-v1/paper_config.candidate.py", "b6073b876d3545d6753a7982540554e6860f28e0410250ee41cd81f1e6708664"),
    "src/trader/risk/paper_config.py": (RESUME / "next-risk-projection-owner-v1/risk.candidate.py", "3e032f5b80d9d8744fb8f78d31b2b2a60270a2df8117160b7c274907e29684dd"),
    "tests/unit/risk/test_paper_config_source.py": (RESUME / "next-risk-projection-domain-v1/test_paper_config_source.candidate.py", "1748011bc6f45cb72601fa631dcf69a772e42b53a0a079150fc010e61ecd0b1c"),
}
sha = lambda b: hashlib.sha256(b).hexdigest()
OUT = HERE / ("independent-statics-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ"))
OUT.mkdir()
canonical_raw = (RESUME / "next-risk-projection-canonical945-v2.json").read_bytes()
assert sha(canonical_raw) == "c1aa2b4f19f01da50eecdf57a00e3bb2a0993898eff14cb3cb1034d478bf6c70"
canonical = json.loads(canonical_raw)
assert len(canonical) == 945
candidate_bytes = {name: path.read_bytes() for name, (path, _) in EXPECTED.items()}
assert all(sha(candidate_bytes[name]) == digest for name, (_, digest) in EXPECTED.items())
actual_bytes = {name: (ROOT / name).read_bytes() for name in canonical}
assert {name: sha(raw) for name, raw in actual_bytes.items()} == canonical
mirror = OUT / "mirror"
for name, raw in actual_bytes.items():
    if name == "pyproject.toml" or (name.startswith(("src/", "tests/")) and name.endswith(".py")):
        path = mirror / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)
for name, raw in candidate_bytes.items():
    (mirror / name).write_bytes(raw)
    (OUT / (name.replace("/", "__") + ".input")).write_bytes(raw)
old_test = ast.parse(actual_bytes["tests/unit/ctl/test_paper_config_wiring.py"])
new_test = ast.parse(candidate_bytes["tests/unit/ctl/test_paper_config_wiring.py"])
def functions(tree):
    return {n.name: n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
def dump(node):
    return ast.dump(node, include_attributes=False)
old_functions = functions(old_test)
new_functions = functions(new_test)
changed = [name for name in old_functions if dump(old_functions[name]) != dump(new_functions[name])]
allowed_changes = {"_donate_direct_validator_field", "_donate_risk_factory_or_helper", "test_actual_loader_return_cannot_donate_risk_factory_or_internal_helper", "test_historical_risk_capture_close_duplicate_do_not_call_current_source_factories"}
assert set(changed) == allowed_changes
assert set(old_functions) <= set(new_functions)
assert all([dump(n) for n in ast.walk(node) if isinstance(n, ast.Assert)] == [dump(n) for n in ast.walk(new_functions[name]) if isinstance(n, ast.Assert)] for name, node in old_functions.items())
def target_values(node):
    calls = [x for x in node.decorator_list if isinstance(x, ast.Call) and isinstance(x.func, ast.Attribute) and x.func.attr == "parametrize" and ast.literal_eval(x.args[0]) == "target"]
    assert len(calls) == 1
    return ast.literal_eval(calls[0].args[1])
donation_name = "test_actual_loader_return_cannot_donate_risk_factory_or_internal_helper"
old_targets = target_values(old_functions[donation_name])
new_targets = target_values(new_functions[donation_name])
assert set(new_targets) - set(old_targets) == {"family-value-property", "ordering-rule-property", "ordering-smaller-property", "ordering-larger-property"}
assert [x for x in new_targets if x in old_targets] == old_targets
historical_name = "test_historical_risk_capture_close_duplicate_do_not_call_current_source_factories"
assert target_values(old_functions[historical_name]) == target_values(new_functions[historical_name])
# The parameterized loader test changes its decorator only, retaining the full old body.
assert [dump(x) for x in old_functions[donation_name].body] == [dump(x) for x in new_functions[donation_name].body]
# Normalize only the root-authorized historical model-validate branch for exact remaining AST.
for tree in (old_functions[historical_name], new_functions[historical_name]):
    matches = [n for n in ast.walk(tree) if isinstance(n, ast.If) and dump(n.test) == dump(ast.parse('target == "model-validate"', mode="eval").body)]
    assert len(matches) == 1
    matches[0].body = [ast.Pass()]
assert dump(old_functions[historical_name]) == dump(new_functions[historical_name])
command = [str(ROOT / ".venv/Scripts/python.exe"), "-I", "-m", "mypy", "--strict", "--follow-imports=silent", "--config-file", str(mirror / "pyproject.toml"), "--cache-dir", str(OUT / "mypy-cache"), *EXPECTED]
done = subprocess.run(command, cwd=mirror, capture_output=True, check=False, timeout=600)
(OUT / "mypy.stdout").write_bytes(done.stdout)
(OUT / "mypy.stderr").write_bytes(done.stderr)
assert all(path.read_bytes() == candidate_bytes[name] for name, (path, _) in EXPECTED.items())
assert (RESUME / "next-risk-projection-canonical945-v2.json").read_bytes() == canonical_raw
assert all((ROOT / name).read_bytes() == raw for name, raw in actual_bytes.items())
receipt = {
    "schema": "same-r11-native-risk-repair-v2-independent-canonical-static-v1",
    "scope": "CACHE canonical5 static mypy and AST/source preservation only; no product imports, pytest or functional execution.",
    "directory": str(OUT),
    "candidatePins": {name: {"path": str(EXPECTED[name][0]), "sha256": sha(raw), "bytes": len(raw)} for name, raw in candidate_bytes.items()},
    "canonical_sha256": sha(canonical_raw),
    "actual945BeforeAfterExact": True,
    "candidate5BeforeAfterExact": True,
    "allOldTopLevelFunctionsRetained": True,
    "allOldAssertionsASTExact": True,
    "changedOldFunctions": changed,
    "oldDonationBodyExactNewDecoratorAddsOnlyFourNamedProperties": True,
    "historicalParameterIdentitiesExactAndOnlyRiskModelValidateBranchChanged": True,
    "newTestFunctions": sorted(set(new_functions) - set(old_functions)),
    "mypy": {"command": command, "exit": done.returncode, "stdout_sha256": sha(done.stdout), "stderr_sha256": sha(done.stderr)},
    "reusedPeerRuffFormat": "Exact frozen pair peer canonical Ruff+format PASS retained; no redundant Ruff rerun by reviewer.",
    "reviewScopeExclusions": ["Private Enum member values/maps and internal stdlib/third-party state rewrites are excluded by explicit root disposition.", "No postpreparation ordering-record mutation integration coverage or arbitrary code/process-memory rewrite guarantee is claimed."],
    "functionalTestsExecuted": False,
    "productImported": False,
    "pass": done.returncode == 0,
}
raw = (json.dumps(receipt, indent=2) + "\n").encode()
(OUT / "receipt.json").write_bytes(raw)
print(json.dumps({"receipt": str(OUT / "receipt.json"), "sha256": sha(raw), "pass": receipt["pass"], "mypyExit": done.returncode, "testsExecuted": False}))
raise SystemExit(done.returncode)
