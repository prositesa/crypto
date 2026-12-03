"""Portable workflow controls over frozen source and a sparse public Git fixture.

The child executes the original adoption/classifier/current-pin controls. This
module proves no product, deployment, Linux acceptance or phase-closure result.
Subject and both control scripts are compiled before any child launch. The
child retains the original parent controls and three prior contexts before the
four original paper_runtime/paper_service fields and the exact protection field.
"""

import json
import sys
from pathlib import Path
from typing import cast

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.scaffold.test_hypothesis import run_bounded

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures" / "p18_workflow_pins"


def test_p18_adopted_historical_pins_and_current_pin_refusal(tmp_path: Path) -> None:
    metadata = json.loads((FIXTURES / "source.json").read_text(encoding="utf-8"))
    subject_bytes = (FIXTURES / "pregate.py.txt").read_bytes()
    control_bytes = (FIXTURES / "historical_pin_child_controls.py.txt").read_bytes()
    parent_control_bytes = (FIXTURES / "p5_adopted_pin_controls.py.txt").read_bytes()
    subject = tmp_path / "pregate.py"
    controls = tmp_path / "historical_pin_child_controls.py"
    parent_controls = tmp_path / "p5_adopted_pin_controls.py"
    compile(subject_bytes, str(subject), "exec", dont_inherit=True)
    compile(control_bytes, str(controls), "exec", dont_inherit=True)
    compile(parent_control_bytes, str(parent_controls), "exec", dont_inherit=True)
    subject.write_bytes(subject_bytes)
    controls.write_bytes(control_bytes)
    parent_controls.write_bytes(parent_control_bytes)

    repository = tmp_path / "public-history.git"
    initialized = run_bounded(
        ["git", "init", "--bare", "--template=", str(repository)],
        cwd=tmp_path,
        env=None,
        timeout_s=FUNCTIONAL_JOURNAL_WAIT_MS / 1000,
    )
    assert initialized.returncode == 0, initialized.stderr
    with (FIXTURES / "public-git.pack").open("rb") as packed:
        indexed = run_bounded(
            ["git", "-C", str(repository), "index-pack", "--stdin"],
            cwd=tmp_path,
            env=None,
            timeout_s=FUNCTIONAL_JOURNAL_WAIT_MS / 1000,
            stdin=packed.fileno(),
            text=False,
        )
    assert indexed.returncode == 0, indexed.stderr
    control_base = cast("str", metadata["control_base_head"])
    (repository / "HEAD").write_text(control_base + "\n", encoding="utf-8")
    completed = run_bounded(
        [
            sys.executable,
            "-I",
            "-B",
            str(controls),
            str(repository),
            str(subject),
            str(parent_controls),
        ],
        cwd=tmp_path,
        env=None,
        timeout_s=FUNCTIONAL_JOURNAL_WAIT_MS / 1000,
    )
    assert completed.returncode == 0, completed.stderr
    assert completed.stdout == (
        "P12_HISTORICAL_EIGHT_PIN_CHILD_CONTROLS GREEN; workflow-only, not phase acceptance\n"
    )
