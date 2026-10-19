"""Write verify.json: each SURVIVING mutant against the killer test written for it.

Usage: C:/Python314/python.exe -I gen_verify.py <logs dir> <log names...>
The killer file must sit at tests/unit/brain/test_review_killers.py of the COPY. A killer passes on
the unmutated copy (the driver's baseline) and must fail on its mutant (KILLED).
"""

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
KILLERS = "tests/unit/brain/test_review_killers.py"
MAP = {
    "C5": "test_k_c5_object_nesting_is_bounded_when_writing",
    "I1": "test_k_i1_an_id_input_with_a_trailing_newline_is_refused",
    "I8": "test_k_i8_a_request_is_scoped_by_a_cycle_or_an_episode_only",
    "S9": "test_k_s9_a_failure_whose_label_resolved_is_never_scored",
    "S13": "test_k_s13_the_self_review_shows_calibration_from_exactly_n_eff_30",
    "CA1": "test_k_ca1_a_gain_of_exactly_0002_nats_is_accepted",
    "CA2": "test_k_ca2_a_cell_at_exactly_n_eff_150_is_fitted",
    "CA3": "test_k_ca3_a_tie_of_mean_losses_goes_to_the_a_nearest_one",
    "CA6": "test_k_ca6_the_fit_floors_the_outcome_probability_at_001",
    "WG2": "test_k_wg2_weights_move_from_exactly_n_eff_150",
    "WG6": "test_k_wg6_an_excluded_brain_changes_no_other_target",
    "WG7": "test_k_wg7_an_excluded_brain_never_receives_the_local_excess",
    "WG8": "test_k_wg8_a_member_leaving_rescales_yesterdays_weights",
    "WG12": "test_k_wg12_a_successor_cell_takes_its_predecessors_mean",
    "O4": "test_k_o4_equal_long_take_profits_are_refused",
    "O37": "test_k_o37_equal_short_take_profits_are_refused",
    "O38": "test_k_o38_a_short_take_profit_inside_the_entry_zone_is_refused",
    "E1": "test_k_e1_a_discussion_is_checked_only_after_its_final_round",
    "E12": "test_k_e12_to_e14_checked_follows_the_final_round_only",
    "E13": "test_k_e12_to_e14_checked_follows_the_final_round_only",
    "E14": "test_k_e12_to_e14_checked_follows_the_final_round_only",
    "E15": "test_k_e15_a_candidate_is_never_skipped",
    "E16": "test_k_e16_expire_leaves_a_finished_discussion_alone",
    "E17": "test_k_e17_e18_a_final_state_names_its_reason",
    "E18": "test_k_e17_e18_a_final_state_names_its_reason",
    "Q5": "test_k_q5_a_portfolio_answer_never_fills_the_bull_or_bear_seat",
    "W19": "test_k_w19_a_cli_that_is_not_installed_is_never_signed_in",
    "P12": "test_k_p12_calibration_buckets_may_not_overlap",
    "WG16": "test_k_wg16_weight_snapshot_members_are_sorted_by_provider",
    "CA11": "test_k_ca11_without_a_walk_forward_day_the_prior_map_stays",
    "S20": "test_k_s20_a_cell_of_another_target_version_is_no_successor",
}


def survivors(logs: Path, names: list[str]) -> list[str]:
    found: list[str] = []
    for name in names:
        for line in (logs / name).read_text(encoding="utf-8", errors="replace").splitlines():
            if line.startswith("MUTRESULT "):
                item = json.loads(line[len("MUTRESULT ") :])
                if item["status"] == "SURVIVED":
                    found.append(item["id"])
    return found


def main() -> None:
    spec = {m["id"]: m for m in json.loads((HERE / "all.json").read_text(encoding="utf-8"))["mutants"]}
    alive = survivors(Path(sys.argv[1]), sys.argv[2:])
    mutants = []
    unmapped = []
    for mid in alive:
        test = MAP.get(mid)
        if test is None:
            unmapped.append(mid)
            continue
        mutants.append({**spec[mid], "tests": [f"{KILLERS}::{test}"], "maxfail": 1})
    (HERE / "verify.json").write_text(
        json.dumps({"timeout_s": 600, "mutants": mutants}, indent=1), encoding="utf-8"
    )
    print("survivors", alive)
    print("verify", len(mutants), "unmapped", unmapped)


if __name__ == "__main__":
    main()
