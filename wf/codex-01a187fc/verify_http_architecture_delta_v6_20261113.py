"""Prove exact owned architecture delta and host AST contexts, then static checks."""
from pathlib import Path
import ast
from dataclasses import asdict
import hashlib
import importlib
import json
import os
import subprocess
import sys
from types import ModuleType

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/p6-portal-request-admission"
E = R / ".cache/p6-full-closure/early-portal-20261113/http-architecture-preflight-v1"
sha = lambda raw: hashlib.sha256(raw).hexdigest()
lease = json.loads((E / "ROOT_EXACT_ARCHITECTURE_LEASE.json").read_bytes())
checkpoint = R / ".cache/p6-full-closure/early-portal-20261113/http-admission-author-v1/strict-repair-checkpoint-002-final/CHECKPOINT.json"
assert sha(checkpoint.read_bytes()) == "9d473d5f8ac5adab4396f7b0cad694fe5b13e0fb12c5c32bf1b0a91f690f3772"
packet = json.loads(checkpoint.read_bytes())
four = {name: sha((W / name).read_bytes()) for name in packet["files"]}
assert four == {name: row["sha256"] for name, row in packet["files"].items()}
paths = list(lease["files"])
original = {
    name: subprocess.check_output(["git", "show", "0c8fe2b8d7433f820b4f48f3f1bb004495199514:" + name], cwd=R)
    for name in paths
}
assert {name: sha(raw) for name, raw in original.items()} == lease["files"]
current = {name: (W / name).read_bytes() for name in paths}
trip = "tests/architecture/test_tripwires.py"
module = "tests/architecture/rules/scope_portal.py"
old_text = original[trip].decode("utf-8")
changes = [
    (
        "    EARLY_PORTAL_PLANS,\n",
        "    EARLY_PORTAL_PLANS,\n    PINNED_PORTAL_HTTP_STREAM,\n    PORTAL_HTTP_GRANTS,\n    pinned_portal_http_stream_grants,\n",
    ),
    ("CODE_PACKAGES |= EARLY_PORTAL_PACKAGES\n", "CODE_PACKAGES |= EARLY_PORTAL_PACKAGES\nALL_GRANTS += PORTAL_HTTP_GRANTS\n"),
    (
        "    _assert_si8_page_stream_occurrences(stream)\n",
        "    _assert_si8_page_stream_occurrences(stream)\n"
        "    _assert_l12_http_policy_data_context(\n"
        "        (SRC_ROOT / \"trader_domain/portal_http_prelude.py\").read_text(encoding=\"utf-8\"),\n"
        "        (SRC_ROOT / \"trader_dash/security.py\").read_text(encoding=\"utf-8\"),\n"
        "    )\n",
    ),
    (
        "        + pinned_mv_stream_grants()  # MV17/MV18: the write tables' identity-pinned rows\n",
        "        + pinned_mv_stream_grants()  # MV17/MV18: the write tables' identity-pinned rows\n"
        "        + pinned_portal_http_stream_grants()  # L12/FN2: exact browser method DATA\n",
    ),
    (
        "    safe_box += pinned_mv_stream_grants()  # MV17/MV18: identity-pinned write-table rows\n",
        "    safe_box += pinned_mv_stream_grants()  # MV17/MV18: identity-pinned write-table rows\n"
        "    safe_box += pinned_portal_http_stream_grants()  # L12/FN2: exact browser method DATA\n",
    ),
]
prefix = old_text
for old, new in changes:
    assert prefix.count(old) == 1
    prefix = prefix.replace(old, new, 1)
new_text = current[trip].decode("utf-8")
assert new_text.startswith(prefix), "Original whole test-module prefix plus five exact owned wiring edits must be byte-exact"
appendix = new_text[len(prefix):]
inverse = new_text.removesuffix(appendix)
for old, new in reversed(changes):
    assert inverse.count(new) == 1
    inverse = inverse.replace(new, old, 1)
assert inverse.encode("utf-8") == original[trip]
module_prefix = original[module].decode("utf-8")
assert module_prefix.count("\nEARLY_PORTAL_PLANS =") == 1
module_prefix = module_prefix.replace("\nEARLY_PORTAL_PLANS =", "\nfrom tests.architecture.rules.scope import Grant\n\nEARLY_PORTAL_PLANS =", 1)
assert current[module].decode("utf-8").startswith(module_prefix)
old_ast, new_ast = ast.parse(old_text), ast.parse(new_text)
functions = lambda tree: {n.name: ast.dump(n, include_attributes=False) for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
old_functions, new_functions = functions(old_ast), functions(new_ast)
changed = {name for name, value in old_functions.items() if new_functions.get(name) != value}
assert changed == {
    "test_src_never_names_the_private_side_of_the_exchange_and_no_grant_could_hide_it",
    "test_no_table_but_the_pinned_kraken_rows_holds_a_stream_grant",
}
assert set(new_functions) - set(old_functions) == {
    "_assert_l12_closed_vocabulary_bindings", "_assert_l12_http_policy_data_context", "test_l12_http_policy_rows_are_owned_data_with_exact_context",
    "test_l12_http_policy_rows_reject_context_or_capability_expansion", "test_l12_closed_declaration_rejects_binding_expansion",
}
for call in ast.walk(new_ast):
    if isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute) and call.func.attr == "parametrize" and call.args:
        try:
            names = ast.literal_eval(call.args[0])
        except (TypeError, ValueError):
            continue
        names = names.split(",") if isinstance(names, str) else names
        assert all(n.strip() != "request" for n in names)
rules = {name: sha((W / name).read_bytes()) for name in [
    "tests/architecture/rules/scope.py", "tests/architecture/rules/imports.py", "tests/architecture/rules/sources.py"
]}
conftest = W / "tests/conftest.py"
root_nodes = [
    n for n in ast.parse(conftest.read_text(encoding="utf-8")).body
    if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name)
    and n.targets[0].id in {"TESTS_ROOT", "PROJECT_ROOT"}
]
assert len(root_nodes) == 2
root_namespace = {"Path": Path, "__file__": str(conftest)}
exec(compile(ast.Module(body=root_nodes, type_ignores=[]), str(conftest), "exec"), root_namespace)
assert root_namespace["PROJECT_ROOT"] == W
root_data = ModuleType("tests.conftest")
root_data.PROJECT_ROOT = W
sys.modules["tests.conftest"] = root_data
sys.path.insert(0, str(W))
scanner = importlib.import_module("tests.architecture.rules.scope")
assert not any(name == "pytest" or name.startswith(("trader.", "trader_", "pytest.")) for name in sys.modules)
nodes = [n for n in new_ast.body if isinstance(n, ast.FunctionDef) and n.name in {"_assert_l12_closed_vocabulary_bindings", "_assert_l12_http_policy_data_context"}]
assert len(nodes) == 2
namespace = {"ast": ast, "scan_scope_law": scanner.scan_scope_law}
exec(compile(ast.Module(body=nodes, type_ignores=[]), "<only-root-owned-source-context>", "exec"), namespace)
guard = namespace["_assert_l12_http_policy_data_context"]
prelude = (W / "src/trader_domain/portal_http_prelude.py").read_text(encoding="utf-8")
security = (W / "src/trader_dash/security.py").read_text(encoding="utf-8")
guard(prelude, security)
mutants = {
    "extra-method": (prelude.replace('    POST = "POST"', '    PATCH = "PATCH"\n    POST = "POST"', 1), security),
    "wrong-value": (prelude.replace('    POST = "POST"', '    POST = "PUT"', 1), security),
    "enum-executable": (prelude.replace('    POST = "POST"', '    effect = foreign_call()\n    POST = "POST"', 1), security),
    "method-shadow": (prelude + "\nWriteMethod = dict\n", security),
    "extra-consumer": (prelude, security + "\nother = WriteMethod.POST\n"),
    "foreign-call": (prelude, security.replace("self._metadata(facts, WriteMethod.POST)", "client.request(facts, WriteMethod.POST)", 1)),
    "moved-vocabulary": (prelude.replace('    POST = "POST"\n', "", 1) + '\nPOST = "POST"\n', security),
    "foreign-import": (prelude, security.replace("from trader_domain.portal_http_prelude import", "from foreign.policy import", 1)),
    "decorated-enum": (prelude.replace("class WriteMethod(StrEnum):", "@foreign_decorator\nclass WriteMethod(StrEnum):", 1), security),
    "enum-metaclass": (prelude.replace("class WriteMethod(StrEnum):", "class WriteMethod(StrEnum, metaclass=foreign_class):", 1), security),
    "enum-type-parameter": (prelude.replace("class WriteMethod(StrEnum):", "class WriteMethod[T = foreign_call()](StrEnum):", 1), security),
    "import-shadow": (prelude.replace("class WriteMethod(StrEnum):", "from enum import Enum as StrEnum\n\nclass WriteMethod(StrEnum):", 1), security),
    "relative-import": (prelude.replace("from enum import StrEnum", "from .enum import StrEnum", 1), security),
    "wildcard-import": (prelude + "\nfrom trader_domain.foreign_policy import *\n", security),
}
for key, values in mutants.items():
    assert values != (prelude, security), key
    try:
        guard(*values)
    except (AssertionError, StopIteration):
        pass
    else:
        raise AssertionError("Mutation context escaped: " + key)
assert four == {name: sha((W / name).read_bytes()) for name in four}
assert current == {name: (W / name).read_bytes() for name in paths}
assert rules == {name: sha((W / name).read_bytes()) for name in rules}
proof = E / "ROOT_SOURCE_PROOF_V6.json"
assert not proof.exists()
proof.write_text(json.dumps({
    "scope": "HOST_AST_ONLY_NOT_NATIVE_TEST_GATE_OR_ACCEPTANCE",
    "original": lease["files"], "current": {name: sha(raw) for name, raw in current.items()},
    "whole_old_tripwires_prefix_inverse_byte_exact": True,
    "old_functions": len(old_functions), "intentional_old_functions_changed": sorted(changed),
    "all_other_old_functions_AST_exact": True, "all_original_assertions_preserved": True,
    "new_context_positive": "PASS", "meaningful_source_mutants_refused": list(mutants),
    "actual_corrected_HTTP_source": four, "scanner_helpers_unchanged": rules,
    "no_product_or_pytest_imports": True, "no_gate_waiver": True,
    "next": "Static checks and integrated nonauthor source6 review, then original current pre-gate and actual Linux acceptance"
}, indent=2) + "\n", encoding="utf-8", newline="\n")
print("ROOT_HTTP_ARCHITECTURE_SOURCE_INVERSE_CONTEXT_POSITIVE_AND14_MUTANTS_PASS", sha(proof.read_bytes()), flush=True)
S = E / "static-v6"
assert not S.exists()
S.mkdir()
checks = [
    ("ruff-format", [str(R / ".venv/Scripts/ruff.exe"), "format", "--check", *paths]),
    ("ruff-check", [str(R / ".venv/Scripts/ruff.exe"), "check", *paths]),
    ("mypy", [str(R / ".venv/Scripts/python.exe"), "-I", "-B", "-m", "mypy", "--strict", *paths]),
]
results = []
for name, command in checks:
    process = subprocess.run(command, cwd=W, capture_output=True)
    (S / (name + ".stdout.log")).write_bytes(process.stdout)
    (S / (name + ".stderr.log")).write_bytes(process.stderr)
    results.append({"check": name, "exit": process.returncode})
    (S / "RESULT.json").write_text(json.dumps({
        "results": results, "source": {name: sha((W / name).read_bytes()) for name in paths},
        "scope": "STATIC_ONLY_NO_PRODUCT_EXECUTION"
    }, indent=2) + "\n", encoding="utf-8", newline="\n")
    if process.returncode:
        print(name, process.stdout.decode("utf-8"), process.stderr.decode("utf-8"), flush=True)
        raise SystemExit(process.returncode)
assert current == {name: (W / name).read_bytes() for name in paths}
assert four == {name: sha((W / name).read_bytes()) for name in four}
print("ROOT_HTTP_ARCHITECTURE2_STATIC_PASS", sha((S / "RESULT.json").read_bytes()), flush=True)
