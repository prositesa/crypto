"""Cache-only proposal. Does not apply a patch, import tests or run native code."""

import ast
import copy
import difflib
import hashlib
import json
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
WORK = ROOT / ".claude/worktrees/wf_9d669769-6a3-9"
BASE = ROOT / ".cache/p6-full-closure/account-custody-v1/core-startup-recovery/source-repair"
DEST = BASE / "oldfactory-fixture-proposal-v1"
PROOF = BASE / "source-proof-selectors.json"
FIXTURE_MODULE = "tests.unit.service.test_brain_account_context"
FIXTURE_PATH = "tests/unit/service/test_brain_account_context.py"
CHANGES = {
    "tests/unit/brain/test_admin.py": {
        "fixture": "account_context_files",
        "functions": [
            "test_production_component_binds_same_admin_on_existing_core_socket_and_releases_all_owners",
        ],
    },
    "tests/unit/brain/test_pack_store.py": {
        "fixture": "account_context_files",
        "functions": [
            "test_production_factory_binds_single_real_pack_owner_and_releases_on_failure",
        ],
    },
    "tests/unit/service/test_brain_installation_factory.py": {
        "fixture": "account_context_files",
        "functions": [
            "test_factory_uses_owned_clock_ceiling_and_only_observed_hello_with_real_owners",
            "test_typed_projection_refusal_keeps_catalog_models_and_unverified_administration",
            "test_unobserved_compiled_desired_trees_are_cleared_instead_of_becoming_installation",
            "test_unavailable_projection_keeps_live_admin_model_edit_without_provider_readiness",
        ],
    },
    "tests/unit/service/test_brain_account_production.py": {
        "fixture": "files",
        "functions": [
            "test_factory_owns_one_real_context_publisher_and_releases_all_locks",
            "test_factory_constructor_or_binding_refusal_releases_actual_earlier_owners",
        ],
    },
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def ast_sha(node):
    return sha(ast.dump(node, include_attributes=False).encode("utf-8"))


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def function(tree, name):
    return next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == name)


assert not DEST.exists(), "Never overwrite earlier proposal/evidence"
DEST.mkdir()
proof = json.loads(PROOF.read_text(encoding="utf-8"))
expected_pins = {row["path"]: row["sha256"] for row in proof["readonly_inputs_byteexact"]}
assert sha((WORK / FIXTURE_PATH).read_bytes()) == expected_pins[FIXTURE_PATH]
fixture_tree = ast.parse((WORK / FIXTURE_PATH).read_text(encoding="utf-8"))
fixture = function(fixture_tree, "files")
assert len(fixture.decorator_list) == 1
assert ast.unparse(fixture.decorator_list[0]) == "pytest.fixture"
fixture_body = ast.get_source_segment((WORK / FIXTURE_PATH).read_text(encoding="utf-8"), fixture)
files, unified, original_bytes = [], [], {}
changed_functions = 0
for relative, choice in CHANGES.items():
    before_bytes = (WORK / relative).read_bytes()
    assert sha(before_bytes) == expected_pins[relative]
    original_bytes[relative] = before_bytes
    original = before_bytes.decode("utf-8")
    before = ast.parse(original)
    proposed = original
    fixture_name = choice["fixture"]
    import_added = fixture_name != "files"
    if import_added:
        lines = proposed.splitlines(keepends=True)
        imports = [n for n in before.body if isinstance(n, ast.ImportFrom)
                   and n.module == "tests.unit.service.test_app"]
        assert len(imports) == 1
        inserted = (
            "from tests.unit.service.test_brain_account_context import (\n"
            "    files as account_context_files,  # noqa: F401 -- Non-autouse actual-files DATA fixture.\n"
            ")\n"
        )
        lines.insert(imports[0].end_lineno, inserted)
        proposed = "".join(lines)
    for name in choice["functions"]:
        needle = "def " + name + "(\n"
        assert proposed.count(needle) == 1
        assert all(arg.arg != fixture_name for arg in function(before, name).args.args)
        proposed = proposed.replace(needle, needle + "    " + fixture_name + ": Path,\n", 1)
    after = ast.parse(proposed)
    restored = copy.deepcopy(after)
    import_nodes = [n for n in restored.body if isinstance(n, ast.ImportFrom)
                    and n.module == FIXTURE_MODULE
                    and [(a.name, a.asname) for a in n.names] == [("files", "account_context_files")]]
    assert len(import_nodes) == int(import_added)
    for node in import_nodes:
        restored.body.remove(node)
    functions = []
    for name in choice["functions"]:
        old, new = function(before, name), function(after, name)
        restoring = function(restored, name)
        added = restoring.args.args.pop(0)
        assert added.arg == fixture_name
        assert ast.dump(added.annotation, include_attributes=False) == ast.dump(ast.Name(id="Path", ctx=ast.Load()), include_attributes=False)
        assert ast_sha(old) == ast_sha(restoring)
        assert ast.dump(ast.Module(body=old.body, type_ignores=[]), include_attributes=False) == ast.dump(ast.Module(body=new.body, type_ignores=[]), include_attributes=False)
        functions.append({
            "name": name,
            "fixture_argument_only": fixture_name,
            "before_function_AST_sha256": ast_sha(old),
            "proposed_function_AST_sha256": ast_sha(new),
            "body_assertions_payloads_decorators_params_exact": True,
        })
        changed_functions += 1
    assert ast_sha(before) == ast_sha(restored), relative
    unchanged_tests = [n.name for n in before.body if isinstance(n, ast.FunctionDef)
                       and n.name.startswith("test_") and n.name not in choice["functions"]]
    assert all(ast_sha(function(before, name)) == ast_sha(function(after, name)) for name in unchanged_tests)
    before_file, after_file = DEST / "preimages" / relative, DEST / "proposed" / relative
    before_file.parent.mkdir(parents=True, exist_ok=True)
    after_file.parent.mkdir(parents=True, exist_ok=True)
    before_file.write_bytes(before_bytes)
    after_file.write_text(proposed, encoding="utf-8", newline="\n")
    unified.extend(difflib.unified_diff(original.splitlines(keepends=True), proposed.splitlines(keepends=True), fromfile="a/" + relative, tofile="b/" + relative))
    files.append({
        "path": relative, "before_sha256": sha(before_bytes),
        "proposed_sha256": sha(after_file.read_bytes()),
        "only_new_import": "files as account_context_files" if import_added else None,
        "module_AST_exact_after_removing_fixture_arg_and_import": True,
        "unchanged_test_functions": unchanged_tests, "changed_functions": functions,
    })

assert changed_functions == 8
(DEST / "fixture-retarget-proposed.patch").write_text("".join(unified), encoding="utf-8", newline="\n")

# Read test imports as AST only, detecting any new static import cycle without
# importing pytest/test modules. The fixture decorator is non-autouse and unnamed.
dependency_graph = {}


def dependencies(relative):
    if relative in dependency_graph:
        return dependency_graph[relative]
    tree = ast.parse((WORK / relative).read_text(encoding="utf-8"))
    edges = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.ImportFrom) or not node.module or not node.module.startswith("tests."):
            continue
        choices = [node.module] + [node.module + "." + alias.name for alias in node.names]
        for module in choices:
            path = module.replace(".", "/") + ".py"
            if (WORK / path).is_file():
                edges.add(path)
    dependency_graph[relative] = sorted(edges)
    return dependency_graph[relative]


reachable, pending = set(), [FIXTURE_PATH]
while pending:
    relative = pending.pop()
    if relative in reachable:
        continue
    reachable.add(relative)
    pending.extend(dependencies(relative))
assert not set(CHANGES).intersection(reachable), "New fixture import would introduce a static test-import cycle"
write_json(DEST / "fixture-import-graph.json", dependency_graph)
denials = [
    (FIXTURE_PATH, "test_mountinfo_data_requires_exact_single_writable_mount"),
    (FIXTURE_PATH, "test_actual_wrong_uid_fails_before_any_protected_path_open"),
    ("tests/unit/service/test_brain_installation_factory.py", "test_unexpected_projection_failure_is_not_masked_or_creates_brain_owners"),
    ("tests/unit/service/test_brain_installation_factory.py", "test_native_owner_refusal_precedes_installation_reader_and_any_journal_creation"),
    ("tests/unit/service/test_brain_context_startup_recovery.py", "test_factory_startup_holds_unproven_login_without_admission_or_file_mutation"),
]
denial_rows = []
for relative, name in denials:
    data = (WORK / relative).read_bytes()
    if relative in expected_pins:
        assert sha(data) == expected_pins[relative]
    original_tree = ast.parse(data.decode("utf-8"))
    proposed_path = DEST / "proposed" / relative
    proposed_tree = ast.parse(proposed_path.read_text(encoding="utf-8")) if proposed_path.exists() else original_tree
    node = function(original_tree, name)
    assert ast_sha(node) == ast_sha(function(proposed_tree, name))
    denial_rows.append({"selector": relative + "::" + name, "function_AST_sha256": ast_sha(node), "AST_exact": True})

shared_before_recovery = [
    "tests/unit/brain/test_pack_store.py::test_production_factory_binds_single_real_pack_owner_and_releases_on_failure[True]",
    "tests/unit/service/test_brain_account_production.py::test_factory_constructor_or_binding_refusal_releases_actual_earlier_owners[reader]",
    "tests/unit/service/test_brain_account_production.py::test_factory_constructor_or_binding_refusal_releases_actual_earlier_owners[publisher]",
]
fixture_ids = {name for choice in CHANGES.values() for name in choice["functions"]}
targeted_rows = [row for row in proof["actually_affected_old_factory_selectors"] if row["selector"].split("::")[1] in fixture_ids]
assert sum(row["literal_cases"] for row in targeted_rows) == 17
assert proof["old_factory_cases"] == 22
receipt = {
    "state": "UNAPPLIED_CACHE_PROPOSAL_PENDING_ACTUAL_RED_AND_ROOT_CLAIM",
    "reported_frozen_source": "93409f4e7",
    "reported_snapshot": "2017",
    "reported_ZIP_sha256": "18f1703c66b63e683e8c51c2a2ed12c979ee75c58ad71a3b8b4a32cb25ead989",
    "reported_frozen_identity_not_remeasured_or_accepted_here": True,
    "source_proof_sha256": sha(PROOF.read_bytes()),
    "files": files, "changed_files": 4, "changed_function_signatures": 8,
    "new_fixture_imports": 3, "old_factory_cases": 22,
    "cases_needing_fixture_retarget": 17, "already_profiled_unchanged_cases": 5,
    "targeted_old_factory_rows": targeted_rows,
    "shared_pre_recovery_parameter_cases_get_fixture_dependency": shared_before_recovery,
    "shared_pre_recovery_effect": "Their original injected constructor failure remains before recover_logins; assertions/payloads/parameter tables/body are exact. Fixture dependency changes for all three shared variants; this is disclosed, not a claim of their fresh native qualification.",
    "fixture": {
        "path": FIXTURE_PATH,
        "source_sha256": sha((WORK / FIXTURE_PATH).read_bytes()),
        "function_AST_sha256": ast_sha(fixture),
        "non_autouse_unnamed_decorator": True,
        "existing_profile_reused_without_changes": True,
        "actual_native_uid_gid_lstat_fstat_files_fsync": True,
        "DATA_only_not_Core1001_RO_mount_P0": True,
        "no_getuid_stat_result_or_mount_parser_fabrication_added": True,
    },
    "alias_reason": "brain/test_pack_store.py already uses files as brain_packs, and installation factory reassigns local files=SettingsFile; account_context_files avoids altering either body/binding. Existing account_production files fixture import is reused for its two functions.",
    "no_new_static_import_cycle": True,
    "fixture_reachable_test_modules": sorted(reachable),
    "denial_controls_byte_AST_preserved": denial_rows,
    "admission_vs_denial": "Typed missing installed-provider projection tests exercise available Core/admin with unpinned providers, independently require the existing safe LOGIN directory fixture; they do not assert missing context mount is allowed. No profile is activated for early native-owner/unexpected-reader denial. Pure RO/missing/duplicate/malformed mount parser and actual wrongUID-before-open controls retain exact bodies and no new fixture argument.",
    "all_assertions_payloads_parameter_tables_bodies_exact": True,
    "no_product_source_or_directory_creation_changes": True,
    "no_extra_mount_or_UID_waiver_added": True,
    "selector_variant_READY_untouched": True,
    "patch_path": str(DEST / "fixture-retarget-proposed.patch"),
    "native_runs": 0, "pytest_imports": 0, "Git_commands": 0,
    "tracked_source_test_docs_HANDOFF_MF_edits": 0,
    "next": "ROOT first obtains actual oldfactory RED, then claims exact test files/fixture scope before applying any proposed patch; preserve original failure and run only failed/meaningfully affected scope.",
}
for relative, before_bytes in original_bytes.items():
    assert (WORK / relative).read_bytes() == before_bytes
write_json(DEST / "PROPOSAL.json", receipt)
print(json.dumps({"proposal": str(DEST / "PROPOSAL.json"), "proposal_sha256": sha((DEST / "PROPOSAL.json").read_bytes()), "patch_sha256": sha((DEST / "fixture-retarget-proposed.patch").read_bytes()), "files": 4, "function_signatures": 8, "targeted_cases": 17, "shared_precut_variants": 3}, indent=2))
