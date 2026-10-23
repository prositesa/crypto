"""SB-ARM: ARM/x64 per-case ratio from the CLOSED native-duration evidence (read-only).

Reads the frozen JUnit reports of the closed runs; writes nothing outside stdout.
x64 side: focused-runtime amd64-A/B (47 cases each, 2026-10-22).
ARM side: arm-single-runtime and arm-split-runtime arm64 cohorts that produced report.xml.
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from statistics import median

BASE = Path(
    "C:/Users/NSDAA/CRYPTO/.cache/si-design/linux-vault-key-20261021/native-duration-prerequisite-v1"
)
SCOPE_CASE = "tests.architecture.test_tripwires::test_step_1b_scope_law_holds_in_src"


def load(path: Path) -> tuple[dict[str, float], dict[str, str]]:
    tree = ET.parse(path)
    cases = {
        f"{tc.get('classname')}::{tc.get('name')}": float(tc.get("time") or 0.0)
        for tc in tree.iter("testcase")
    }
    suite = next(iter(tree.getroot().iter("testsuite"))).attrib
    return cases, dict(suite)


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    out: dict[str, object] = {"inputs": {}}
    x64: dict[str, dict[str, float]] = {}
    inputs: dict[str, str] = {}
    for leg in "AB":
        p = BASE / f"focused-runtime/epoch-1792650016893644400/amd64-{leg}/report.xml"
        x64[leg], suite = load(p)
        inputs[p.relative_to(BASE).as_posix()] = sha(p)
        out[f"x64_{leg}_suite"] = suite
        out[f"x64_{leg}_scope_case_seconds"] = x64[leg][SCOPE_CASE]
    arm: dict[str, dict[str, list[tuple[str, float]]]] = {"A": {}, "B": {}}
    cohorts: dict[str, object] = {}
    for p in sorted(BASE.glob("arm-*-runtime/*/arm64-*/report.xml")):
        m = re.search(r"arm64-([AB])-(\w+)", p.as_posix())
        assert m is not None
        leg = m.group(1)
        cases, suite = load(p)
        rel = p.relative_to(BASE).as_posix()
        inputs[rel] = sha(p)
        cohorts[rel] = {
            "tests": suite.get("tests"),
            "suite_time": suite.get("time"),
            "case_sum": round(sum(cases.values()), 3),
        }
        for k, v in cases.items():
            arm[leg].setdefault(k, []).append((m.group(0), v))
    out["arm_cohorts"] = cohorts
    out["inputs"] = inputs
    per_leg: dict[str, object] = {}
    for leg in "AB":
        rows = []
        for k, lst in arm[leg].items():
            xv = x64[leg].get(k)
            for cohort, av in lst:
                rows.append({"case": k, "cohort": cohort, "arm_s": av, "x64_s": xv})
        heavy = [r for r in rows if r["x64_s"] is not None and r["x64_s"] >= 0.3]
        ratios = sorted(r["arm_s"] / r["x64_s"] for r in heavy)
        per_leg[leg] = {
            "arm_distinct_cases": len(arm[leg]),
            "scope_case_in_arm_reports": SCOPE_CASE in arm[leg],
            "heavy_cases_x64_ge_0p3s": [
                {**r, "ratio": round(r["arm_s"] / r["x64_s"], 2)}
                for r in sorted(heavy, key=lambda r: -r["x64_s"])
            ],
            "ratio_min": round(ratios[0], 2) if ratios else None,
            "ratio_median": round(median(ratios), 2) if ratios else None,
            "ratio_max": round(ratios[-1], 2) if ratios else None,
            "sum_arm_heavy": round(sum(r["arm_s"] for r in heavy), 3),
            "sum_x64_heavy": round(sum(r["x64_s"] for r in heavy), 3),
        }
    out["per_leg"] = per_leg
    json.dump(out, sys.stdout, indent=1)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
