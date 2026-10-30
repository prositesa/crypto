from pathlib import Path
import ast
import json
import subprocess
import sys

root = Path("C:/Users/NSDAA/CRYPTO")
repo = root / ".claude/worktrees/wf_9d669769-6a3-9"
base = root / ".cache/p6-full-closure/account-custody-v1"
target = base / "production-native-first-a61"
runner = root / ".cache/p6-full-closure/frozen_native.py"
subprocess.run([sys.executable, "-I", str(runner), "freeze", str(repo), str(target)], cwd=root, check=True)
source = target / "source"
arch = [
    "tests/architecture/test_import_contracts.py::test_the_real_tree_keeps_every_contract",
    "tests/architecture/test_import_contracts.py::test_the_linter_analysed_the_whole_source_tree",
    "tests/architecture/test_tripwires.py::test_step_1b_scope_law_holds_in_src",
    "tests/architecture/test_tripwires.py::test_every_text_open_and_decode_names_utf8",
    "tests/architecture/test_tripwires.py::test_no_import_time_side_effect_and_no_mutable_global_in_src",
    "tests/safebox/frozen/test_boundary.py::test_the_manifest_lists_exactly_the_safe_box_files",
    "tests/safebox/frozen/test_boundary.py::test_every_safe_box_file_matches_its_manifest_sha256",
    "tests/safebox/frozen/test_boundary.py::test_the_safe_box_imports_only_itself_the_stdlib_allow_list_and_its_lock",
    "tests/safebox/frozen/test_boundary.py::test_importing_every_safe_box_module_loads_no_trader_and_no_other_package",
]
new = []
for name in ("tests/unit/service/test_brain_account_production.py", "tests/unit/deploy/test_brain_account_composition.py"):
    parsed = ast.parse((source / name).read_text(encoding="utf-8"))
    new.extend(name + "::" + n.name for n in parsed.body if isinstance(n, (ast.FunctionDef,ast.AsyncFunctionDef)) and n.name.startswith("test_"))
new += json.loads((base / "production-safebox-test-v1/selectors.json").read_text(encoding="utf-8"))
clock = json.loads((base / "safebox/clock-v2/selectors-new-clock.json").read_text(encoding="utf-8"))
image = json.loads((base / "image-context-v2/ready-static.json").read_text(encoding="utf-8"))["affected_selectors"]
# Changed Clock input/revalidation in existing AccountBindings: these checks consume that
# dependency and are requalified even where assertions are held. Unrelated v1 fixtures await
# exact affected-owner retarget, never a v1 credential fallback in production.
affected = ["tests/safebox/attestd/test_accounts.py::" + n for n in (
    "test_data_call_binds_exact_raw6_and_prospective_home_without_claiming_custody",
    "test_data_login_exact12_is_staging_not_cli_session_ttl",
    "test_data_field_lineage_and_clock_mismatch_refused",
    "test_synthetic_context_change_after_connect_sends_zero_actual_socket_bytes",
    "test_private_v2_encoder_contains_only_bound_metadata_and_no_home_override",
    "test_missing_owner_holds_before_charter_or_helper_sideeffects",
    "test_version_installation_request_stays_unbound_and_status_is_held",
    "test_identity_data_cannot_pass_a_reversed_or_outside_owned_clock_bracket",
    "test_missing_native_identity_owner_is_held_instead_of_accepting_assumed_namespace",
    "test_constructed_or_mutated_binding_has_no_context_override_authority",
)]
scopes = (
    ("P6-PRODUCTION-ARCH-a61",arch),
    ("P6-PRODUCTION-NEW-a61",new),
    ("P6-SBOX-CLOCK-NEW-a61",clock),
    ("P6-IMAGE-CONTEXT25-a61",image),
    ("P6-SBOX-CLOCK-AFFECTED-a61",affected),
)
(base / "production-first-selector-packet.json").write_text(json.dumps({
    "source": json.loads((target/"manifest.json").read_text(encoding="utf-8"))["head"],
    "scope": "First actual composition/DATA controls and new CLOCK; affected context and real account-input behavior; no actual productionRole/P0/RO/target acceptance",
    "scopes": scopes,
},indent=2)+"\n",encoding="utf-8",newline="\n")
for label, chosen in scopes:
    subprocess.run([sys.executable,"-I",str(runner),"pytest",str(target),label,"B",*chosen],cwd=root,check=True)
