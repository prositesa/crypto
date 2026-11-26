"""Joined finite-policy/diagnostic metadata over retained V11 workflow bodies."""

from __future__ import annotations

# ruff: noqa: INP001, SLF001 -- Existing reviewed metadata reader APIs, no product imports.
import ast
import hashlib
import json
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Mapping
    from types import ModuleType

C = Path("C:/Users/NSDAA/CRYPTO")
A = Path(__file__).resolve().parent
V11 = C / ".cache/integration/p6-default-native-control-01a20b61/v11-current-tls-preparation"
HEAD = "942cbbdfbf89c096afd2d7f4c6aba212b04dce2f"
RESTART_BASE = "02c0f397e9075ca959c5da71d3ee2c9a992db608"
SNAPSHOT_HEAD = "1d414df5f003698a85dfcda1c3bab313111f431a"
B626 = "b626eb91cb6e657fea0d9871f1293f17b4a2c55c"
J7244 = "7244bf96c0a0ce6118f1a9a4d0ef28aaa0278f16"
TREE = "2db09aa4dadb45c22755cad58df486c464f74c0d"
PRIOR = "f99d808823af9dee0fb42087750a4c61468a75c6"
D8 = "d8cb624bfdff848db595d3443a4a5ab5972a046c"
J4177 = "4177bbdd76ff12f96cd73d9d571ddc1b2375c95e"


def _require(ok: object, message: str) -> None:
    if not ok:
        raise RuntimeError(message)


def _object(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_bytes())
    if not isinstance(value, dict):
        raise TypeError("Actual metadata object required")
    return value


def load_retained(filename: str, name: str) -> ModuleType:
    """Read only a bound retained workflow module, without editing its original bytes."""
    import importlib.util  # noqa: PLC0415 -- Original CACHE module loading seam.
    import sys  # noqa: PLC0415 -- Original CACHE module loading seam.

    binding = _object(A / "BINDINGS.json")
    path = V11 / filename
    _require(
        hashlib.sha256(path.read_bytes()).hexdigest() == binding["retained_files"][filename],
        "Retained original workflow changed",
    )
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError("Retained original workflow unavailable")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def _pinned(reference: Mapping[str, Any]) -> dict[str, Any]:
    path = Path(reference["path"])
    _require(
        hashlib.sha256(path.read_bytes()).hexdigest() == reference["sha256"], "Metadata changed"
    )
    return _object(path)


def _verify_joined_paths(
    source: Path,
    tree: Mapping[str, object],
    base_tree: Mapping[str, object],
    binding: Mapping[str, Any],
    legacy: ModuleType,
) -> None:
    finite = _pinned(binding["finite_policy_guard"])
    diagnostic = _pinned(binding["page_diagnostic_guard"])
    historical_rows = {**finite["source_after_sha256"], **diagnostic["source_after_sha256"]}
    snapshot = _pinned(binding["public_snapshot_guard"])
    _require(
        snapshot["base"] == B626
        and snapshot["original_custody_predicate_AST_exact_at_links1"] is True
        and snapshot["original_changed_predicate_AST_exact_for_accepted_snapshots"] is True
        and snapshot["original_restart_loop_inverse_exact_same_deadline_drain_sleep"] is True,
        "Actual narrow public snapshot context changed",
    )
    for name, pin in historical_rows.items():
        _require(
            hashlib.sha256(legacy._git(source, "show", B626 + ":" + name)).hexdigest() == pin,
            "Historical finite-policy/source7 input changed",
        )
    unicode = _pinned(binding["unicode_guard"])
    adoption = _pinned(binding["unicode_adoption"])
    _require(
        unicode["base"] == adoption["base"] == SNAPSHOT_HEAD
        and adoption["head"] == RESTART_BASE
        and adoption["source_after_sha256"] == unicode["current_sha256"]
        and adoption["outside3_non_docs_mode_objects_held"] is True
        and unicode["all_objects_modes_outside_source3_and_owned_docs_held"] is True,
        "Actual original-domain Unicode source3 context changed",
    )
    restart = _pinned(binding["restart_guard"])
    _pinned(binding["restart_review"])
    _require(
        restart["base"] == RESTART_BASE
        and restart["fixture_whole_AST_inverse_helper_factor_plus_SO_REUSEADDR_only"] is True
        and restart["control_whole_bytes_inverse_FIXTURE_SHA_only"] is True
        and restart["all_outside_source3_and_owned_docs_objects_modes_held"] is True,
        "Actual bounded listener restart source3 changed",
    )
    current_rows = {
        **historical_rows,
        **snapshot["source_after_sha256"],
        **unicode["current_sha256"],
        **restart["source_after_sha256"],
    }
    _require(
        finite["base"] == diagnostic["base"] == J7244
        and finite["portal_inverse_constants_only_all_other_AST_exact"] is True
        and diagnostic["whole_fixture_inverse_status_try_to_original_assert_AST_exact"] is True
        and diagnostic["whole_control_inverse_single_FIXTURE_SHA256_AST_exact"] is True,
        "Actual bounded finite-policy/diagnostic source inputs changed",
    )
    _require(
        {
            name: row
            for name, row in tree.items()
            if not name.startswith("docs/") and name not in current_rows
        }
        == {
            name: row
            for name, row in base_tree.items()
            if not name.startswith("docs/") and name not in current_rows
        },
        "Joined source outside ten actual returned paths changed",
    )
    for name, pin in current_rows.items():
        _require(
            hashlib.sha256((source / name).read_bytes()).hexdigest() == pin,
            "Current returned source7 plus Unicode3 changed",
        )


def verify_ready(source: Path, before: Mapping[str, Any]) -> None:
    """No formal-phase predicate; original current source/artifact/qualification facts only."""
    binding = _object(A / "BINDINGS.json")
    hold = _object(A / "PREPARATION-HOLD.json")
    _require(
        hold.get("actual_retirement_result_supplied") is True,
        "Original courier retirement-result field missing or false",
    )
    _require(
        before["head"] == HEAD == binding["head"]
        and before["tree"] == TREE == binding["tree"]
        and not before["status_porcelain"]
        and source.resolve() == Path(binding["source"]).resolve(),
        "Exact clean joined finite-policy/diagnostic carrier required",
    )
    previous = load_retained("component_ready.py", "p6_s17_retained_ready")
    old_binding = _pinned(binding["retained_binding"])
    prior = previous._retained()
    legacy = prior._retained()
    legacy._verify_retained_v8()
    tree, old_tree = legacy._tree(source, HEAD), legacy._tree(source, PRIOR)
    base_tree = legacy._tree(source, J7244)
    _verify_joined_paths(source, tree, base_tree, binding, legacy)
    joined = _pinned(binding["source4_join"])
    adoption = _pinned(binding["current_adoption"])
    _require(
        adoption["before"] == D8 and adoption["outside4_nonDocs_exact"] is True,
        "Actual budget/loader source adoption changed",
    )
    fixture_adoption = _pinned(binding["fixture_adoption"])
    _require(
        fixture_adoption["base_source"] == J4177
        and fixture_adoption["outside3_nonDocs_exact"] is True,
        "Actual pure-constructor fixture adoption changed",
    )
    rows = {
        **joined["source4_sha256"],
        **adoption["source4_sha256"],
        **fixture_adoption["source3_sha256"],
    }
    previous_tree = legacy._tree(source, J4177)
    fixture_changed = set(fixture_adoption["source3_sha256"])
    _require(
        {
            name: row
            for name, row in base_tree.items()
            if not name.startswith("docs/") and name not in fixture_changed
        }
        == {
            name: row
            for name, row in previous_tree.items()
            if not name.startswith("docs/") and name not in fixture_changed
        },
        "Current source outside exact pure-constructor/source3 adoption changed",
    )
    d8_tree = legacy._tree(source, D8)
    changed = set(adoption["source4_sha256"]) | fixture_changed
    _require(
        {
            name: row
            for name, row in base_tree.items()
            if not name.startswith("docs/") and name not in changed
        }
        == {
            name: row
            for name, row in d8_tree.items()
            if not name.startswith("docs/") and name not in changed
        },
        "Current source outside the exact budget2/loader2 adoption changed",
    )
    _require(
        joined["carrier_before"] == PRIOR and joined["nonDocs_outside4_exact"] is True,
        "Actual SOURCE4 join evidence changed",
    )
    _require(
        {
            name: row
            for name, row in base_tree.items()
            if not name.startswith("docs/") and name not in rows
        }
        == {
            name: row
            for name, row in old_tree.items()
            if not name.startswith("docs/") and name not in rows
        },
        "Current source outside exact SOURCE4 changed",
    )
    for name, pin in rows.items():
        _require(
            hashlib.sha256(legacy._git(source, "show", J7244 + ":" + name)).hexdigest() == pin,
            "Retained7244 SOURCE4 input changed",
        )
    # Old scoped reviews retain their true old heads. For overlapping SOURCE4,
    # match that review to the actual f99 Git object, never relabel it current C0.
    for prefix, expected_head in (
        ("tls_review", previous.TLS_HEAD),
        ("keys_review", previous.KEYS_HEAD),
        ("consumer_review", PRIOR),
    ):
        review = previous._pinned(
            Path(old_binding[prefix + "_path"]), old_binding[prefix + "_sha256"]
        )
        _require(
            review["actual_head"] == expected_head
            and review["status"] == "ACTUAL_SOURCE_CLOSED0_IN_STATED_SCOPE"
            and review["actual_source_closed0_in_stated_scope"] is True
            and review["findings"] == [],
            "Retained scoped source review changed",
        )
        for name, pin in review["source_sha256"].items():
            raw = (
                legacy._git(source, "show", PRIOR + ":" + name)
                if name in rows
                else (source / name).read_bytes()
            )
            _require(hashlib.sha256(raw).hexdigest() == pin, "Retained reviewed input changed")
    proof = _pinned(binding["source17_context"])
    _require(
        proof["owner_original_ast_inverse_exact"] is True
        and proof["old_validator_ast_exact_except_optional_wrapper"] is True
        and proof["issuer_transition_all_original_guards_and_order_ast_exact"] is True
        and all(
            hashlib.sha256(legacy._git(source, "show", D8 + ":" + name)).hexdigest() == pin
            for name, pin in proof["source_pins"].items()
            if name != "tests/unit/deploy/test_portal_tls_observations.py"
        ),
        "Actual SOURCE4 bounded context proof differs",
    )
    current = ast.parse((source / "deploy/router/portal_tls.py").read_bytes())
    old = ast.parse(legacy._git(source, "show", PRIOR + ":deploy/router/portal_tls.py"))

    def reply(module: ast.Module) -> str:
        return ast.dump(
            next(
                n
                for n in module.body
                if isinstance(n, ast.FunctionDef) and n.name == "validate_reply"
            ),
            include_attributes=False,
        )

    _require(reply(current) == reply(old), "Actual canonical TLS reply validator changed")
    # This retained proof's whole caller equality is its real D8 input, not a
    # claim that the newly changed caller is byte-identical to the old one.
    # Current bounded changes are separately bound to the actual returned bytes.
    budget = _pinned(binding["budget_guard"])
    loader = _pinned(binding["loader_delivery"])
    _require(
        budget["base"] == D8
        and budget["whole_product_AST_inverse_exact"] is True
        and budget["all_previous_test_AST_held"] is True
        and all(rows[name] == pin for name, pin in budget["source2"].items())
        and all(
            hashlib.sha256(legacy._git(source, "show", J4177 + ":" + name)).hexdigest() == pin
            for name, pin in loader["source2"].items()
        )
        and loader["current_product_byteexact_control"] is True,
        "Current bounded budget/loader input proof changed",
    )
    fixture = _pinned(binding["fixture_guard"])
    _require(
        all(rows[name] == pin for name, pin in fixture["source3"].items())
        and fixture["constructor_whole_source_bytes_exact_except_function_name"] is True
        and fixture["constructor_AST_all19_values_and_types_exact"] is True
        and fixture["all_other_fixture_module_AST_inverse_exact"] is True
        and fixture["control_whole_bytes_inverse_exact_fixture_pin_only"] is True
        and fixture["exports_dataset_schema_financial_budgets_unchanged"] is True,
        "Actual preserved pure-constructor source context changed",
    )
    legacy._verify_cleanup_and_default_witness(source, d8_tree, old_binding)
    prior._verify_cwd(source, old_binding)
    previous._verify_retained_required_a(legacy, old_binding)
    previous._verify_current_build(tree, old_binding)
    previous._verify_actual_artifact_consumer(source)
    _verify_current_qualification(legacy, before, binding)
    success = _pinned(binding["ddb_success"])
    cleanup = _pinned(binding["ddb_official_cleanup"])
    _require(
        success["actual_result"]["head"] == RESTART_BASE
        and success["actual_result"]["exit"] == 0
        and success["actual_result"]["source_held"] is True
        and success["actual_result"]["tool_source_held"] is True
        and success["namespace_removed"] is True
        and success["all15_absent"] is True
        and success["DATA_original_attributes_and_legacy4_verified"] is True
        and success["pending_durability"] is False
        and success["runner_lock_record_unchanged"] is True
        and success["cleanup_only"] is True
        and cleanup["incident_head"] == RESTART_BASE
        and cleanup["original_q_cleanup"] is True
        and cleanup["actual_success_sha256"] == binding["ddb_success"]["sha256"]
        and cleanup["owned_frozen_removed"] is True
        and not Path(cleanup["path"]).exists(),
        "Actual ddb custody/owned cleanup is not complete",
    )


def _verify_current_qualification(
    prior: ModuleType, before: Mapping[str, Any], binding: Mapping[str, Any]
) -> None:
    result = _pinned(binding["current_qualification"])
    process = _pinned(binding["current_pg_process"])
    stdout_ref = binding["current_pg_stdout"]
    stdout = Path(stdout_ref["path"]).read_bytes()
    _require(hashlib.sha256(stdout).hexdigest() == stdout_ref["sha256"], "Current raw PG changed")
    q = prior._load(C / "_wf/claude-85437152/qualify.py", "p6_s17_original_qualify_metadata")
    text = stdout.decode("utf-8")
    _require(
        result["head"] == HEAD
        and result["base"] == RESTART_BASE
        and result["before"]["tree"] == before["tree"]
        and result["leg"] == "A"
        and result["target"] == "x86"
        and result["required"] == binding["current_required"]
        and result["exit"] == result["pregate_exit"] == 0
        and result["status"] == "NOT_REQUIRED"
        and result["leg_launched"] is False
        and result["identity"] == "PROVEN_CLEAN_AND_UNCHANGED"
        and result["worktree_removed"] is True
        and process["terminal"] is True
        and process["exit"] == 0
        and "PREGATE GREEN (static)." in text
        and q.receipt.selected_scope(text, "B", native=False) == binding["current_B"]
        and q.receipt.selected_scope(text, "A", native=False) == result["required"]
        and q.receipt.selected_scope(text, "A", native=False) == binding["current_required_A"]
        and q.receipt.unchanged(result["before"], result["after"]),
        "Actual current original full PG/required A source evidence changed",
    )


def project_timing(summary: Mapping[str, object]) -> dict[str, object]:
    retained = load_retained("native_timing_projection.py", "p6_s17_retained_timing")
    result: dict[str, object] = retained.project_timing(summary)
    result["source17"] = {
        "owner_observations": retained._raw(summary, (*retained._OWNER, "observations")),
        "cancel_observations": retained._raw(summary, (*retained._CANCEL, "observations")),
        "production_budgets": retained._raw(summary, (*retained._DEFAULT, "production_budgets")),
        "owner_production_budgets": retained._raw(
            summary, (*retained._OWNER, "production_budgets")
        ),
        "cancel_production_budgets": retained._raw(
            summary, (*retained._CANCEL, "production_budgets")
        ),
        "isolated_duration": "UNMEASURED_NOT_DERIVED_FROM_OWNER_WATCH",
        "limits": [
            "Readback confirmation follows worker reap/drain/FD retirement, not exact child fsync.",
            "Portal transfer entry is an after-fork upper endpoint, not exact birth.",
            "recording_failed or missing endpoints remain unmeasured; overhead is unisolated.",
        ],
    }
    return result
