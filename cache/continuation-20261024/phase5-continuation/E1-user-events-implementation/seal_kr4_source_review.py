"""Source-only independent UserEvent review receipt. No project imports or tests."""

from __future__ import annotations

import ast
import hashlib
import json
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
WT = ROOT / ".claude/worktrees/codex-p5-e1-vocabulary"
HERE = Path(__file__).resolve().parent
PROPOSAL = HERE.parent / "E1-user-events-proposal/ownership-abi-proposal.json"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def pin(path: Path) -> dict[str, object]:
    return {"path": str(path), "sha256": sha(path), "bytes": path.stat().st_size}


def main() -> None:
    ready = HERE / "source-ready.json"
    assert sha(ready) == "9c0276d90b08ba1c35a473c6a386d69038983644fd2c6a36b13030c2ccf0b144"
    assert sha(PROPOSAL) == "133fcb397f1f358acd9c8fae01560cc5c1855c43076dd1648c7945db78c93f47"
    authority = json.loads(ready.read_text(encoding="utf-8"))
    pins = {}
    for relative, expected in authority["owned_pins"].items():
        assert sha(WT / relative) == sha(HERE / "source" / relative) == expected["sha256"]
        pins[relative] = expected["sha256"]
    source_path = WT / "src/trader_domain/user_events.py"
    test_path = WT / "tests/unit/execution/test_user_events.py"
    tree = ast.parse(source_path.read_text(encoding="utf-8"))
    test_tree = ast.parse(test_path.read_text(encoding="utf-8"))
    classes = {node.name: node for node in tree.body if isinstance(node, ast.ClassDef)}
    variants = ["OrderEvent", "AlgoEvent", "AccountEvent", "ConfigEvent", "MarginCallEvent", "TradeLiteHint", "ListenKeyExpired", "StreamState"]
    alias = next(node for node in tree.body if isinstance(node, ast.TypeAlias) and node.name.id == "UserEvent")
    alias_names = {node.id for node in ast.walk(alias.value) if isinstance(node, ast.Name)}
    assert set(variants) <= alias_names
    assert not alias_names - set(variants) - {"Annotated", "Field"}
    assert "Any" not in {node.id for node in ast.walk(tree) if isinstance(node, ast.Name)}
    assert not any(isinstance(node, ast.Import) for node in ast.walk(tree))
    imports = {node.module.split(".", 1)[0] for node in ast.walk(tree) if isinstance(node, ast.ImportFrom) and node.module is not None}
    assert imports == {"dataclasses", "enum", "typing", "pydantic", "trader_domain"}
    class_fields = {}
    for name, node in classes.items():
        fields = [item.target.id for item in node.body if isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name)]
        for item in node.body:
            if isinstance(item, ast.AnnAssign):
                assert item.value is None, (name, ast.dump(item))
        class_fields[name] = {"line": node.lineno, "fields_declared_here": fields}
    test_names = {node.name for node in test_tree.body if isinstance(node, ast.FunctionDef)}
    witness_names = [
        "test_user_event_union_has_eight_real_discriminated_variants",
        "test_every_event_field_is_required_closed_frozen_and_keyword_only",
        "test_documented_order_fields_keep_raw_execution_status_ids_and_distinct_times",
        "test_unknown_native_states_survive_beside_their_raw_text",
        "test_algo_child_absence_is_not_zero_execution_or_normal_store_adoption",
        "test_funding_only_account_delta_never_flattens_omitted_positions_or_books_a_flow",
        "test_changed_position_keeps_signed_native_values_and_unknown_fields",
        "test_config_symbol_and_mode_are_independent_partial_facts",
        "test_notifications_have_scope_and_observed_times_without_synthetic_financial_facts",
        "test_trade_lite_is_a_hint_without_confirmed_fill_or_cumulative_order_state",
        "test_local_stream_state_cannot_invent_a_native_time",
        "test_nullable_native_stamp_is_required_and_never_copied_from_other_times",
        "test_event_money_is_native_finite_decimal_without_coercion",
        "test_instrument_event_cannot_cross_listing_scope",
        "test_partial_account_and_config_rows_cannot_cross_their_parent_scope",
        "test_events_detach_scope_instrument_and_nested_changed_rows",
        "test_stream_close_information_is_detached_and_native_invariants_are_rechecked",
        "test_the_vocabulary_has_no_decoder_io_clock_or_state_application_stub",
    ]
    assert set(witness_names) <= test_names
    dependencies = [
        "src/trader_domain/venue_models.py", "src/trader_domain/exchange_models.py",
        "src/trader_domain/stream_seam.py", "src/trader_domain/venues.py",
        "src/trader_domain/contract_family.py",
    ]
    dependency_pins = {}
    for relative in dependencies:
        actual = sha(WT / relative)
        assert actual == authority["direct_dependency_pins"][relative]
        dependency_pins[relative] = actual
    receipt = {
        "status": "INDEPENDENT_SOURCE_REVIEW_CLOSED_NO_CONCRETE_ISSUES_FIRST_NATIVE_PENDING",
        "reviewer": "/root/kr4_review",
        "issues": [],
        "author_source_ready": pin(ready), "accepted_abi_proposal": pin(PROPOSAL),
        "owned_pins": pins, "direct_imported_dependency_pins": dependency_pins,
        "source_class_inventory": class_fields, "strict_eight_variants": variants,
        "reviewed_contracts": [
            {"contract": "Closed, frozen, strict typed partial native records", "source": "_EventRecord ConfigDict extra=forbid/frozen/strict/revalidate_instances=always; declared fields have no supplied defaults", "test": "test_every_event_field_is_required_closed_frozen_and_keyword_only"},
            {"contract": "Native E/T/o.T and real receiver stamps remain separate", "source": "EventStamp requires explicit received_mono_ns/received_utc_ns and nullable event_time_ms/transaction_time_ms; OrderEvent separately carries order_trade_time_ms; no clock/default/ordering calculation", "tests": ["test_documented_order_fields_keep_raw_execution_status_ids_and_distinct_times", "test_nullable_native_stamp_is_required_and_never_copied_from_other_times"]},
            {"contract": "Instrument/account scope integrity and detached nested values", "source": "VenueScope already enforces venue_of(segment); _InstrumentRecord reconstructs InstrumentKey using native constructor; instrument event and nested account/config rows compare exact parent segment. Existing revalidate_instances=always rebuilds supplied BaseModel records. CloseInfo exact native class is copied with dataclasses.replace and __post_init__ validation; initiator is explicitly typed.", "tests": ["test_instrument_event_cannot_cross_listing_scope", "test_partial_account_and_config_rows_cannot_cross_their_parent_scope", "test_events_detach_scope_instrument_and_nested_changed_rows", "test_stream_close_information_is_detached_and_native_invariants_are_rechecked"]},
            {"contract": "Financial data is provisional/native rather than adopted account truth", "source": "Money is strict finite Decimal, signed money retained for wallets/position/PnL/commission. Quantities/prices requiring nonnegative data use Nonnegative. AccountEvent tuple None differs from (), omitted positions never become flat and no equity/reference-flow/reconciled fields exist.", "tests": ["test_funding_only_account_delta_never_flattens_omitted_positions_or_books_a_flow", "test_changed_position_keeps_signed_native_values_and_unknown_fields", "test_event_money_is_native_finite_decimal_without_coercion"]},
            {"contract": "Order, algo and hint semantics are separate", "source": "OrderEvent preserves x/raw X/typed status/z/trade t/modification M, normal-store IDs and native order T. AlgoEvent keeps algo/child IDs and actual quantity/average observations independent. TradeLiteHint deliberately lacks cumulative/status/commission/fill-authority fields. No decoder/classifier/reconciler is claimed.", "tests": ["test_documented_order_fields_keep_raw_execution_status_ids_and_distinct_times", "test_unknown_native_states_survive_beside_their_raw_text", "test_algo_child_absence_is_not_zero_execution_or_normal_store_adoption", "test_trade_lite_is_a_hint_without_confirmed_fill_or_cumulative_order_state"]},
            {"contract": "Notifications/local lifecycle do not manufacture native finance or permissions", "source": "MarginCallEvent and ListenKeyExpired carry only explicit discriminator/stamp; no credentials/guessed margin/adoption. StreamState carries real transport observations and enforces both native E/T None; connected is not readiness. ConfigEvent stores independent nullable ac/ai facts, never capability or write permission.", "tests": ["test_notifications_have_scope_and_observed_times_without_synthetic_financial_facts", "test_local_stream_state_cannot_invent_a_native_time", "test_config_symbol_and_mode_are_independent_partial_facts"]},
        ],
        "local_primary_authority": {
            "PLAN": {**pin(ROOT / ".cache/p5-design/PLAN.md"), "reviewed_lines": [[665,665],[842,844],[1041,1061],[1124,1150],[2165,2179]]},
            "research_binance": {**pin(ROOT / "docs/research/binance.md"), "reviewed_lines": [[170,177],[233,233],[302,306],[398,398]]},
            "UM_account_partial_rules": {**pin(ROOT / ".cache/p5-design/binance-orders/src-um-user-data-streams.md"), "reviewed_lines": [[61,112]]},
            "CM_account_partial_rules": pin(ROOT / ".cache/p5-design/binance-orders/src-cm-user-data-streams.md"),
        },
        "source_tests_reviewed_named_witnesses": witness_names,
        "native_expected": {"cases": 133, "basis": "author's static selection only, not collection or execution by this reviewer", "actual_review_native_executions": 0},
        "explicit_acceptance_boundaries": [
            "This closes source review of two new pure event vocabulary paths only; it does not close E3 normalization, M5-55 event ordering/deduplication, reconciliation, account application, E9 private IO, or full E1/Phase5.",
            "Native UM commission n interpretation remains F20a debt; signed provisional amount does not book fees. CM ALGO_UPDATE/Trade Lite delivery and ai.j raw decoding are not asserted by typed constructors.",
            "Margin-call financial detail fields intentionally absent pending actual retained schema. A complete typed wake-up notification meets this bounded vocabulary proposal; no liquidation/account truth is invented.",
            "Exact three ListenKeyExpired SCOPE-STREAM type-only occurrences and VenueEvents iterator integration remain ROOT-owned metadata/source follow-up. No runtime stream/signing/transport grant is supplied by this review.",
            "Strict constructors reject extra fields; future real raw parser tolerance/normalization must be implemented separately, not inferred from this internal normalized schema.",
            "Test vectors are documentation-shaped internal values, not raw decoder or LIVE exchange-capture proof. First immutable native module run remains pending.",
        ],
        "actions": {"project_imports": 0, "tests": 0, "native": 0, "Docker": 0, "Git": 0, "tracked_edits": 0, "docs_edits": 0},
    }
    for relative, expected in pins.items():
        assert sha(WT / relative) == expected
    target = HERE / "kr4-source-review.json"
    target.write_text(json.dumps(receipt, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
    print(json.dumps({"receipt": str(target), "sha256": sha(target), "issues": [], "owned_pins": pins}))


if __name__ == "__main__":
    main()
