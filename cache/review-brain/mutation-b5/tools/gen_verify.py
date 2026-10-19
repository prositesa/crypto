"""Write verify.json: each SURVIVING mutant (from the given logs) against its review killer test.

Usage: C:/Python314/python.exe -I gen_verify.py <log> [<log>...]
The killer file sits at tests/unit/brain/test_review_b5_killers.py of the COPY only.
"""

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
KILLERS = "tests/unit/brain/test_review_b5_killers.py"
MAP = {
    "P1": "test_k_p1_a_fault_after_the_result_is_never_an_answer",
    "P2": "test_k_p2_a_non_success_subtype_is_never_an_answer",
    "P3": "test_k_p3_the_nesting_cap_is_exactly_32",
    "P4": "test_k_p4_an_agy_envelope_over_the_stdout_cap_is_too_large",
    "P6": "test_k_p6_an_mcp_server_without_a_name_breaks_the_lockdown",
    "P7": "test_k_p7_the_answer_text_is_ascii_also_in_its_keys",
    "P9": "test_k_p9_a_plain_stdout_line_is_read_against_the_table",
    "P10": "test_k_p10_the_synthetic_model_of_an_error_is_never_reported",
    "P13": "test_k_p13_a_count_above_int64_is_unknown",
    "P16": "test_k_p16_the_answer_cap_is_exact",
    "C1": "test_k_c1_an_answer_after_the_runners_deadline_or_sign_in_stop_never_counts",
    "C12": "test_k_c12_another_assistant_error_is_never_a_guessed_sign_in",
    "R9": "test_k_r9_a_reset_at_now_is_unknown",
    "T1": "test_k_t1_c1_controls_are_removed",
    "S1": "test_k_s1_a_model_id_is_matched_whole",
    "A7": "test_k_a7_a_quoted_sign_in_prompt_never_stops_a_call",
}


def survivors(logs: list[Path]) -> list[str]:
    found = []
    for log in logs:
        for line in log.read_text(encoding="utf-8", errors="replace").splitlines():
            if line.startswith("MUTRESULT "):
                item = json.loads(line[len("MUTRESULT ") :])
                if item["status"] == "SURVIVED":
                    found.append(item["id"])
    return found


def main() -> int:
    every = {}
    for name in ("b5.json", "role.json", "regress.json"):
        path = HERE / name
        if path.is_file():
            every.update({m["id"]: m for m in json.loads(path.read_text(encoding="utf-8"))["mutants"]})
    ids = survivors([Path(arg) for arg in sys.argv[1:]])
    out, missing = [], []
    for mid in ids:
        killer = MAP.get(mid)
        if killer is None:
            missing.append(mid)
            continue
        item = dict(every[mid])
        item["tests"] = [f"{KILLERS}::{killer}"]
        item["maxfail"] = 1
        out.append(item)
    print("verify", [m["id"] for m in out], "no killer yet", missing)
    (HERE / "verify.json").write_text(json.dumps({"timeout_s": 900, "mutants": out}, indent=1),
                                      encoding="utf-8")  # fmt: skip
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
