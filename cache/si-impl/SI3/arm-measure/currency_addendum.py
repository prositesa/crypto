"""SB-ARM addendum (2026-10-23 ~22:55 local): does the x64 measurement still describe the CURRENT
scope.py and tree, and what does the live tree do now?

Reads only the files of this folder (currency-check.json from currency_check.py,
compare-work-head.json from compare_work_head.py, the Windows and official Linux consoles of the
live-tree re-check) and decision.json; writes currency-addendum.json. No container is started here.
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
CALL = re.compile(
    r"^\s*([0-9.]+)s call\s+tests/architecture/test_tripwires\.py::test_step_1b", re.MULTILINE
)
INPUTS = (
    "currency_check.py",
    "currency-check.json",
    "compare_work_head.py",
    "compare-work-head.json",
    "live-windows.head.txt",
    "live-windows.pins.txt",
    "live-windows.console.txt",
    "official2.head.txt",
    "official2.status-count.txt",
    "official2.docker-before.txt",
    "official2.console.txt",
    "official2-run/pytest-B.log",
    "official2-run/summary.json",
)


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(name: str) -> dict:
    return json.loads((HERE / name).read_text(encoding="utf-8"))


def text(name: str) -> str:
    return (HERE / name).read_text(encoding="utf-8", errors="replace")


def call_seconds(name: str) -> float:
    found = CALL.findall(text(name))
    assert len(found) == 1, (name, found)
    return float(found[0])


def main() -> int:
    currency = load("currency-check.json")
    compare = load("compare-work-head.json")
    decision = load("decision.json")
    summary2 = load("official2-run/summary.json")
    head_now = currency["head_now"]
    now_head = currency["now"][f"head_now_{head_now[:9]}"]
    live_now = currency["now"]["live_worktree_now"]
    measured_work = currency["measured"]["work"]
    projection = decision["arm_projection"]
    primary = projection["working_tree_primary_M1_REL_run01"]
    envelope = projection["working_tree_envelope_all_models_run01"]
    addendum = {
        "written_local": "2026-10-23T22:55+03:00",
        "why": "the x64 series of ~20:50-22:05 measured PR #4 HEAD 0e11b73aa and the working tree "
        f"of ~20:45; the branch has since moved to {head_now} (commits 7942bc07f, 26e5f6157, "
        "bb5d6a6f7), so this addendum checks, without a new x64 timing series and without any "
        "ARM job, whether the measured numbers still describe the current scope.py and tree",
        "scope_py_unchanged_since_measurement": currency["scope_py_unchanged_since_measurement"],
        "scope_py_sha256_now": now_head["sha256"]["tests/architecture/rules/scope.py"],
        "head_now": {
            "commit": head_now,
            "files": now_head["files"],
            "src_py": now_head["src_py"],
            "src_py_bytes": now_head["src_py_bytes"],
            "scanner_and_tripwire_sha256": now_head["sha256"],
        },
        "live_worktree_now": {
            "files": live_now["files"],
            "src_py": live_now["src_py"],
            "src_py_bytes": live_now["src_py_bytes"],
            "scanner_and_tripwire_sha256": live_now["sha256"],
        },
        "src_py_bytes_scale_vs_red981": currency["src_py_bytes_scale_vs_red981"],
        "head_now_vs_measured_working_tree": {
            "src_py_same_count": compare["head_src_py"] == compare["measured_work_src_py"],
            "src_py_identical_files": compare["identical"],
            "src_py_changed_files": compare["changed"],
            "src_py_added_or_removed": compare["only_in_head"] + compare["only_in_measured_work"],
            "src_py_bytes_ratio": round(now_head["src_py_bytes"] / measured_work["src_py_bytes"], 4),
            "scanner_files": "scope.py, scope_kr.py, scope_sb.py, sources.py and "
            "test_tripwires.py at HEAD now are identical to the measured working tree; scope_mv.py "
            "differs (MV grant table, applied after the scan)",
        },
        "reading": "The CURRENT scope.py (a8ad7f61) is the one measured. The committed HEAD's src/ "
        "is the measured working tree's src/ (same 278 modules, 272 byte-identical, 6 edited, "
        "+0.18 % bytes), so the working-tree figures now apply to the committed branch: x64 "
        "relative cost 1.45-1.51x the RED tree's case and, on the primary model, a projected ARM "
        f"case of {primary['arm_case_s']} s and ARM SCOPE cohort of "
        f"{primary['arm_cohort_host_s']} s (all-model envelope {envelope['arm_cohort_host_s']} s), "
        "above the 300 s budget. The live worktree has grown again (289 src modules, 1.318x the "
        "RED tree's src bytes). Verdict (NOT well under 300 s) and recommendation (OPTION 2) are "
        "unchanged. No new x64 timing series was run: the scanner is unchanged and the scanned "
        "src/ only grew (HEAD: the same modules plus 0.18 % bytes; live: more modules), so a new "
        "series is not expected to reverse the verdict; this is an inference, not a measurement.",
        "live_tree_recheck": {
            "worktree_head": text("official2.head.txt").strip(),
            "status_short_count": int(text("official2.status-count.txt").strip()),
            "live_pins_at_windows_run": text("live-windows.pins.txt").splitlines(),
            "windows": {
                "command": "PYTHONPATH=<worktree>/src C:/Users/NSDAA/CRYPTO/.venv/Scripts/"
                "python.exe -m pytest -q -p no:cacheprovider --basetemp=<worktree>/.cache/"
                "claude-85437152/pt/SB-ARM tests/architecture/test_tripwires.py::"
                "test_step_1b_scope_law_holds_in_src --durations=0 -vv",
                "passed": "1 passed" in text("live-windows.console.txt"),
                "call_seconds": call_seconds("live-windows.console.txt"),
            },
            "official_linux_x64_leg_B": {
                "command": "C:/Python314/python.exe -I scripts/linux_gate.py pytest --leg B "
                "--label SB-ARM-x64 -- tests/architecture/test_tripwires.py::"
                "test_step_1b_scope_law_holds_in_src -p no:cacheprovider --durations=0 -vv",
                "verdict": summary2["verdict"],
                "started_utc": summary2["started_utc"],
                "machine": summary2["machine"],
                "python": summary2["python"],
                "snapshot_files": summary2["steps"]["snapshot"]["files"],
                "step_seconds": {k: v["seconds"] for k, v in summary2["steps"].items()},
                "call_seconds": call_seconds("official2.console.txt"),
                "outcomes": summary2["steps"]["pytest-B"]["report"]["outcomes"],
                "host_containers_at_start": text("official2.docker-before.txt").splitlines(),
                "gate_log_directory": ".cache/linux-gate/SB-ARM-x64/run-0002 in the worktree "
                "(copied to official2-run/)",
            },
            "load_note": "both live-tree timings ran on a shared, busy host (5 gate slots and an "
            "SI3 reviewer mutation container were up when the Linux leg started); they are "
            "pass/fail checks and are not used in the ARM projection",
            "finding_update_for_the_lead": "The live-tree RED of ~22:05 (three SCOPE-URL literals "
            "in src/trader/adapters/bybit/settings.py:43-45) no longer reproduces: at ~22:53 the "
            "case PASSED on the live worktree on Windows and on the official x64 leg B (GREEN). "
            "The MV lane's scope_mv.py on disk has changed since (see the pins); SB-ARM changed "
            "nothing there.",
            "case_function_unchanged": "test_step_1b_scope_law_holds_in_src has the same source "
            "at HEAD and in the live worktree (the uncommitted test_tripwires.py edits are the "
            "Kraken lane's KR4 SCOPE-STREAM rows and imports)",
        },
        "files_sha256": {name: sha(HERE / name) for name in INPUTS},
    }
    (HERE / "currency-addendum.json").write_text(
        json.dumps(addendum, indent=1) + "\n", encoding="utf-8"
    )
    print(sha(HERE / "currency-addendum.json"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
