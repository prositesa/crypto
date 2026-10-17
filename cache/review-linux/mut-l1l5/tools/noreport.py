"""Reproduction: a pytest leg that ends with exit 1 but writes no report is GREEN once the ledger
has no row for that leg (the strict gate of L7 and later). Review of L1; not part of the tree.

1. Copy work -> work-noreport and plant tests/unit/scaffold/test_planted_exit.py: one test that
   really fails, then one that ends the pytest process with os._exit(1) (what a product function
   with a fail-fast exit would do under test).
2. Run the gate's OWN inner pytest step (linux_gate.py inner pytest --leg=B) on that copy in the
   runner image (--network none, slot semaphore of the copy's linux_gate.py).
3. Feed the real result line into linux_gate.observe and compare with the empty ledger.

C:/Python314/python.exe -I .cache/review-linux/mut-l1l5/tools/noreport.py
"""

import shutil
import sys
from pathlib import Path

BASE = Path("C:/Users/NSDAA/CRYPTO/.cache/review-linux/mut-l1l5")
SOURCE = BASE / "work"
COPY = BASE / "work-noreport"
PLANTED = '''"""Planted by the review (copy only)."""

import os

import pytest


def test_a_real_failure() -> None:
    assert 1 + 1 == 3


def test_a_fail_fast_exit(capfd: pytest.CaptureFixture[str]) -> None:
    # The progress line of -q ends here (as it does after every 80 characters of a long run),
    # then the process ends without pytest's session hooks.
    with capfd.disabled():
        print(flush=True)
    os._exit(1)
'''


def main() -> int:
    if COPY.exists():
        shutil.rmtree(COPY)
    shutil.copytree(SOURCE, COPY, ignore=shutil.ignore_patterns("_wf"))
    (COPY / "tests" / "unit" / "scaffold" / "test_planted_exit.py").write_text(
        PLANTED, encoding="utf-8", newline="\n"
    )
    sys.path.insert(0, str(COPY))
    from scripts import linux_gate as g  # noqa: PLC0415

    assert g.ROOT == COPY
    tag, _ = g.runner_tag("amd64")
    if not g._image_exists(tag):
        print("runner image missing")
        return 3
    tests = ["tests/unit/store/test_volume.py", "tests/unit/scaffold/test_planted_exit.py"]
    spec = g.ContainerSpec(
        image=tag,
        command=g.inner_command("pytest", "--leg=B", rest=tests),
        network=False,
        mounts=(g.source_mount(g.ROOT), g.Mount(target=g.SCRATCH)),
        labels=g._labels("review-mut-l1l5", "noreport"),
    )
    log = BASE / "logs" / "noreport.log"
    outcome = g.run_container(spec, log, 1800)
    result = outcome.result
    print("container exit", outcome.exit_code, "result steps",
          {k: {kk: vv for kk, vv in v.items() if kk != "tail"} for k, v in (result or {}).get("steps", {}).items()})
    if result is None:
        return 3
    clean = {"exit": 0}
    green_leg = {"steps": {"snapshot": clean, "install": clean,
                           "pytest-A": {"exit": 0, "report": {"failures": [], "skips": {}}}}}
    tools = {"steps": {"snapshot": clean, "install": clean,
                       **{name: {"exit": 0, "errors": []} for name in g.TOOL_STEPS}}}
    observed = g.observe({"tools": tools, "pytest-A": green_leg, "pytest-B": result})
    findings, notes = g.compare(g.Ledger(), observed, "L7")
    print("pytest-B exit", observed.step_exits.get("pytest-B"), "failures seen", observed.failures)
    print("verdict with the empty (L7) ledger:", "RED" if findings else "GREEN", findings, notes)
    return 0


if __name__ == "__main__":
    sys.exit(main())
