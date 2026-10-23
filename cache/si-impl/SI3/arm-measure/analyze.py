"""SB-ARM: turn the raw x64 runs into numbers and an ARM projection (host side, cache only).

Inputs (read only): RUN_DIR/receipts.json and RUN_DIR/raw/*/{stdout,stderr}.txt from run_x64.py,
trees/trees-summary.json from build_trees.py, and the closed ARM/x64 evidence of
native-duration-prerequisite-v1 (JUnit reports and receipts; every input is hashed).

The projection is arithmetic on observed numbers, not a measurement on ARM: no ARM job is run.

usage: analyze.py RUN_DIR OUT_JSON
"""

from __future__ import annotations

import base64
import hashlib
import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from statistics import median

HERE = Path(__file__).resolve().parent
EVIDENCE = Path(
    "C:/Users/NSDAA/CRYPTO/.cache/si-design/linux-vault-key-20261021/native-duration-prerequisite-v1"
)
ARM_SINGLE = EVIDENCE / "arm-single-runtime/epoch-1792654839615281300"
X64_FOCUSED = EVIDENCE / "focused-runtime/epoch-1792650016893644400"
TRIPWIRES = "tests.architecture.test_tripwires"
CASES = {
    "SCOPE": "test_step_1b_scope_law_holds_in_src",
    "CLOCK": "test_no_host_clock_read_outside_the_clock_module",
    "HYG": "test_no_import_time_side_effect_and_no_mutable_global_in_src",
    "SUPPRESS": "test_no_code_rule_is_silenced_with_noqa_in_src",
}
RATIO_COHORTS = ("CLOCK", "HYG", "SUPPRESS")
HARD_BUDGET_S = 300.0
METRICS = ("call_s", "call_cpu_s", "junit_case_s", "host_s", "pytest_session_s", "collection_s")
WELL_UNDER_S = 240.0  # proposed reading of "well under 300 s": at least 20 % headroom


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def stats(values: list[float]) -> dict[str, float | int]:
    ordered = sorted(values)
    return {
        "n": len(ordered),
        "min": round(ordered[0], 3),
        "median": round(median(ordered), 3),
        "max": round(ordered[-1], 3),
    }


def junit_cases(data: bytes) -> tuple[dict[str, float], float]:
    root = ET.fromstring(data)
    cases = {tc.get("name") or "": float(tc.get("time") or 0.0) for tc in root.iter("testcase")}
    suite = next(iter(root.iter("testsuite")))
    return cases, float(suite.get("time") or 0.0)


def parse_run(run_dir: Path, receipt: dict) -> dict:
    stdout = (run_dir / "stdout.txt").read_bytes()
    assert sha(run_dir / "stdout.txt") == receipt["stdout_sha256"]
    assert sha(run_dir / "stderr.txt") == receipt["stderr_sha256"]
    text = stdout.decode("utf-8", errors="replace")
    fences = {}
    for line in text.splitlines():
        if line.startswith("SBARM_FENCE "):
            record = json.loads(line.removeprefix("SBARM_FENCE "))
            fences[record["stage"]] = record
    results = [
        json.loads(line.removeprefix("SBARM_X64_RESULT "))
        for line in text.splitlines()
        if line.startswith("SBARM_X64_RESULT ")
    ]
    row = {
        "tag": run_dir.name,
        "sequence": receipt["sequence"],
        "variant": receipt["variant"],
        "cohort": receipt["cohort"],
        "leg": receipt["leg"],
        "exit": receipt["exit"],
        "timed_out": receipt["timed_out"],
        "host_s": receipt["host_seconds_start_attach"],
        "slot": receipt["slot"],
        "slot_containers_running_before": len(
            [n for n in receipt["running_before"] if n.startswith("trader-linux-slot-")]
        ),
        "containers_running_before": len(receipt["running_before"]),
        "stdout_sha256": receipt["stdout_sha256"],
        "stderr_sha256": receipt["stderr_sha256"],
        "complete": len(results) == 1,
    }
    if len(results) != 1:
        return row
    result = results[0]
    phases = {p["when"]: p for p in result["phases"]}
    cases, suite_time = junit_cases(base64.b64decode(result["junit_raw_base64"]))
    assert hashlib.sha256(base64.b64decode(result["junit_raw_base64"])).hexdigest() == result[
        "junit_raw_sha256"
    ]

    def gap(a: str, b: str) -> float:
        return round((fences[b]["ns"] - fences[a]["ns"]) / 1e9, 3)

    row |= {
        "sound_single_case_pass": result["sound_single_case_pass"],
        "pytest_exit": result["pytest_exit"],
        "pins_count": result["pins_count"],
        "inner_pin_check_and_copy_s": gap("INNER_START", "COPY_VERIFIED"),
        "pytest_session_s": gap("PYTEST_ENTER", "PYTEST_RETURNED"),
        "collection_s": gap("PYTEST_ENTER", "COLLECTED"),
        "setup_s": round(phases["setup"]["duration_s"], 6),
        "call_s": round(phases["call"]["duration_s"], 3),
        "teardown_s": round(phases["teardown"]["duration_s"], 6),
        "junit_case_s": cases[CASES[receipt["cohort"]]],
        "junit_suite_s": suite_time,
        "junit_raw_sha256": result["junit_raw_sha256"],
    }
    if "call_cpu_s" in result:
        row["call_cpu_s"] = round(result["call_cpu_s"], 3)
        row["loadavg"] = result["loadavg"]
        row["cpu_count_visible"] = result["cpu_count_visible"]
    return row


def closed_evidence() -> dict:
    """ARM isolated cohorts (arm-single) and x64 47-case sessions (focused-runtime), 2026-10-22."""
    out: dict = {"inputs": {}, "arm": {}, "x64_47": {}}
    for leg in "AB":
        path = X64_FOCUSED / f"amd64-{leg}/report.xml"
        out["inputs"][path.relative_to(EVIDENCE).as_posix()] = sha(path)
        cases, suite = junit_cases(path.read_bytes())
        out["x64_47"][leg] = {
            cohort: cases[name] for cohort, name in CASES.items()
        } | {"suite_s": suite, "tests": len(cases)}
        for cohort in (*RATIO_COHORTS, "SCOPE"):
            directory = ARM_SINGLE / f"arm64-{leg}-{cohort}"
            receipt_path = directory / "receipt.json"
            if not receipt_path.is_file():
                continue
            out["inputs"][receipt_path.relative_to(EVIDENCE).as_posix()] = sha(receipt_path)
            receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
            entry = {"host_s": receipt["seconds"], "exit": receipt["exit"],
                     "timed_out": receipt["timed_out"]}  # fmt: skip
            report = directory / "report.xml"
            if report.is_file():
                out["inputs"][report.relative_to(EVIDENCE).as_posix()] = sha(report)
                arm_cases, arm_suite = junit_cases(report.read_bytes())
                entry |= {
                    "case_s": arm_cases[CASES[cohort]],
                    "suite_s": arm_suite,
                    "host_overhead_s": round(receipt["seconds"] - arm_suite, 3),
                    "suite_minus_case_s": round(arm_suite - arm_cases[CASES[cohort]], 3),
                }
            out["arm"][f"{leg}-{cohort}"] = entry
    return out


def main() -> int:
    run_dir = Path(sys.argv[1]).resolve()
    receipts = json.loads((run_dir / "receipts.json").read_text(encoding="utf-8"))
    rows = [parse_run(run_dir / "raw" / f"{r['sequence']:02d}-{r['variant']}-{r['cohort']}-{r['leg']}", r)
            for r in receipts]  # fmt: skip
    groups: dict[str, dict] = {}
    for row in rows:
        key = f"{row['variant']}/{row['cohort']}/{row['leg']}"
        group = groups.setdefault(key, {"runs": [], "complete": 0})
        group["runs"].append(row["tag"])
        if row.get("complete") and row.get("sound_single_case_pass"):
            group["complete"] += 1
            for name in METRICS:
                if name in row:
                    group.setdefault(f"_{name}", []).append(row[name])
    for group in groups.values():
        for name in METRICS:
            values = group.pop(f"_{name}", [])
            if values:
                group[name] = stats(values)
    evidence = closed_evidence()

    # Each ratio is paired ONLY with x64 numbers taken under the same conditions as its own x64
    # side (the shared Docker host was much busier on 2026-10-23 than on 2026-10-22: the same
    # red981 cases ran 2.2-2.7x slower), so a 2026-10-22 ratio is never applied to a raw
    # 2026-10-23 number.
    #
    # M1-REL: ARM isolated case / x64 case of the 47-case session, both 2026-10-22 (6 values),
    #   applied to the red981 scope case of that same x64 session, times the SAME-RUN relative
    #   cost of variant v (v / red981, interleaved runs of 2026-10-23).
    # M2-DAY: ARM isolated case (2026-10-22, legs A and B) / x64 isolated case of the same red981
    #   cohort in THIS run (median), applied to variant v's x64 number of this run.
    # With v2 (call CPU time), both models are also computed on CPU seconds (qemu-user ARM
    # emulation is CPU bound, so its wall time is the CPU-side quantity to compare).
    m1 = [
        evidence["arm"][f"{leg}-{cohort}"]["case_s"] / evidence["x64_47"][leg][cohort]
        for leg in "AB"
        for cohort in RATIO_COHORTS
    ]
    red_x64 = [evidence["x64_47"][leg]["SCOPE"] for leg in "AB"]
    arm_tripwire = [v for k, v in evidence["arm"].items() if "case_s" in v]
    overhead = stats([v["host_overhead_s"] for v in arm_tripwire])
    suite_extra = stats([v["suite_minus_case_s"] for v in arm_tripwire])
    summary = json.loads((HERE / "trees" / "trees-summary.json").read_text(encoding="utf-8"))
    ratios: dict[str, object] = {"M1_arm_isolated_over_x64_47session_20261022": stats(m1)}
    metrics = [("wall", "junit_case_s")]
    if any("call_cpu_s" in g for g in groups.values()):
        metrics.append(("cpu", "call_cpu_s"))
    m2: dict[str, list[float]] = {}
    for label, metric in metrics:
        values = []
        for cohort in RATIO_COHORTS:
            today = groups.get(f"red981/{cohort}/A", {}).get(metric)
            if today:
                values += [evidence["arm"][f"{leg}-{cohort}"]["case_s"] / today["median"]
                           for leg in "AB"]  # fmt: skip
        if values:
            m2[label] = values
            ratios[f"M2_{label}_arm_isolated_over_x64_isolated_this_run"] = stats(values)

    def cohort_bounds(case_low: float, case_high: float, scale: float) -> dict[str, float]:
        return {
            "arm_case_s": [round(case_low, 1), round(case_high, 1)],
            "arm_cohort_host_s": [
                round(case_low + suite_extra["min"] + overhead["min"], 1),
                round(case_high + suite_extra["max"] + overhead["max"] * scale, 1),
            ],
        }

    projections: dict[str, object] = {}
    for key, group in groups.items():
        variant, cohort, leg = key.split("/")
        if cohort != "SCOPE":
            continue
        scale = summary[variant]["files"] / 981
        entry: dict[str, object] = {"file_count_scale_vs_981": round(scale, 3)}
        lows: list[float] = []
        highs: list[float] = []
        for label, metric in metrics:
            x = group.get(metric)
            red = groups.get(f"red981/SCOPE/A", {}).get(metric)
            if not x or not red:
                continue
            rel = [x["min"] / red["min"], x["median"] / red["median"]]
            low = min(rel) * min(red_x64) * min(m1)
            high = max(rel) * max(red_x64) * max(m1)
            entry[f"M1-REL-{label}"] = {
                "x64_this_run_s": x,
                "relative_to_red981_min_median": [round(r, 3) for r in rel],
            } | cohort_bounds(low, high, scale)
            lows.append(low)
            highs.append(high)
            if label in m2:
                low2 = x["median"] * min(m2[label])
                high2 = x["median"] * max(m2[label])
                entry[f"M2-DAY-{label}"] = {"x64_this_run_median_s": x["median"]} | cohort_bounds(
                    low2, high2, scale
                )
                lows.append(low2)
                highs.append(high2)
        if not lows:
            continue
        envelope = cohort_bounds(min(lows), max(highs), scale)
        entry["envelope_all_models"] = envelope
        entry["arm_case_budget_left_s"] = [
            round(HARD_BUDGET_S - overhead["max"] - suite_extra["max"], 1),
            round(HARD_BUDGET_S - overhead["min"] - suite_extra["min"], 1),
        ]
        entry["fits_300_at_most_favourable_bound"] = envelope["arm_cohort_host_s"][0] <= HARD_BUDGET_S
        entry["well_under_300_at_least_favourable_bound"] = (
            envelope["arm_cohort_host_s"][1] <= WELL_UNDER_S
        )
        projections[key] = entry
    # Calibration: the M1 model applied to the RED tree's own x64 numbers of 2026-10-22.
    calibration = {
        "x64_scope_case_s_20261022_47session_A_B": red_x64,
        "arm_case_s_projected_M1": [round(min(red_x64) * min(m1), 1), round(max(red_x64) * max(m1), 1)],
        "arm_cohort_host_s_projected_M1": [
            round(min(red_x64) * min(m1) + suite_extra["min"] + overhead["min"], 1),
            round(max(red_x64) * max(m1) + suite_extra["max"] + overhead["max"], 1),
        ],
        "observed_arm_A_SCOPE_arm_single": evidence["arm"].get("A-SCOPE"),
        "observed_arm_A_SCOPE_scope_stage_host_s": 303.059,
        "reading": "the model predicts 294-349 s for the RED tree; both observed ARM runs were "
        "killed at the 300 s budget (one after the call had printed PASSED), so the model is "
        "consistent with the observed RED",
    }
    report = {
        "runs": rows,
        "groups": groups,
        "closed_evidence": evidence,
        "ratios": ratios,
        "arm_overhead_host_minus_suite_s": overhead,
        "arm_suite_minus_case_s": suite_extra,
        "projections": projections,
        "calibration_red_tree": calibration,
        "hard_budget_s": HARD_BUDGET_S,
        "well_under_reading_s": WELL_UNDER_S,
        "trees": summary,
        "inputs": {
            "receipts.json": sha(run_dir / "receipts.json"),
            "control-pins.json": sha(run_dir / "control-pins.json"),
            "trees-summary.json": sha(HERE / "trees" / "trees-summary.json"),
        },
    }
    Path(sys.argv[2]).write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({k: report[k] for k in ("groups", "ratios", "projections",
                                             "calibration_red_tree")}, indent=1))  # fmt: skip
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
