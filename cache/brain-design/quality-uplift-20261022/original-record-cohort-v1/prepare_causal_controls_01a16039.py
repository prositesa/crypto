"""Fresh private causal controls of audit boundaries only, never calibration math."""
from pathlib import Path

here = Path(__file__).resolve().parent
project = here.parents[3]
source = (here / "source/src/trader_domain/brain_calibration_cohort.py").read_bytes().decode()
mutants = [
    {"id": "J01-timing-promotion", "before": '_BASE = frozenset({"TIMING_UNQUALIFIED", "CLI_MAJOR_UNQUALIFIED"})', "after": '_BASE = frozenset({"CLI_MAJOR_UNQUALIFIED"})', "tests": ["test_every_original_time_axis_is_unqualified_even_aligned_and_aftercut"]},
    {"id": "J02-CLI-qualification", "before": '_BASE = frozenset({"TIMING_UNQUALIFIED", "CLI_MAJOR_UNQUALIFIED"})', "after": '_BASE = frozenset({"TIMING_UNQUALIFIED"})', "tests": ["test_generic_recorded_version_is_never_qualified_major[0]"]},
    {"id": "J03-filter-before-conflict", "before": "if logical is not None:", "after": 'if logical is not None and "AFTER_CUTOFF" not in ref.flags:', "tests": ["test_label_kind_conflict_before_kind_and_cutoff_filters"]},
    {"id": "J04-900-flag-erasure", "before": "if cell.horizon_s not in (_H1, _H4):", "after": "if False:", "tests": ["test_900_has_no_forecast_or_climatology_substitution"]},
    {"id": "J05-first-pack-variant", "before": "lookup[key] = (*lookup.get(key, ()), pack)", "after": "lookup[key] = (pack,)", "tests": ["test_all_same_market_full_pack_variants_are_preserved_under_permutation"]},
    {"id": "J06-wrong-accepted-attempt", "before": "group = groups.get(record.request_id)", "after": "group = next((other for key, other in groups.items() if key != record.request_id), None)", "tests": ["test_actual_prediction_selects_accepted_repair_attempt_only"]},
    {"id": "J07-orphan-drop", "before": 'else "ORPHAN_LABEL"', "after": 'else "NON_PREDICTION_LABEL"', "tests": ["test_orphan_technical_attempts_and_conflicting_labels_stay_visible"]},
    {"id": "J08-call-message-retention", "before": '("cli_version", record.result.cli_version),', "after": '("cli_version", record.result.cli_version),\n                        ("check_message", record.check_message),', "tests": ["test_report_never_retains_call_output_or_check_message"]},
    {"id": "J09-partial-chain-salvage", "before": "entries = verify_chain(lines)", "after": "entries = verify_chain(lines[:1])", "tests": ["test_full_chain_refused_before_any_cutoff_salvage[malformed-aftercut]"]},
    {"id": "J10-foreign-chain-context", "before": 'except ChainError as error:\n        code = "CHAIN"', "after": 'except ChainError as error:\n        raise CohortContractError("CHAIN")', "tests": ["test_full_chain_refused_before_any_cutoff_salvage[malformed-aftercut]"]},
    {"id": "J11-uniform-missing-clim", "before": 'if not packs:\n        work.flags.add("MISSING_PACK")\n        return', "after": 'if not packs:\n        work.flags.add("MISSING_PACK")\n        work.facts.append(("climatology_counts", (1, 1, 1)))\n        return', "tests": ["test_missing_climatology_never_gets_uniform_or_current_data[missing]"]},
    {"id": "J12-owned-entry-retention", "before": "        entries = held_cell = cutoff = head = None", "after": "        held_cell = cutoff = head = None", "tests": ["test_expected_head_and_empty_genesis_contract"]},
    {"id": "J13-ambiguous-horizon-flag-drop", "before": '_known_cell_flags(cell) | _flags(group.refs) | {"AMBIGUOUS_PREDICTION"}', "after": '_BASE | _flags(group.refs) | {"AMBIGUOUS_PREDICTION"}', "tests": ["test_known_cell_scope_flags_survive_ambiguous_prediction[declared0-UNSUPPORTED_FORECAST_HORIZON]"]},
    {"id": "J14-ambiguous-target-flag-drop", "before": '_known_cell_flags(cell) | _flags(group.refs) | {"AMBIGUOUS_PREDICTION"}', "after": '_BASE | _flags(group.refs) | {"AMBIGUOUS_PREDICTION"}', "tests": ["test_known_cell_scope_flags_survive_ambiguous_prediction[declared1-UNSUPPORTED_TARGET_VERSION]"]},
]
for row in mutants:
    assert source.count(row["before"]) == 1, row["id"]
template = project / ".cache/ai-tools/provider-subscription-audit-20261021/provider-dispatch-v1/run_mutations_01a16039.py"
text = template.read_bytes().decode()
text = text.replace("trader_harness/providers/dispatch.py", "trader_domain/brain_calibration_cohort.py")
text = text.replace("trader_harness.providers.dispatch", "trader_domain.brain_calibration_cohort")
text = text.replace("test_provider_dispatch.py", "test_calibration_cohort.py")
text = text.replace("tests/test_calibration_cohort.py", "tests/unit/brain/test_calibration_cohort.py")
text = text.replace("provider-dispatch", "original-record-cohort")
# Inner template performs its testpath replacement at runtime; make that include subdirectories.
text = text.replace('.replace("test_key_intake.py", "test_calibration_cohort.py")', '.replace("test_key_intake.py", "unit/brain/test_calibration_cohort.py")')
start, end = text.index("mutants = ["), text.index("baseline = ")
text = text[:start] + "mutants = " + repr(mutants) + "\n" + text[end:]
(here / "run_causal_controls_01a16039.py").write_bytes(text.encode())
