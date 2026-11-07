"""Static reference qualification only. No imported/executed subject code."""
import ast
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path("C:/Users/NSDAA/CRYPTO")
Q = Path(__file__).resolve().parent
MAIN = "deedbd646a540398b0e1fda1b801ee7fe6a13414"
SOURCE = "01634547d15b6be1d7cfd17d9415ac8fa70a0fab"
PAPER = "6bbd6e684448c1f6e95983d56b5c40046b8be745"
PIN = "9af100d6822da7d2d0291a906c730ef172284ee2"
files = {}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def anchor(path, *names, ref=MAIN):
    key = f"{ref}:{path}"
    if key not in files:
        if ref == "primary":
            data = (Q / "primary" / path).read_bytes()
            blob = None
        else:
            data = subprocess.run(["git", "show", key], cwd=ROOT, check=True, capture_output=True).stdout
            blob = subprocess.run(["git", "rev-parse", key], cwd=ROOT, check=True, capture_output=True).stdout.decode("ascii").strip()
        files[key] = {"ref": PIN if ref == "primary" else ref, "path": path,
                      "file_sha256": digest(data), "git_blob": blob, "nodes": {}, "_text": data.decode("utf-8")}
    record = files[key]
    nodes = [n for n in ast.walk(ast.parse(record["_text"]))
             if isinstance(n, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and n.name in names]
    assert set(names) == {n.name for n in nodes}, (path, set(names) - {n.name for n in nodes})
    result = []
    lines = record["_text"].splitlines()
    for node in sorted(nodes, key=lambda n: n.lineno):
        start = min([node.lineno] + [d.lineno for d in getattr(node, "decorator_list", [])])
        qualified = {"name": node.name, "start": start, "end": node.end_lineno,
                     "ast_sha256": digest(ast.dump(node, include_attributes=False).encode("utf-8")),
                     "source": "\n".join(lines[start - 1:node.end_lineno])}
        record["nodes"][f"{node.name}:{start}"] = qualified
        result.append({"ref": record["ref"], "path": path, "node": node.name,
                       "start": start, "end": node.end_lineno, "ast_sha256": qualified["ast_sha256"]})
    return result


def hb(path, *names):
    return anchor(path, *names, ref="primary")


TRACKER = "hummingbot/connector/client_order_tracker.py"
FLIGHT = "hummingbot/core/data_type/in_flight_order.py"
EXCHANGE = "hummingbot/connector/exchange_py_base.py"
HBTEST = "test/hummingbot/connector/test_client_order_tracker.py"
MACHINE = "src/trader_domain/exec_machine.py"
OMSTEST = "tests/unit/execution/test_order_table.py"
FILLTEST = "tests/unit/execution/test_oms_fills.py"
RATE = "src/trader/execution/rate.py"
RATETEST = "tests/unit/execution/test_rate_governor.py"
PLAN = "src/trader_domain/exec_plan.py"
PLANTEST = "tests/unit/execution/test_plan.py"
rows = []


def case(id_, subject, foreign, native, source_difference, disposition="REFERENCE_ONLY", debt=None):
    rows.append({"id": id_, "subject": subject, "disposition": disposition,
                 "upstream_primary_anchors": foreign, "actual_native_anchors": native,
                 "measured_source_comparison": source_difference,
                 "native_evidence": "STATIC_SOURCE_AND_WHOLE_NAMED_TEST_BODIES_ONLY; NO RUN IN THIS AUDIT",
                 "remaining_capture_or_acceptance": debt or "Qualify existing native owner/integration and authoritative gates on the exact eventual merged source; no new source change or duplicate test requested by this reference delivery."})


case("HB01", "ACK and status completion are distinct from fill facts",
     hb(EXCHANGE, "_place_order_and_process_update") + hb(TRACKER, "_process_order_update", "process_trade_update") +
     hb(HBTEST, "test_process_order_update_trigger_completed_event_and_not_fill_event"),
     anchor(MACHINE, "_without_snapshot", "_candidate") + anchor(OMSTEST, "test_o4_native_new_acknowledges_but_does_not_fill") +
     anchor("tests/unit/adapters/binance/test_parse_trade.py", "test_place_average_and_executed_quantity_are_not_a_fill_snapshot"),
     "Upstream OPEN status is separate from TradeUpdate; upstream FILLED status may complete after a five-second trade-fill wait even with incomplete fill information. Native accepted/async status never fabricates a VenueFill; aggregate REST evidence is not a durable fill. Retain native stricter financial boundary.")

case("HB02", "Client/exchange identity and scope",
     hb(FLIGHT, "update_with_order_update", "update_with_trade_update", "get_exchange_order_id") +
     hb("test/hummingbot/core/data_type/test_in_flight_order.py", "test_update_with_order_update_client_order_id_mismatch"),
     anchor(MACHINE, "_scope", "_order_snapshot", "_native") + anchor(OMSTEST, "test_scope_family_client_and_native_identity_mismatches_refuse"),
     "Upstream accepts identity when either client or exchange ID matches and retains an exchange-ID wait. Native additionally binds exact book/venue/segment/instrument/family/client and the existing exchange ID. Never transplant matching-DTO/ID as runtime or actor authority.")

case("HB03", "Partial fills, cumulative quantity and incremental protection",
     hb(FLIGHT, "update_with_trade_update") + hb("test/hummingbot/core/data_type/test_in_flight_order.py", "test_update_with_trade_update_multiple_trade_updates"),
     anchor(MACHINE, "_fills", "_candidate") + anchor(OMSTEST, "test_o5_o6_fills_are_cumulative_and_protection_uses_only_the_new_delta") +
     anchor(FILLTEST, "test_partial_fill_commits_order_fill_ledger_audit_and_outbox"),
     "Upstream accumulates unique trade amounts and quote values. Native quantity is monotone, protects only the positive delta, and durable OMS commits order/fill/reservation/audit/outbox together. Existing tests are original native DATA/SQL fixtures, not evidence imported from Hummingbot.")

case("HB04", "Duplicate trade and conflicting repeated trade identity",
     hb(FLIGHT, "update_with_trade_update") + hb("test/hummingbot/core/data_type/test_in_flight_order.py", "test_update_with_trade_update_duplicate_trade_update"),
     anchor("src/trader/execution/oms.py", "_same_fill", "_duplicate_fill", "_commit_new_fill") +
     anchor(FILLTEST, "test_identical_fill_does_not_duplicate_any_effect", "test_existing_native_trade_id_conflict_rolls_back", "test_same_native_trade_with_later_receive_stamp_is_idempotent"),
     "Upstream in-memory order_fills skips an existing trade ID. Native durable duplicate compares economic identity/quantity/price/commission/event time, preserves original effects, and rejects conflicts with no writes. Later receipt time alone does not create a new economic fill.")

case("HB05", "Late fill, fill after cancel, and retained tracking",
     hb(TRACKER, "all_fillable_orders", "stop_tracking_order", "process_order_not_found") + hb(HBTEST, "test_lost_orders_returned_in_all_fillable_orders"),
     anchor(MACHINE, "_terminal_step", "_fills") + anchor(OMSTEST, "test_o18_late_absent_order_is_adopted_protected_and_incident_marked", "test_o19_other_terminal_states_do_not_regress_but_late_fill_still_needs_protection"),
     "Upstream makes cached/lost orders fillable; the cache has a 30-second TTL. Native terminal records retain terminal state while a newly observed positive fill delta still requires protection and incident handling; ABSENT has its distinct late-adoption rule. A TTL does not bound exchange liability.",
     debt="Existing STREAM raw reception boot/lifetime/native consumer and Source/receiver acceptance remain separately OPEN; original missing-producer trace and Source016 review are reused below. This reference is not a completed stream-to-ledger or cover-install proof.")

case("HB06", "Pending cancellation and cancel/fill race",
     hb(EXCHANGE, "_execute_order_cancel_and_process_update"),
     anchor(MACHINE, "_local", "_native_step") + anchor(OMSTEST, "test_o10_cancel_records_pending_without_changing_native_order_state", "test_o11_o12_fill_wins_cancel_race_and_terminal_cancel_keeps_executed_quantity", "test_o13_unknown_cancel_result_never_infers_cancel_or_absence"),
     "Upstream chooses CANCELED vs PENDING_CANCEL according to connector synchrony. Native pending_op is separate from exchange state; native fill wins the race and a canceled outcome retains executed quantity. An unknown cancel cannot invent cancellation or absence.")

case("HB07", "Out-of-order facts and conflicting native sources",
     hb(FLIGHT, "update_with_order_update", "update_with_trade_update"),
     anchor(MACHINE, "_older", "_conflicting_step", "_remember") + anchor(OMSTEST, "test_q_r_s_priority_applies_at_equal_native_order_time", "test_older_positive_fill_is_protected_while_conflicting_state_stays_unknown") +
     anchor("tests/unit/execution/test_oms_properties.py", "test_op1_normal_order_terminal_monotone_and_absence_rules", "test_op1_literal_q_over_r_over_s_and_unknown_status_laws"),
     "Upstream stores the incoming update state and timestamp directly in the inspected method. Native already implements exchange-time comparison, literal Q>R>S tie priority, monotone quantity and uncertain/verify consequences; positive stale fills remain protected. This is a source difference, not a newly established defect in either complete runtime.")

case("HB08", "REST/WS disagreement and missing fill details",
     hb(EXCHANGE, "_update_order_status", "_update_lost_orders_status") + hb(TRACKER, "_process_order_update"),
     anchor("src/trader/execution/oms.py", "_stream_fill") + anchor(FILLTEST, "test_aggregate_rest_evidence_is_not_synthesized_into_a_fill") +
     anchor(OMSTEST, "test_provisional_stream_deadline_is_not_extended_by_more_stream_events", "test_untimed_compatible_stream_does_not_erase_stronger_query_provenance"),
     "Upstream polls fills then status and waits briefly for trade events on filled status. Native distinguishes provisional stream facts, genuine per-trade evidence and independent query provenance. Never copy a timeout-completion convention into FULL financial or protection authority.",
     debt="Native STREAM producer/lifetime/boot join and QUERY earliest authenticated historical first-reception producer are existing OPEN work. Source156 implementation is present on its unmerged branch; absence from frozen main is not treated as absence of delivered source.")

case("HB09", "Not-found and lost-order counters",
     hb(TRACKER, "process_order_not_found") + hb(HBTEST, "test_process_order_not_found_exceeded_limit"),
     anchor(MACHINE, "_absence_cutoff", "_two_not_found", "_absence_reads", "_absence") +
     anchor(OMSTEST, "test_absence_requires_horizon_and_two_distinct_reads_at_least_one_second_apart", "test_missing_coverage_or_cursor_never_proves_absence", "test_absence_does_not_borrow_binance_not_found_for_other_venues"),
     "Upstream converts an active order to FAILED/lost after a configurable not-found count. Native absence is Binance-specific and requires horizon/cursor/coverage, two qualified not-found reads separated by at least one second, current clear open/all orders/trades and unchanged position; entry quarantine is retained.",
     debt="Full actual native ABSENT cursor/horizon/two-read/quarantine production chain remains OPEN, as already recorded by Root. No counter or new interpretation closes it.")

case("HB10", "Retry, expiry, restart and loss of local tracking",
     hb(TRACKER, "restore_tracking_states", "stop_tracking_order", "process_order_not_found") + hb(FLIGHT, "get_exchange_order_id"),
     anchor(MACHINE, "_local", "apply_evidence") + anchor(OMSTEST, "test_o2_local_refusal_or_restart_without_tx2_is_not_sent", "test_o9_indeterminate_and_state_conflict_freeze_without_reservation_release", "test_o13_unknown_cancel_result_never_infers_cancel_or_absence"),
     "Upstream restore/cache/ID-wait behavior is useful as a case inventory only. Native CREATED without TX2 and SENT/unresolved have different recovery rules. Neither retry delay, deadline, lost tracking nor cache expiry grants a send/re-send, release, settled absence or native runtime admission.",
     debt="Root owns the measured SYSTEM held-Writer startup recovery remedy and its actual actor/native journal validation; original-algorithm async seam/default/factory/whole acceptance remain separate work. This reference adds no recovery implementation.")

case("HB11", "Weighted linked limits and account/venue budget scope",
     hb("hummingbot/core/api_throttler/async_throttler.py", "within_capacity") + hb("hummingbot/core/api_throttler/async_request_context_base.py", "acquire") +
     hb("test/hummingbot/core/api_throttler/test_async_throttler.py", "test_within_capacity_pool_weighted_tasks", "test_get_related_limits"),
     anchor(RATE, "admit", "record_response", "record_throttle", "_admission_inputs") +
     anchor(RATETEST, "test_venue_weight_pools_are_independent", "test_weight_refund_restores_capacity_once", "test_order_cap_rolls_back_weight_admission", "test_429_protects_only_and_418_stops_everything", "test_core_reduce_pools_are_per_venue_and_need_weight_bearing_protect") +
     anchor("tests/unit/adapters/okx/test_public_reads.py", "test_every_endpoint_pool_has_own_documented_capacity_and_rolling_boundary"),
     "Upstream linked endpoint/pool weights and rolling windows are reference cases. Native already has explicit venue routes, original adapter endpoint pools, once-only admission/refund/response tickets, header reconciliation, PROTECT and CORE_REDUCE caps. Native governor alone is per venue; this audit does not claim that it proves every deployed account/IP sharing boundary.",
     debt="Existing DATA/ManualClock budget tests do not prove deployed account/IP shared budgets, real-time contention or API weights. Current official exchange weight/cost/provenance and real native actor/gate checks remain required before changing policy. No new generic scheduler or retry adopted.")

case("HB12", "Price/size precision, limits, and quantization",
     hb("hummingbot/connector/derivative/binance_perpetual/binance_perpetual_derivative.py", "_format_trading_rules"),
     anchor(PLAN, "_rounded", "cap_price", "_quantity") + anchor(PLANTEST, "test_price_cap_rounds_inward_and_refuses_opposite_price_outside_it", "test_limit_entry_filters_refuse_below_minimum_and_accept_the_exact_bound", "test_limit_entry_uses_limit_filters_not_market_lot_size", "test_seven_captured_contract_filter_and_identity_plan_goldens"),
     "Upstream TradingRule/ConnectorBase quantizers use Decimal increments and size/price flooring; Binance parses LOT_SIZE/PRICE_FILTER/MIN_NOTIONAL. Native already has explicit precision context, directional inward price caps, separate market-vs-limit quantity filters and exact min/max/notional bounds. Preserve native side/contract semantics; no universal flooring transplant.")

case("HB13", "Contract units and OKX value multiplier",
     hb("hummingbot/connector/derivative/okx_perpetual/okx_perpetual_derivative.py", "_format_amount_to_size", "_format_size_to_amount", "_format_trading_rules"),
     anchor("src/trader/adapters/okx/parse_instruments.py", "parse_instrument") + anchor("tests/unit/adapters/okx/test_public_reads.py", "test_contract_value_is_exact_product_with_host_decimal_precision_irrelevant") +
     anchor("tests/unit/adapters/okx/test_trade_face.py", "test_m18_3_sz_is_sent_in_contracts_never_in_coins") +
     anchor("tests/unit/domain/test_contract_family.py", "test_an_inverse_notional_is_contracts_times_contract_size_in_usd_whatever_the_price"),
     "Pinned Hummingbot OKX uses ctVal for _contract_sizes and translates base amount/contract size. Native OKX deliberately retains contract quantity and exact ctVal*ctMult value; inverse contracts use original contract-size notional. These are distinct native units, not interchangeable DTO field names. Reuse Root CCXT unit comparison; no duplicate 60-row audit or alleged new defect.")

case("HB14", "Actual fill fees vs selected model/observed fee provenance",
     hb("hummingbot/connector/derivative/binance_perpetual/binance_perpetual_derivative.py", "_all_trade_updates_for_order") +
     hb("hummingbot/connector/derivative/okx_perpetual/okx_perpetual_derivative.py", "_parse_trade_update", "_update_trading_fees"),
     anchor("src/trader/execution/oms.py", "_stream_fill", "_same_fill") +
     anchor("tests/unit/risk/test_paper_fee_model.py", "test_nonzero_declared_model_rates_remain_real_math_operands", "test_model_time_or_rate_mismatch_closes_evaluator_and_independent_verifier", "test_pair_absent_none_age_stays_closed_without_a_default_or_model_fallback") +
     anchor("src/trader/store/repos/paper_risk.py", "_configuration_origins", ref=PAPER),
     "Upstream fill parsing carries per-trade commission asset/amount (OKX negates venue fee sign); its OKX fee-table updater is pass at this pin. Native actual fill records retain original commission/asset separately from selected/observed risk fee inputs. Delivered unmerged PAPER149 binds complete selected fee policy to actual financial root; never substitute upstream cached/default rates or treat PAPER model fees as observed exchange evidence.",
     debt="Reuse exact PAPER6bbd OPEN3 integrated review: optional-config financial-read cause, bounded foreign-work association and positive-origin fixture concerns remain separately accounted. UID causal controls/Root disposition supersede this snapshot when delivered; all native configured acceptance/genesis/default/factory and phase gate debt remains explicit. No claim that unmerged implementation is absent.")

not_selected = [
    ("HB15", "Install/import Hummingbot runtime, connectors, signer/wallet graph or second OMS/risk/ledger", "No required native behavior change was established by this reference comparison. Dependency/source/runtime installation is outside the amendment and file lease."),
    ("HB16", "Use lost-count/cache TTL/retry/ID timeout as absence, cancellation, safe retry or reservation-release authority", "Conflicts with existing structured native absence, durable UNKNOWN, dispatch and quarantine contracts."),
    ("HB17", "Replace native deadline/Clock/PROTECT governor with upstream FIFO/wall-clock polling", "Linked weights are reference cases only; inspected upstream time.time/asyncio polling and cache timing do not implement native custody, bounded product budgets or risk priorities."),
    ("HB18", "Adopt upstream fee defaults/contract conversions/precision as a universal native policy", "Fees, unit families, original ctMult, side direction, original exchange provenance and complete selected configuration must retain their native owners."),
    ("HB19", "Expand into later market-making, TWAP/backtest/optimizer/agent or new exchange work", "Later scope and new agent-engine amendments are not a lease for this P5 reference deliverable."),
]
for id_, subject, why in not_selected:
    rows.append({"id": id_, "subject": subject, "disposition": "NOT_SELECTED", "reason": why,
                 "native_evidence": "NO IMPLEMENTATION OR RUNTIME ADOPTION REQUESTED"})

qualification = json.loads((Q / "PLAN_QUALIFICATION_E11.json").read_text(encoding="utf-8"))
plan_now = digest((ROOT / ".cache/p5-design/PLAN.md").read_bytes())
assert plan_now == "d89bdc11cbe75db335600f370718db711addc1f9de7547673d20bbfba7db30b2", plan_now
brain_now = digest((ROOT / ".cache/brain-design/PLAN.md").read_bytes())
assert brain_now == "0b990ed7e9893675b4855a37992e328b795a8c2efad1e03d796a7762717dd216", brain_now

for record in files.values():
    record.pop("_text")
    record["nodes"] = sorted(record["nodes"].values(), key=lambda n: n["start"])
native_manifest = {"kind": "STATIC_IMMUTABLE_SOURCE_AND_ORIGINAL_TEST_NODE_QUALIFICATION", "files": list(files.values()),
                   "executed_tests": False, "executed_foreign_code": False}
(Q / "SOURCE_NODE_MANIFEST.json").write_bytes((json.dumps(native_manifest, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))
counts = Counter(r["disposition"] for r in rows)
output = {
    "status": "INITIAL_REFERENCE_DELIVERY_COMPLETE_SOURCE_ONLY",
    "assistant": "Codex /root/e11_takeover", "canonical_handoff_claim": "ffe7b7401ba6e0d49edc9801ad7702cbeb79454b",
    "created_utc": datetime.now(timezone.utc).isoformat(),
    "scope": "HUMMINGBOT-20261108 P5 only; reference qualification, no product/source/runtime adoption",
    "current_plan_sha256": plan_now, "current_brain_plan_sha256": brain_now,
    "amendments": ["HUMMINGBOT-20261108", "AGENT-ENGINE-REFERENCES-20261108 additive preserved, not expanded here", "COMPONENT-PHASE-EXIT-20261108 required concrete consumed reference comparison and phase evidence", "PORTAL-REACT-TS-20261108 brain/P17 amendment has no change to this P5 Hummingbot lease"],
    "upstream_pin": PIN, "upstream_version": "2.17.0", "upstream_snapshot_date": "2026-09-22T08:53:54Z",
    "pin_reason": "No retained immutable pin existed. One official commit at the retained Oct21 research cutoff, not an assertion of latest release or superior quality.",
    "native_main_snapshot": MAIN, "delivered_unmerged_source_checkpoint": SOURCE, "delivered_unmerged_paper_checkpoint": PAPER,
    "unmerged_checkpoint_membership": {SOURCE: "not ancestor of frozen main (git merge-base exit1)", PAPER: "not ancestor of frozen main (git merge-base exit1)"},
    "disposition_counts": {"ADOPTED": counts["ADOPTED"], "REFERENCE_ONLY": counts["REFERENCE_ONLY"], "NOT_SELECTED": counts["NOT_SELECTED"]},
    "adopted_definition": "ADOPTED would require a concrete selected native change and its normal authority/acceptance. None selected or implemented in this initial reference delivery.",
    "rows": rows,
    "license_and_dependency_boundary": {
        "root_license": "Apache License2.0; exact retained LICENSE and immutable URL in primary manifests",
        "notice": "Pinned root NOTICE path404 and pinned root listing retained. This is not a repository-wide or dependency notice/license clearance.",
        "dependency_metadata": ["setup.py", "pyproject.toml", "setup/environment.yml", "setup/pip_packages.txt"],
        "observed_build": "Cython .pyx/C++11, NumPy/Cython build requirements; python_requires>=3.10.12 does not qualify Python3.14.8/LinuxARM.",
        "observed_dependencies": "Broad scientific, Cython, network, wallet/DEX and chain SDK dependency graph with a mixture of lower bounds, caps and some exact pins, not a complete reproducible transitive lock or SBOM.",
        "adoption": "No source copied into product, no package/install/import/runtime/provider/private signing/network capture.",
        "unqualified": ["all transitive licenses/notices", "complete reproducible dependency lock/SBOM", "Python3.14.8 native x86_64/ARM compatibility", "security/performance/operational acceptance"],
    },
    "test_and_proof_limits": [
        "This audit runs only stdlib source reading, hashing, AST qualification and public immutable text acquisition.",
        "Original native test bodies and fixture kind are retained; presence/static qualification is not a passing result or full owner/production proof.",
        "Upstream tests are source examples only; they were not run, copied into native tests or used as primary native fixtures.",
        "Existing SystemClock/heldWriter/SQL/physical FULL/actor/retirement proofs and open native causes stay with their original owners and receipts.",
        "No new defect is inferred from different upstream/native semantics. Existing Source/QUERY/STREAM/SYSTEM/config debts are reused, not rediscovered or closed by a reference matrix.",
        "No whole P5/P6, authoritative gate, router deployment or release/acceptance claim.",
    ],
    "component_phase_exit_evidence": {
        "phase": 5, "project": "Hummingbot", "component_disposition": "REFERENCE_ONLY",
        "concrete_deliverable": "Fourteen source-qualified native case/control comparisons HB01-HB14, including explicit existing controls, measured semantic differences and retention conclusions. Five disallowed architectural/policy alternatives HB15-HB19 explain why they are not adopted; these are not five omitted component obligations.",
        "consumed_reference_findings": ["HB01 retain genuine fill-vs-ACK and no aggregate REST synthetic fill", "HB04 retain durable conflict-checked idempotence, not only an in-memory trade cache", "HB05/HB09/HB10 retain late-fill liability and structured UNKNOWN/absence; lost-count/TTL cannot grant retry or release", "HB07 retain native time/Q>R>S priority and positive-fill protection", "HB11 retain weighted pool case inventory while preserving Clock/PROTECT/once-ticket ownership", "HB12/HB13 retain directional native precision and exact contract units/ctMult", "HB14 retain actual commission versus selected/observed fee provenance"],
        "appropriate_checks": "Pinned public source and metadata hashes, immutable native git/file/AST anchors and original named test-body review. No product behavior changed, so no new native run/gate/install is invented; existing production acceptance remains separately OPEN.",
        "integrated_review": "ROOT review/publication of this final bounded reference disposition pending; no self-claimed whole-phase clearance.",
        "merge_release_deployment": "No product code/config/dependency changed. Root publishes this evidence and current HANDOFF through existing sync-state/code governance; no runtime/router release selected.",
        "remaining": "Phase/component checklist publication and integrated reviewer acknowledgement by Root, plus the explicit existing production debts carried in HB05/HB08-HB11/HB14. This is not whole P5/P6 acceptance.",
    },
    "remaining_own_work": "None for this bounded initial reference selection. Root records disposition on canonical HANDOFF; any later selected behavior requires exact scope/causal/lease and normal meaningful native acceptance.",
    "phase5_6_status": "OPEN; current production prerequisites, native full/ARM gates, verified integration/release and phase acceptance are unchanged by this reference delivery.",
}
target = Q / "CURRENT_P5_REFERENCE_DISPOSITION_E11.json"
target.write_bytes((json.dumps(output, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))
print("DISPOSITION", digest(target.read_bytes()), "ROWS", len(rows), dict(counts))
print("SOURCE_NODE_MANIFEST", digest((Q / "SOURCE_NODE_MANIFEST.json").read_bytes()), "FILES", len(files), "NODES", sum(len(r["nodes"]) for r in files.values()))
