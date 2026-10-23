"""Record the bounded MV7 repairs without rerunning saved checks."""

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parent
OLD = ROOT / ".claude/worktrees/project-status-remaining-dd262f/.cache/claude-85437152"
review = json.loads((OLD / "mut/rv-MV7/results.json").read_text(encoding="utf-8"))
mapping = {
    "RV-01": "test_each_rate_response_stops_the_next_send_until_exact_expiry",
    "RV-02": "test_unsaved_doc_codes_keep_their_failure_class + test_each_rate_response_stops_the_next_send_until_exact_expiry",
    "RV-03": "test_unsaved_doc_codes_keep_their_failure_class + test_each_rate_response_stops_the_next_send_until_exact_expiry",
    "RV-03b": "test_unsaved_doc_codes_keep_their_failure_class",
    "RV-03c": "test_unsaved_doc_codes_keep_their_failure_class",
    "RV-04": "test_each_nonbook_stream_rejects_a_row_of_another_symbol",
    "RV-05": "test_each_nonbook_stream_rejects_a_row_of_another_symbol",
    "RV-06": "test_each_nonbook_stream_rejects_a_row_of_another_symbol",
    "RV-07": "test_a_kline_stream_rejects_an_end_outside_the_topic_interval",
    "RV-08": "test_a_new_ticker_snapshot_drops_values_omitted_from_the_new_snapshot",
    "RV-09": "test_hour_and_quarter_hour_requests_use_their_exact_venue_intervals",
    "RV-10": "test_hour_and_quarter_hour_requests_use_their_exact_venue_intervals",
    "RV-11": "test_the_request_uses_the_cap_of_its_actual_table_row",
    "RV-11b": "test_the_request_uses_the_cap_of_its_actual_table_row",
    "RV-12": "test_a_later_shorter_throttle_does_not_shorten_the_existing_hold",
    "RV-13": "test_share_spending_is_shared_across_clients_and_mapped_to_budget_refused",
    "RV-14": "test_bulk_tickers_reject_a_wrong_category_and_duplicate_symbols",
    "RV-15": "test_history_reversed_in_venue_order_is_rejected_whole",
    "RV-16": "test_history_of_another_symbol_is_rejected_whole",
    "RV-17": "test_history_reversed_in_venue_order_is_rejected_whole",
    "RV-18": "test_history_of_another_symbol_is_rejected_whole",
    "RV-19": "test_history_reversed_in_venue_order_is_rejected_whole",
    "RV-20": "test_history_row_count_never_exceeds_the_requested_limit",
    "RV-21": "test_history_row_count_never_exceeds_the_requested_limit",
    "RV-22": "test_instrument_admission_and_display_name_boundaries",
    "RV-23": "test_instrument_admission_and_display_name_boundaries",
    "RV-25": "test_a_risk_limit_table_needs_a_tier_and_at_least_one_times_leverage",
    "RV-26": "test_a_locally_refused_transport_request_refunds_the_pool",
    "RV-27": "test_429_overrides_even_a_success_or_rejection_ret_code",
    "RV-28": "test_an_endpoint_cannot_require_an_unlisted_parameter",
    "RV-29": "test_an_endpoint_cannot_be_of_another_api_version",
    "RV-30": "test_the_request_uses_the_cap_of_its_actual_table_row",
    "RV-31": "test_nondefault_budget_durations_reach_the_injected_budget",
    "RV-31b": "test_nondefault_budget_durations_reach_the_injected_budget",
    "RV-33": "test_each_history_page_rejects_a_wrong_category",
    "RV-34": "test_a_ticker_frame_of_unknown_type_is_malformed_not_a_delta",
    "RV-38": "test_pool_relief_counts_the_oldest_protect_request_too",
    "RV-39": "test_a_throttle_expiring_before_error_translation_does_not_leak_a_ticket",
    "RV-40": "test_a_malformed_transport_response_is_unreadable_and_stays_charged",
    "RV-41": "test_zero_instrument_page_limit_is_refused_before_send_or_charge",
    "RV-43": "test_a_risk_limit_table_needs_a_tier_and_at_least_one_times_leverage",
    "RV-44": "test_an_overlong_retry_after_is_ignored_without_hiding_the_status_stop",
    "RV-46": "test_daily_ticker_high_and_low_are_not_interchanged",
    "RV-48": "test_instrument_admission_and_display_name_boundaries",
    "RV-49": "test_equal_kline_starts_are_duplicate_data_not_an_ordered_page",
    "RV-50": "test_bulk_tickers_reject_a_wrong_category_and_duplicate_symbols",
}
resolutions = []
for row in review:
    key = row["id"].split()[0]
    resolutions.append({
        "probe": row["id"],
        "saved_status": row["status"],
        "resolution": "REGRESSION_ADDED_NOT_MUTATION_RERUN" if key in mapping else "SAVED_KILL_REUSED_NO_REPEAT",
        "new_test": mapping.get(key),
    })
assert sum(x["saved_status"].startswith("SURVIVED") for x in resolutions) == len(mapping) == 46
assert all(x["new_test"] for x in resolutions if x["saved_status"].startswith("SURVIVED"))

r2 = json.loads((OUT / "windows-review-r2-evidence.json").read_text(encoding="utf-8"))
r3 = json.loads((OUT / "windows-review-r3-evidence.json").read_text(encoding="utf-8"))
current = {p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest() for p in r3["after"]}
assert current == r3["after"]
assert all(r2["after"][p] == digest for p, digest in current.items() if p.startswith("src/"))
passed = set()
for xml in ("windows-review-r2.xml", "windows-review-r3.xml"):
    for case in ElementTree.parse(OUT / xml).iter("testcase"):
        if case.find("failure") is None and case.find("error") is None and case.find("skipped") is None:
            passed.add((case.get("classname"), case.get("name")))
assert len(passed) == 70
report = {
    "completed_utc": datetime.now(timezone.utc).isoformat(),
    "scope": "MV7 bounded source and test repairs in canonical checkout; no git/HANDOFF/sync edits",
    "saved_review": str(OLD / "mut/rv-MV7/results.json"),
    "saved_review_sha256": hashlib.sha256((OLD / "mut/rv-MV7/results.json").read_bytes()).hexdigest(),
    "probes": resolutions,
    "plan_findings": [
        {"id": 1, "status": "FIXED", "detail": "retCode10009 retains REGION/REJECTED and records shared IP ban >=600s on HTTP200 or429; HTTP403 not counted twice. Separate-client/origin exact-expiry cases passed."},
        {"id": 2, "status": "FIXED_WITH_ROOT_L0_OWNER", "detail": "Parser stamps BracketSource.VENUE_PUBLIC_READ; changed risk-limit assertion passed for BTCUSDT and RLUSDUSDT. Root owns enum/ranking/integration checks."},
        {"id": 3, "status": "OPEN_BOUNDED_MV12_INTEGRATION", "detail": "Root accepted preserving rich BybitDecodedFrame until MV12 hub consumes it. Native L0 closed DecodedFrame lacks update-id and trade/liquidation batch facts and cannot faithfully represent two-bar kline frame. No lossy coercion; plan discrepancy remains open."},
        {"id": 4, "status": "FIXED", "detail": "Admission returns NON_ASCII_SYMBOL named exclusion before record creation; printable Chinese display names for ASCII symbols remain supported."},
        {"id": 5, "status": "FIXED", "detail": "All four deadline settings bounded to transport MAX_DEADLINE_MS at construction; no delayed charged request ValidationError."},
        {"id": 6, "status": "ROOT_COMMIT_HYGIENE", "detail": "No scope_mv edits by this agent. Root commits exact MV7 paths and existing scope rows; untracked pytest-of-NSDAA/tmp evidence excluded."}
    ],
    "checks": {
        "initial_sandbox": "INFRA, 8 completed dots then asyncio socket.accept/_fallback_socketpair hang; own leaf PID41736 terminated. Original windows-review.log and windows-review-evidence.json retained (exit4294967295; scope hashes unchanged).",
        "windows_r2": "69 passed /1 failed: new duplicate-symbol assertion expected unwrapped ValueError. Product already correctly wraps ParseFailure. Source hashes unchanged.",
        "windows_r3": "Only failed case repeated after assertion corrected to ParseFailure/duplicate_symbol;1 passed. Source/test hashes unchanged through this run.",
        "distinct_current_source_cases_passed": len(passed),
        "ruff": "PASS scoped14files; finalformat check14files unchanged",
        "mypy": "PASS14files with --follow-imports=silent; covers all12Bybit source modules and2changed/newtestfiles; root owns imported-L0 checks",
        "linux": "NOT_RUN_BY_THIS_AGENT; saved earlier Linux evidence reused, fresh fullgate/arm64 still required for finalscope",
        "mutations": "No campaign repeated. All46saved survivors mapped to new current regressions;5saved successful kills reused. No claim of freshly killed mutants."
    },
    "final_hashes": current,
    "final_sources_same_as_69_pass_run": True,
    "final_hashes_still_current_at_report": True,
    "source_edits": ["src/trader/adapters/bybit/client.py", "src/trader/adapters/bybit/settings.py", "src/trader/adapters/bybit/parse_instruments.py", "src/trader/adapters/bybit/parse_market.py"],
    "test_edits": ["tests/unit/adapters/bybit/test_review_regressions.py (NEW,68cases)", "tests/unit/adapters/bybit/test_parse_market.py (changedprovenanceassertion,2cases)"],
    "test_tracking": "git status now correctly shows ?? tests/unit/adapters/bybit/; git ls-files returns none. Recovered originals are untracked, not hidden indexed files. No force-add used.",
    "remaining": ["Root commit and sharedscopegrants integration", "MV12 richcodec consumption discrepancy remains explicit", "Required Linux/ARM64 gate for finalMV7 bytes; no fullMV7doneclaim yet"]
}
(OUT / "result.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
print(json.dumps({"result": str(OUT / "result.json"), "distinct_passed": len(passed), "survivors_mapped": len(mapping), "current_hashes_match": True}))
