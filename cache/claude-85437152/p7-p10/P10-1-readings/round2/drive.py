"""Round-2 checks for P10-1-readings on a scratch copy of origin/main (never the worktree).

Usage: drive.py <case> ...  Each case runs pytest unmutated or under one mutant; the mutated
file is restored byte-exact (sha256 checked). Results append to results.jsonl.
"""

import hashlib
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
TREE = os.path.join(HERE, "tree")
SHIM = (
    r"C:\Users\NSDAA\CRYPTO\.claude\worktrees\project-status-remaining-dd262f\.cache"
    r"\claude-85437152\mut\P4-23\shim"
)
PY = r"C:\Users\NSDAA\CRYPTO\.venv\Scripts\python.exe"
BT = r"C:\Users\NSDAA\CRYPTO\.cache\claude-85437152\p7-p10\pt\P10-1-readings-r2"
PE = "src/trader_domain/plan_eval.py"
PV = "src/trader_domain/plan_vocab.py"
RG = "src/trader_domain/regime_v1.py"
PR = "tests/unit/trigger/probes_r2"
DIGEST = "--deselect=tests/unit/trigger/test_plan_vocab.py::test_the_kind_table_is_pinned_append_only"

MUT = {
    "R10": (RG, 'FORMULA_TAG: Final = "regime_v1.labels.2"', 'FORMULA_TAG: Final = "regime_v1.labels.1"'),
    "V05": (
        PV,
        "            scope=KindScope.MARKET,\n            ref=_REQ,\n            not_blocks=_EVERY_BLOCK,\n",
        "            scope=KindScope.MARKET,\n            ref=_OPT,\n            not_blocks=_EVERY_BLOCK,\n",
    ),
    "P19": (PE, "RETENTION_MS: Final = 18_000_000", "RETENTION_MS: Final = 14_400_000"),
    "P14": (PE, "            if seen_ms > self.now or side == 0:", "            if side == 0:"),
    "P24": (
        PE,
        "        reference = stream.at_or_before(self.now - pred.window_s * MS_PER_S)\n        if reference is None:",
        "        reference = stream.at_or_before(self.now - pred.window_s * MS_PER_S)\n"
        "        if reference is None or (self.now - pred.window_s * MS_PER_S) - reference[0]"
        " > self.params.source_age_ms(pred.source):",
    ),
    # A candidate fix for the pre-activation late observation (LR-10 item 6): an observation at or
    # before activation updates the side and never counts as a cross.
    "FIX-PREACT": (
        PE,
        "            crossed = crossed or (memory.side not in {0, side} and side == wanted)",
        "            crossed = crossed or (\n"
        "                seen_ms > self.plan.spec.activated_at_ms\n"
        "                and memory.side not in {0, side}\n"
        "                and side == wanted\n"
        "            )",
    ),
    # A candidate fix for LR-4's upper bound (LR-10 item 2).
    "FIX-BTCAGE": (
        PE,
        '        if any(type(age) is not int for age in loose) or min(ages) <= 0:\n'
        '            raise ValueError("every max age is a positive int")\n',
        '        if any(type(age) is not int for age in loose) or min(ages) <= 0:\n'
        '            raise ValueError("every max age is a positive int")\n'
        "        if self.btc_state_max_age_ms > 70_000:\n"
        '            raise ValueError("the BTC state age is at most 70 s")\n',
    ),
}


def run(tag: str, args: list[str]) -> dict[str, object]:
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join([os.path.join(TREE, "src"), TREE, SHIM])
    env.pop("PYTHONHOME", None)
    cmd = [PY, "-m", "pytest", "-q", "-p", "no:cacheprovider", f"--basetemp={BT}\\{tag}", "-rA", *args]
    start = time.monotonic()
    proc = subprocess.run(cmd, cwd=TREE, env=env, capture_output=True, text=True, timeout=1800)
    out = proc.stdout + proc.stderr
    lines = out.strip().splitlines()
    verdicts = [ln for ln in lines if ln.startswith(("PASSED", "FAILED", "ERROR"))]
    return {
        "tag": tag,
        "rc": proc.returncode,
        "summary": lines[-1] if lines else "",
        "wall_s": round(time.monotonic() - start, 1),
        "failed": [v for v in verdicts if not v.startswith("PASSED")][:12],
        "passed_count": sum(v.startswith("PASSED") for v in verdicts),
        "e_lines": [ln for ln in lines if ln.startswith("E ")][:10],
    }


def under(mutant: str | None, tag: str, args: list[str]) -> dict[str, object]:
    if mutant is None:
        row = run(tag, args)
    else:
        rel, old, new = MUT[mutant]
        path = os.path.join(TREE, rel)
        with open(path, "rb") as handle:
            original = handle.read()
        text = original.decode()
        assert text.count(old) == 1, (mutant, old)
        try:
            with open(path, "wb") as handle:
                handle.write(text.replace(old, new).encode())
            row = run(tag, args)
        finally:
            with open(path, "wb") as handle:
                handle.write(original)
        with open(path, "rb") as handle:
            assert hashlib.sha256(handle.read()).digest() == hashlib.sha256(original).digest()
    row["mutant"] = mutant
    row["args"] = args
    with open(os.path.join(HERE, "results.jsonl"), "a", encoding="utf-8") as handle:
        handle.write(json.dumps(row) + "\n")
    print(json.dumps(row, indent=1))
    return row


TRIG = "tests/unit/trigger"
SCAN_REGIME = [
    "tests/unit/scanner/test_regime_v1.py",
    "tests/unit/scanner/test_scanner_properties.py",
    "tests/unit/scanner/test_scanner_goldens.py",
]
CASES = {
    "probes-main": (None, [PR]),
    "R10-suite": ("R10", SCAN_REGIME),
    "R10-probe": ("R10", [f"{PR}/test_rv_extra.py::test_rv_the_formula_tag_and_the_default_classifier_are_pinned"]),
    "V05-suite": ("V05", [TRIG, DIGEST, f"--ignore={PR}"]),
    "V05-probe": ("V05", [f"{PR}/test_rv_probe_s1.py"]),
    "P19-suite": ("P19", [TRIG, f"--ignore={PR}"]),
    "P19-probe": ("P19", [f"{PR}/test_rv_probe_retention.py"]),
    "P14-suite": ("P14", [TRIG, f"--ignore={PR}"]),
    "P24-probe": ("P24", [f"{PR}/test_r2_probe_reference_age.py"]),
    "PREACT-main": (None, [f"{PR}/test_r2_probe_preactivation.py"]),
    "FIXPREACT-probe": ("FIX-PREACT", [f"{PR}/test_r2_probe_preactivation.py"]),
    "FIXPREACT-suite": ("FIX-PREACT", [TRIG, f"--ignore={PR}"]),
    "FIXBTCAGE-probe": ("FIX-BTCAGE", [f"{PR}/test_rv_extra.py"]),
    "FIXBTCAGE-suite": ("FIX-BTCAGE", [TRIG, f"--ignore={PR}"]),
}

if __name__ == "__main__":
    for name in sys.argv[1:]:
        mutant, args = CASES[name]
        under(mutant, name, args)
