"""SB-ARM: compose report.json from the two analyses, the cited RED records and the decision text.

Reads only; writes report.json next to this script. Every number below comes from
analysis-run-01.json / analysis-run-02.json (themselves computed from the raw stdout files, whose
sha256 are listed per run) or from the closed evidence files cited with their sha256.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
EVIDENCE = Path(
    "C:/Users/NSDAA/CRYPTO/.cache/si-design/linux-vault-key-20261021/native-duration-prerequisite-v1"
)
CITED = (
    "scope-stage-runtime-RED-completed-root-review-v1.json",
    "arm-single-runtime-RED-completed-root-v1.json",
    "arm-single-runtime-RED-diagnosis-author-r11-v1.json",
    "scope-stage-RED-raw-observation-peer-addendum-r11-v1.json",
    "runtime-stopped-RED-completed-root-v1.json",
    "focused-runtime/epoch-1792650016893644400/terminal.json",
    "focused-runtime/epoch-1792650016893644400/amd64-A/receipt.json",
    "focused-runtime/epoch-1792650016893644400/amd64-B/receipt.json",
    "focused-runtime/epoch-1792650016893644400/amd64-A/report.xml",
    "focused-runtime/epoch-1792650016893644400/amd64-B/report.xml",
    "arm-single-runtime/epoch-1792654839615281300/arm64-A-SCOPE/receipt.json",
    "scope-stage-runtime/epoch-1792664267269334200/arm64-A-SCOPE/receipt.json",
)
SCRIPTS = (
    "build_trees.py",
    "inner_x64.py",
    "inner_x64_v2.py",
    "run_x64.py",
    "run_x64_v2.py",
    "analyze.py",
    "ratio_from_red_evidence.py",
    "make_report.py",
    "publish.py",
    "currency_check.py",
    "compare_work_head.py",
    "currency_addendum.py",
)


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(name: str) -> dict:
    return json.loads((HERE / name).read_text(encoding="utf-8"))


def compact_runs(analysis: dict) -> list[dict]:
    keep = (
        "tag", "variant", "cohort", "leg", "exit", "timed_out", "sound_single_case_pass",
        "call_s", "call_cpu_s", "junit_case_s", "junit_suite_s", "pytest_session_s",
        "collection_s", "inner_pin_check_and_copy_s", "host_s", "slot",
        "slot_containers_running_before", "loadavg", "stdout_sha256", "stderr_sha256",
        "junit_raw_sha256",
    )  # fmt: skip
    return [{k: row[k] for k in keep if k in row} for row in analysis["runs"]]


def main() -> int:
    run1 = load("analysis-run-01.json")
    run2 = load("analysis-run-02.json")
    cross = load("official-cross-check.json") if (HERE / "official-cross-check.json").is_file() else None
    decision = load("decision.json")
    cited = {}
    for name in CITED:
        path = EVIDENCE / name
        cited[name] = sha(path)
    red_scope = json.loads((EVIDENCE / CITED[0]).read_text(encoding="utf-8"))
    red_single = json.loads((EVIDENCE / CITED[1]).read_text(encoding="utf-8"))
    focused = json.loads((EVIDENCE / CITED[5]).read_text(encoding="utf-8"))
    report = {
        "task": "SB-ARM (si_map next) - x64 timing of the global scope-law tripwire case, then a "
        "recommendation between the two lawful options",
        "author": "Claude 85437152, workflow subagent on PR #4 worktree "
        "claude/project-status-remaining-dd262f",
        "date_local": "2026-10-23",
        "status": "X64_MEASURED_PROJECTION_DONE_RECOMMENDATION_PENDING_INDEPENDENT_REVIEW",
        "case": "tests/architecture/test_tripwires.py::test_step_1b_scope_law_holds_in_src",
        "not_done_on_purpose": [
            "no ARM job of any kind was started (no linux/arm64 container, no linux_gate.py arm64)",
            "no budget was raised: the 300 s cohort budget and the product 5 s flock budget are "
            "untouched; 300 s is used here only as the x64 kill guard",
            "no retry of the unchanged RED source on ARM; the red981 tree was timed on x64 only",
            "no product, test, config, ledger or gate file was changed; nothing tracked was written",
            "no partial or 47-of-47 credit is claimed; the 46-per-ARM-leg result stays as recorded",
            "no linux_gate.py gate run",
        ],
        "existing_RED_unchanged_and_cited": {
            "sha256": cited,
            "scope_stage_run": {k: red_scope[k] for k in (
                "status", "attempted", "exit", "hard_budget_seconds",
                "observed_host_seconds_including_cleanup", "complete_cases", "B_SCOPE",
                "retained_complete_cases_each_ARM_leg")},  # fmt: skip
            "arm_single_run": {k: red_single[k] for k in (
                "status", "complete_cases_per_ARM_leg_from_distinct_cohorts",
                "A_SCOPE_timeout124_vv1_only_completion_credit", "B_SCOPE_not_started",
                "original_AMD47x2_retained_not_repeated", "cause")},  # fmt: skip
            "arm_single_A_SCOPE_host_seconds": 301.385,
            "x64_47x2": {"status": focused["status"], "legs": focused["legs"]},
            "x64_47x2_scope_case_seconds_A_B": run1["calibration_red_tree"][
                "x64_scope_case_s_20261022_47session_A_B"
            ],
        },
        "measured_trees": run1["trees"],
        "harness": {
            "image": "sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba "
            "(trader-linux-test:c4c2f8cdce5c, the x64 gate image)",
            "container_flags": "linux/amd64, --network none, --read-only, uid 1000, 512m, "
            "cap-drop ALL, no-new-privileges, /tmp tmpfs 512 MiB, tree read-only at /prototype; "
            "one of the 6 shared slots (trader-linux-slot-N); same in-process pytest invocation as "
            "the closed ARM harness (-vv --tb=short --junitxml, tree's own pyproject addopts)",
            "runs": "run-01: 3 interleaved rounds x (5 tree variants SCOPE + red981 CLOCK, HYG, "
            "SUPPRESS) in leg A, then head and work SCOPE in leg B (26 runs, all complete); "
            "run-02: the same schedule with call CPU time and /proc/loadavg (inner_x64_v2.py), "
            "STOPPED by the author after 13 of 24 runs because the host carried 7-8 containers "
            "(runs 05, 12, 13 hit the 300 s x64 kill guard; see run-02/STOPPED-BY-AUTHOR.json); "
            "the trees are fixed snapshots, so later commits on the branch do not change them",
            "worktree_head_at_run_start": {
                "run_01": (HERE / "run-01.head.txt").read_text(encoding="utf-8").strip(),
                "run_02": (HERE / "run-02.head.txt").read_text(encoding="utf-8").strip(),
            },
            "run_02_stop_record": load("run-02/STOPPED-BY-AUTHOR.json"),
            "scripts_sha256": {name: sha(HERE / name) for name in SCRIPTS if (HERE / name).is_file()},
            "load_note": "the Docker host was shared with other lanes' gates and mutation drivers "
            "throughout; the same red981 cases ran 2.2-2.7x slower in wall time than on "
            "2026-10-22, so raw x64 seconds of 2026-10-23 are never multiplied by the "
            "2026-10-22 ratio (see analysis models)",
        },
        "results_run_01": {"groups": run1["groups"], "projections": run1["projections"]},
        "results_run_02": {"groups": run2["groups"], "projections": run2["projections"]},
        "ratios": {"run_01": run1["ratios"], "run_02": run2["ratios"]},
        "arm_overhead_from_closed_cohorts": {
            "host_minus_suite_s": run1["arm_overhead_host_minus_suite_s"],
            "suite_minus_case_s": run1["arm_suite_minus_case_s"],
        },
        "calibration_red_tree": run1["calibration_red_tree"],
        "official_tool_cross_check": cross,
        "currency_addendum_2026_10_23_2255": (
            load("currency-addendum.json")
            if (HERE / "currency-addendum.json").is_file()
            else None
        ),
        "raw_runs": {"run_01": compact_runs(run1), "run_02": compact_runs(run2)},
        "inputs_sha256": {
            name: sha(HERE / name)
            for name in (
                "analysis-run-01.json", "analysis-run-02.json", "decision.json",
                "ratio-from-red-evidence.json", "run-01/receipts.json", "run-02/receipts.json",
                "run-01/control-pins.json", "run-02/control-pins.json", "trees/trees-summary.json",
                "currency-addendum.json",
            )  # fmt: skip
            if (HERE / name).is_file()
        },
    } | decision
    (HERE / "report.json").write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")
    print(sha(HERE / "report.json"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
