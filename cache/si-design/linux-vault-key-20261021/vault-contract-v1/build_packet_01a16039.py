"""Independent AST/input/raw binding for the new portable-contract slice."""
import ast
import copy
import hashlib
import json
from pathlib import Path

here = Path(__file__).resolve().parent
project = here.parents[3]
source = here / "source"
out = here / "packet.json"
assert not out.exists()
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
parse = lambda p: ast.parse(p.read_text(encoding="utf-8"))
dump = lambda n: ast.dump(n, include_attributes=False)
initial = json.loads((here / "reuse-proof-initial.json").read_bytes())
for name, pin in initial["source_input_pins"].items():
    assert sha(project / name) == pin
pins = {p.relative_to(source).as_posix(): sha(p) for p in sorted(source.rglob("*")) if p.is_file()}
assert len(pins) == 24
for name, pin in initial["base18_raw_unchanged"].items():
    assert pins[name] == pin

class Owner(ast.NodeTransformer):
    def visit_Constant(self, node):
        if isinstance(node.value, str):
            node.value = node.value.replace("trader_safebox.vault.secret_scan", "trader.config.secret_scan").replace("trader_safebox.vault", "trader.admin.vault")
        return node
    def visit_ImportFrom(self, node):
        if node.module:
            if node.module == "trader_safebox.vault.secret_scan":
                node.module = "trader.config.secret_scan"
            else:
                node.module = node.module.replace("trader_safebox.vault", "trader.admin.vault").replace("tests.safebox.vault.support", "tests.unit.vault.support")
        return self.generic_visit(node)
    def visit_AnnAssign(self, node):
        if isinstance(node.target, ast.Name) and node.target.id == "DEFAULT_NAMESPACE":
            assert isinstance(node.value, ast.Constant) and node.value.value == "trader"
            node.value.value = "trader-desktop"
        return self.generic_visit(node)

for name in ("vault", "memory"):
    old = parse(project / "src/trader/admin/vault" / (name + ".py"))
    new = Owner().visit(parse(source / "src/trader_safebox/vault" / (name + ".py")))
    assert dump(old) == dump(new), name

oldcontract = parse(project / "tests/unit/vault/test_vault_contract.py")
newcontract = Owner().visit(parse(source / "tests/safebox/vault/test_vault_contract.py"))
def contract_normalized(tree):
    tree = copy.deepcopy(tree)
    body = []
    for n in tree.body:
        if isinstance(n, ast.FunctionDef) and n.name == "vault":
            continue
        if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "windows_only" for t in n.targets):
            continue
        if isinstance(n, ast.Import) and [a.name for a in n.names] == ["os"]:
            continue
        if isinstance(n, ast.ImportFrom) and n.module in {"pathlib", "tests.unit.vault.support"}:
            continue
        body.append(n)
    tree.body = body
    return tree
assert dump(contract_normalized(oldcontract)) == dump(contract_normalized(newcontract))
methods = lambda t: {n.name: n for n in t.body if isinstance(n, ast.FunctionDef) and n.name.startswith("test_")}
oldmethods, newmethods = methods(oldcontract), methods(newcontract)
assert len(oldmethods) == len(newmethods) == 15
assert all(dump(fn) == dump(newmethods[name]) for name, fn in oldmethods.items())
original_assertions = lambda t: [dump(n) for n in ast.walk(t) if isinstance(n, ast.Assert) or (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr.startswith("assert"))]
assert original_assertions(contract_normalized(oldcontract)) == original_assertions(contract_normalized(newcontract))

omitted = "test_the_entry_name_pattern_is_the_one_the_configuration_uses_for_target_names"
oldnames = parse(project / "tests/unit/vault/test_names.py")
newnames = Owner().visit(parse(source / "tests/safebox/vault/test_names.py"))
def names_normalized(tree):
    tree = copy.deepcopy(tree)
    body = []
    for n in tree.body:
        if isinstance(n, ast.FunctionDef) and n.name == omitted:
            continue
        if isinstance(n, ast.ImportFrom):
            if n.module == "trader.config":
                continue
            if n.module == "trader.admin.vault.vault":
                n.names = [a for a in n.names if a.name != "ENTRY_NAME_PATTERN"]
        body.append(n)
    tree.body = body
    return tree
assert dump(names_normalized(oldnames)) == dump(names_normalized(newnames))
assert len(methods(newnames)) == 10
assert original_assertions(names_normalized(oldnames)) == original_assertions(names_normalized(newnames))
oldfixture = parse(project / "tests/unit/vault/conftest.py")
newfixture = parse(source / "tests/safebox/vault/conftest.py")
selected = lambda tree: [n for n in tree.body if (isinstance(n, ast.FunctionDef) and n.name == "test_namespace") or (isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name) and n.targets[0].id in {"TEST_NAMESPACE_PREFIX", "NAMESPACE_RANDOM_BYTES"})]
assert [dump(n) for n in selected(oldfixture)] == [dump(n) for n in selected(newfixture)]

statics = json.loads((here / "runs/run0002/receipt.json").read_bytes())
assert statics["source_before"] == statics["source_after"] == pins
assert len(statics["results"]) == 1 and statics["results"][0]["exit"] == 0
assert [t["exit"] for t in statics["results"][0]["proof"]["tools"]] == [0, 0, 0]
runtime = {}
for run, arch in (("run0003", "x86_64"), ("run0004", "aarch64")):
    receipt = json.loads((here / "runs" / run / "receipt.json").read_bytes())
    assert receipt["source_before"] == receipt["source_after"] == pins
    assert receipt["network"] == "none" and not receipt["root_repo_mount"] and not receipt["account_mounts"]
    assert len(receipt["results"]) == 2
    for r in receipt["results"]:
        assert r["exit"] == 0
        p = r["proof"]
        assert p["cases"] == 86 and p["failures"] == p["errors"] == p["skips"] == 0
        assert p["source_pins"] == pins and p["machine"] == arch and p["uid"] == 1000 and p["home"] == "/home/tester" and p["python"].startswith("3.14.8")
        assert p["utf8_mode"] == (0 if p["leg"] == "A" else 1)
        assert p["hypothesis"] == {"max_examples": 500, "derandomize": True, "database": None, "deadline": None}
        assert p["cases_by_file"] == {"test_vault_contract.py": 34, "test_names.py": 42, "test_portable_contract.py": 10}
        assert len(p["collected"]) == len(set(p["collected"])) == 86
        for name in ("stdout", "stderr"):
            assert sha(here / "runs" / run / (r["label"] + "." + name + ".txt")) == r[name + "_sha256"]
        runtime[arch + "-" + p["leg"]] = {"cases": 86, "failures": 0, "errors": 0, "skips": 0, "seconds": r["seconds"], "receipt": "runs/" + run + "/receipt.json"}

evidence = {}
for path in sorted((here / "runs").rglob("*")):
    if path.is_file() and "source" not in path.relative_to(here / "runs").parts:
        evidence[path.relative_to(here).as_posix()] = sha(path)
for name in ("reuse-proof-initial.json", "pins-initial.json", "prepare_harness_01a16039.py", "run_linux.py", "run_inner.py", "pytest.ini"):
    evidence[name] = sha(here / name)
proof = {
    "production_AST_exact_after_namespace_imports_docnames_and_documented_default": True,
    "module_class_and_method_docs_otherwise_exact": True,
    "contract_all15_old_functions_and_all_assertions_AST_exact": True,
    "contract_whole_module_AST_exact_outside_explicit_memory_fixture_and_Windows_fixture_support_imports_marker": True,
    "contract_preserved_assertions": len(original_assertions(contract_normalized(oldcontract))),
    "names_all10_portable_functions_assertions_whole_AST_exact": True,
    "names_preserved_assertions": len(original_assertions(names_normalized(oldnames))),
    "omitted_config_integration_name": omitted,
    "namespace_fixture_and_8byte_random_namespace_constant_AST_exact": True,
    "base18_raw_unchanged": initial["base18_raw_unchanged"],
}
(here / "reuse-proof-final.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
evidence["reuse-proof-final.json"] = sha(here / "reuse-proof-final.json")
packet = {
    "status": "CACHE_ONLY_PORTABLE_VAULT_CONTRACT86_EACH_A_B_X64_ARM64_AND_STATICS3_PASS_PENDING_REVIEW",
    "scope": "Own Vault/name/namespace validators and test-only InMemoryVault; no encryption/storage/runtime selection",
    "source_input_pins": initial["source_input_pins"],
    "current_candidate_pins": pins,
    "additive_paths": sorted(set(pins) - set(initial["base18_raw_unchanged"])),
    "documented_amendment": "DEFAULT_NAMESPACE trader-desktop=>trader per Linux L6; import ownership trader_safebox.vault including own secret_scan only. Inherited Windows wording in old docstrings explicitly marked historical provenance and otherwise AST-preserved.",
    "AST_proof": proof,
    "tests": {"contract_memory": 34, "name_validators": 42, "new_Linux_namespace_rejection_privacy_closed_import_controls": 10, "each_leg_total": 86},
    "runtime": runtime,
    "test_fixture_limits": "All old contract15 test functions retained whole AST. Parameterization collects memory only; both Windows backends omitted without skips. Original Secret125 synthetic canary helper reused; fresh original random namespace fixture AST preserved. File backend never supplied or claimed.",
    "Linux_controls": "Fixed immutable images b04f AMD64 and6be338 ARM64; Python3.14.8, uid/gid1000, defaultHOME/home/tester, LC_ALL C/UTF8 modes0/1, networknone, read-only snapshots copied to private tmpfs; no account/rootrepo mount or imports from trader/trader_domain runtime.",
    "statics": "runs/run0002: Ruff check0, Ruff format-check0, mypy strict0 across20 source/test files",
    "preserved_RED": "runs/run0001: new test formatting/import cleanup only Ruff1/format1, mypy0, preserved exact bytes; no production or inherited assertion changed to repair.",
    "no_rerun_of_predecessor125_385_44": True,
    "not_implemented": ["Encrypted FileVault and file-format64/AEAD/HKDF", "File permissions/parent/symlink/owner refusal, crash consistency, flock and rotate/backup", "assess state machine", "ctypes/getpass/rootshim/TMP-SB-L6 conflicts", "Actual tracked source/MANIFEST/git/sync/deploy", "SMTP queue/sending/delivery and independent external heartbeat"],
    "next_required": "Independent exact source/test/AST/raw review before root decides adoption/claim; continuation of SI3 cannot be labeled complete from this test fake",
    "evidence_pins": evidence,
}
out.write_text(json.dumps(packet, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"packet": str(out), "sha256": sha(out), "status": packet["status"], "additive_paths": packet["additive_paths"], "runtime": runtime}, indent=2))
