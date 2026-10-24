"""Static-only proof of the five claimed metadata deltas; no project imports."""

import ast
import copy
import hashlib
import json
import subprocess
import tomllib
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
HERE = Path(__file__).resolve().parent
OUT = HERE / "proof"
OUT.mkdir(exist_ok=True)
PATHS = [
    "tests/architecture/rules/scope.py",
    "tests/architecture/test_tripwires.py",
    "tests/unit/boundary/test_scope_rule.py",
    "pyproject.toml",
    "tests/architecture/rules/contracts.py",
]


def fingerprint(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def dump(name: str, value: object) -> str:
    data = (json.dumps(value, indent=2, sort_keys=True, ensure_ascii=True) + "\n").encode("ascii")
    (OUT / name).write_bytes(data)
    return fingerprint(data)


def normalized(node: ast.AST) -> str:
    return ast.dump(node, include_attributes=False)


def parse(path: str, *, before: bool = False) -> ast.Module:
    return ast.parse((HERE / ("before" if before else "source") / path).read_bytes())


before_pins = {p: fingerprint((HERE / "before" / p).read_bytes()) for p in PATHS}
pins = {p: {"sha256": fingerprint((HERE / "source" / p).read_bytes()), "bytes": (HERE / "source" / p).stat().st_size} for p in PATHS}

# Raw scanner, matching, stale checks and all old tables are literally untouched.
scope = parse(PATHS[0])
table = next(n for n in scope.body if isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name) and n.target.id == "LINUX_PORT_GRANTS")
assert isinstance(table.value, ast.Tuple) and len(table.value.elts) == 1
grant = table.value.elts[0]
assert isinstance(grant, ast.Call) and isinstance(grant.func, ast.Name) and grant.func.id == "Grant"
row = tuple(ast.literal_eval(arg) for arg in grant.args)
expected_row = (
    "src/trader/admin/vault/fileformat.py", "SCOPE-CRED", "imports cryptography",
    "readme-answers 2026-10-15 'Windows dropped' and 'Linux port approvals'; RULES-PRECEDENCE M\u00a756 amendment; ARCHITECTURE AR-P-02",
    "AES-256-GCM sealing of the encrypted local vault",
)
assert row == expected_row
scope.body.remove(table)
assert normalized(scope) == normalized(parse(PATHS[0], before=True))

# Only one existing architecture test changes: its approved earlier-identity list.
trip = parse(PATHS[1])
old_trip = parse(PATHS[1], before=True)
old_names = {n.name for n in old_trip.body if isinstance(n, ast.FunctionDef)}
new_names = [n.name for n in trip.body if isinstance(n, ast.FunctionDef) and n.name not in old_names]
assert new_names == [
    "test_linux_port_grants_are_exactly_the_single_literal_file_vault_import",
    "test_linux_port_grant_is_live_and_used_once_by_the_real_scope_tables",
]
changed_name = "test_no_phase_3_grant_names_a_trade_credential_process_later_or_stream_finding"
old_test = next(n for n in old_trip.body if isinstance(n, ast.FunctionDef) and n.name == changed_name)
new_test = next(n for n in trip.body if isinstance(n, ast.FunctionDef) and n.name == changed_name)
expected_assert = ast.parse("assert new_restricted_grants(PHASE_2_GRANTS + LINUX_PORT_GRANTS, PHASE_3_GRANTS) == []").body[0]
assert len(new_test.body) == len(old_test.body) == 2
assert normalized(new_test.body[1]) == normalized(expected_assert)
for node in trip.body:
    if isinstance(node, ast.ImportFrom) and node.module == "tests.architecture.rules.scope":
        node.names = [alias for alias in node.names if alias.name != "LINUX_PORT_GRANTS"]
trip.body = [
    copy.deepcopy(old_test) if node is new_test else node
    for node in trip.body
    if not (isinstance(node, ast.FunctionDef) and node.name in new_names)
    and not (
        isinstance(node, ast.AugAssign)
        and isinstance(node.target, ast.Name) and node.target.id == "ALL_GRANTS"
        and isinstance(node.value, ast.Name) and node.value.id == "LINUX_PORT_GRANTS"
    )
]
assert normalized(trip) == normalized(old_trip)

# Every original unit helper/test/case remains exact; only the new import + suffix exist.
unit = parse(PATHS[2])
old_unit = parse(PATHS[2], before=True)
old_unit_names = {n.name for n in old_unit.body if isinstance(n, (ast.FunctionDef, ast.ClassDef))}
new_unit_names = [n.name for n in unit.body if isinstance(n, (ast.FunctionDef, ast.ClassDef)) and n.name not in old_unit_names]
for node in unit.body:
    if isinstance(node, ast.ImportFrom) and node.module == "tests.architecture.rules.scope":
        node.names = [alias for alias in node.names if alias.name != "LINUX_PORT_GRANTS"]
unit.body = [n for n in unit.body if not (isinstance(n, (ast.FunctionDef, ast.ClassDef)) and n.name in new_unit_names)]
assert normalized(unit) == normalized(old_unit)

# TOML semantic delta is exactly two appended prohibited module prefixes.
old_toml = tomllib.loads((HERE / "before/pyproject.toml").read_text(encoding="utf-8"))
new_toml = tomllib.loads((HERE / "source/pyproject.toml").read_text(encoding="utf-8"))
added = ["cryptography.hazmat.primitives.ciphers", "cryptography.hazmat.primitives.kdf"]
old_contracts = old_toml["tool"]["importlinter"]["contracts"]
new_contracts = new_toml["tool"]["importlinter"]["contracts"]
target_before = next(c for c in old_contracts if c.get("id") == "AR-B-01-VAULT")
target_after = next(c for c in new_contracts if c.get("id") == "AR-B-01-VAULT")
assert target_after["forbidden_modules"] == target_before["forbidden_modules"] + added
assert target_before["forbidden_modules"] == ["win32cred", "win32crypt"]
toml_reverse = copy.deepcopy(new_toml)
next(c for c in toml_reverse["tool"]["importlinter"]["contracts"] if c.get("id") == "AR-B-01-VAULT")["forbidden_modules"] = target_before["forbidden_modules"]
assert toml_reverse == old_toml

# Matching mirror changes only that contract's forbidden set and its canary fixture.
old_mirror, new_mirror = parse(PATHS[4], before=True), parse(PATHS[4])


def contract_call(tree: ast.Module) -> ast.Call:
    return next(n for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "ContractSpec" and any(k.arg == "contract_id" and isinstance(k.value, ast.Constant) and k.value.value == "AR-B-01-VAULT" for k in n.keywords))


old_call, new_call = contract_call(old_mirror), contract_call(new_mirror)
old_kw, new_kw = {k.arg: k for k in old_call.keywords}, {k.arg: k for k in new_call.keywords}
assert old_kw.keys() == new_kw.keys()
for key in old_kw.keys() - {"options", "fixture"}:
    assert normalized(old_kw[key]) == normalized(new_kw[key])
old_options, new_options = old_kw["options"].value, new_kw["options"].value
assert isinstance(old_options, ast.Dict) and isinstance(new_options, ast.Dict)
for index, key in enumerate(new_options.keys):
    if ast.literal_eval(key) == "forbidden_modules":
        old_forbid, new_forbid = old_options.values[index], new_options.values[index]
        assert isinstance(old_forbid, ast.Call) and isinstance(new_forbid, ast.Call)
        assert set(ast.literal_eval(new_forbid.args[0])) == set(ast.literal_eval(old_forbid.args[0])) | set(added)
    else:
        assert normalized(new_options.values[index]) == normalized(old_options.values[index])
old_fixture, new_fixture = ast.literal_eval(old_kw["fixture"].value), ast.literal_eval(new_kw["fixture"].value)
assert new_fixture.keys() == old_fixture.keys()
for key, value in new_fixture.items():
    assert value == old_fixture[key] + "from cryptography.hazmat.primitives.ciphers.aead import AESGCM\nfrom cryptography.hazmat.primitives.kdf.hkdf import HKDF\n"
    ast.parse(value)
new_call.keywords = [copy.deepcopy(old_kw[k.arg]) if k.arg in ("options", "fixture") else k for k in new_call.keywords]
assert normalized(new_mirror) == normalized(old_mirror)

checks = {}
for path in PATHS:
    data = (HERE / "source" / path).read_bytes()
    if path.endswith(".py"):
        compile(ast.parse(data), path, "exec")
        lint = subprocess.run([str(ROOT / ".venv/Scripts/ruff.exe"), "check", "--config", str(ROOT / "pyproject.toml"), "--output-format=json", "--stdin-filename", path, "-"], input=data, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
        fmt = subprocess.run([str(ROOT / ".venv/Scripts/ruff.exe"), "format", "--config", str(ROOT / "pyproject.toml"), "--check", "--stdin-filename", path, "-"], input=data, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
        (OUT / (Path(path).name + ".frozen-ruff.json")).write_bytes(lint.stdout)
        (OUT / (Path(path).name + ".frozen-format.log")).write_bytes(fmt.stdout + fmt.stderr)
        assert lint.returncode == fmt.returncode == 0
        checks[path] = {"Ruff": "PASS", "format": "PASS", "syntax": "AST_COMPILE_NO_EXECUTION"}
    else:
        checks[path] = {"TOML": "PARSED; exact two forbidden module semantic additions only"}

delta_sha = dump("AST-TOML-delta.json", {
    "raw_scope_whole_module_AST_exact_after_removing_only_new_one_row_table": True,
    "all_old_PHASE_tables_Grant_matching_unused_dynamic_restrictions_exact": True,
    "tripwires_only_existing_function_changed": changed_name,
    "tripwires_exact_assertion_delta": "earlier PHASE_2_GRANTS -> PHASE_2_GRANTS + LINUX_PORT_GRANTS; Phase3 subject unchanged",
    "tripwires_all_other_module_AST_exact_after_declared_reverse": True,
    "unit_all_original_module_AST_exact_after_new_import_suffix_removal": True,
    "new_architecture_functions": new_names,
    "new_unit_definitions": new_unit_names,
    "TOML_other_semantics_names_options_indirect_flags_guidance_exact": True,
    "TOML_forbidden_modules_appended": added,
    "mirror_only_matching_forbidden_set_and_fixture_changed": True,
    "no_SAFEBOX_grants_LOCKED_financial_or_product_changes": True,
})
scope_source = (HERE / "source" / PATHS[0]).read_text(encoding="utf-8")
whole_table = ast.get_source_segment(scope_source, table)
assert whole_table is not None
extra = '    Grant("src/trader/admin/vault/filevault.py", "SCOPE-CRED", "imports cryptography", "UNAPPROVED", "UNAPPROVED"),\n'
second = whole_table.rsplit(")", 1)[0] + extra + ")"
assert scope_source.count(whole_table) == 1
needle = '"keyring", "cryptography", "jwt"'
assert scope_source.count(needle) == 1
causal_sha = dump("causal-controls-proposal.json", {
    "status": "CACHE_ONLY_UNEXECUTED_SOURCE_PROPOSAL_NO_KILL_CREDIT",
    "bind_native_source_only_after_ROOT_checkpoint": True,
    "rows": [
        {"id": "L6-SECOND-GRANT", "path": PATHS[0], "base_sha256": pins[PATHS[0]]["sha256"], "old": whole_table, "new": second, "expected_matches": 1, "primary": PATHS[1] + "::test_linux_port_grants_are_exactly_the_single_literal_file_vault_import", "oracle": "Real named literal len/table assertion; second row forbidden even though raw matching semantics remain unchanged."},
        {"id": "L6-RAW-CRYPTO-DENIAL", "path": PATHS[0], "base_sha256": pins[PATHS[0]]["sha256"], "old": needle, "new": '"keyring", "jwt"', "expected_matches": 1, "primary": PATHS[2] + "::test_linux_port_grant_matches_the_original_raw_crypto_finding", "oracle": "Raw scanner must actually emit SCOPE-CRED/imports cryptography for AEAD and HKDF; default deny cannot disappear. Pure scanner fixtures, no actual crypto/product import."},
    ],
    "runtime_prerequisites": "Same pinned source baseline GREEN; fresh native child, named call-phase assertions, full exact restoration; import/setup/syntax/collection errors zero credit. No driver or policy changes proposed. Old completed campaigns not rerun or relabeled.",
})
selectors = [PATHS[1] + "::" + n for n in new_names]
selectors += [PATHS[2] + "::" + n for n in new_unit_names if n.startswith("test_")]
selectors += [PATHS[1] + "::" + changed_name]
selection_sha = dump("native-selection-proposal.json", {"selectors": selectors, "native_runs": 0, "actual_case_count": "UNKNOWN_UNTIL_COLLECTION", "additional_existing_checks": "ROOT may include the existing real scope/stale scans and import-contract mirror/fixture checks on the coherent adopted source; no full old suites proposed here."})
ready = {
    "status": "CACHE5_FROZEN_STATIC_ONLY_ROOT_APPLY_REVIEW_NATIVE_PENDING",
    "author": "/root/handoff_audit delegated ROOT metadata scope",
    "cache_source": str(HERE / "source"),
    "claim": str(claim_path) if "claim_path" in globals() else ".cache/continuation-20261024/linux-runtime-reconciliation/functional-metadata-claims-v2/receipt.json",
    "claimed_head": "f7fbfe4136f34237968bfd9158b011018c0d778b",
    "release": "ROOT manual31337 actualEXIT0/currentcanonicalf3f4a83c/up5/down0/conflicts0; ROOT applies cache only",
    "preimages": before_pins,
    "files": pins,
    "checks": checks,
    "exact_new_grant": row,
    "AST_TOML_delta_sha256": delta_sha,
    "causal_proposal_sha256": causal_sha,
    "native_selection_proposal_sha256": selection_sha,
    "actions": {"tracked_writes": 0, "Git_docs": 0, "project_imports_tests_crypto_native": 0},
    "open": ["No fresh runtime/native/causal execution; raw initial static findings retained", "One row is not full L6 adoption or Linux migration/phase acceptance", "Root reviews then applies exact5 only alongside coherent writer/format code, preserving all other claims"],
}
ready_sha = dump("source-ready.json", ready)
print(json.dumps({"status": ready["status"], "receipt": str(OUT / "source-ready.json"), "sha256": ready_sha, "files": pins, "delta_sha256": delta_sha}, indent=2))
