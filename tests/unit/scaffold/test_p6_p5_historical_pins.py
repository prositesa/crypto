"""Actual P5 published JSON/source pairs, checked without loading product code."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
PUBLICATION = "62d262d470a7387896c45f2132e5ab33a9e0123b"
PRODUCT = "e5298ce0fc3ca2a1e6ea387ade833e6d0fc02685"
LEDGER = "docs/evidence/phase-5/exit-evidence.json"
EXIT = "docs/evidence/phase-5/phase-exit.json"
REPORT = "docs/evidence/phase-5/report.md"
BOOTSTRAP = "src/trader/sys/service/execution_bootstrap.py"
BOOTSTRAP_TEST = "tests/unit/service/test_default_paper_bootstrap.py"
POSTURE = "tests/unit/config/test_posture_and_phase_gate.py"
LEDGER_SHA = "19abd92342391e5fe4cb2786ce7da9435b655d8bfe7084e7b080479a61c67a34"
REPORT_SHA = "d56a1f3c6ba6119d8b15f1ed6b5e3820eceab0870992d8e175ae80b06fcacb8e"


def _load(name: str) -> dict:
    path = ROOT / "tools" / name
    namespace = {"__name__": "isolated_pregate_control", "__file__": str(path)}
    exec(compile(path.read_bytes(), str(path), "exec"), namespace)  # noqa: S102 -- Candidate only.
    return namespace


@pytest.fixture(scope="module")
def setup() -> tuple[dict, dict, dict[tuple[str, str], bytes]]:
    old = _load("p6_p5_pregate_before.py")
    candidate = _load("p6_p5_pregate_candidate.py")
    directory = ROOT / "tools/p6_p5_inputs"
    entries = json.loads((directory / "objects.json").read_text(encoding="utf-8"))
    objects = {}
    for entry in entries:
        data = (directory / (entry["sha256"] + ".bin")).read_bytes()
        assert hashlib.sha256(data).hexdigest() == entry["sha256"]
        objects[entry["head"], entry["path"]] = data
    assert objects[PUBLICATION, LEDGER] == (ROOT / LEDGER).read_bytes()
    assert objects[PUBLICATION, EXIT] == (ROOT / EXIT).read_bytes()
    return old, candidate, objects


def read(objects: dict[tuple[str, str], bytes], head: str, path: str) -> bytes:
    try:
        return objects[head, path]
    except KeyError as error:
        raise FileNotFoundError((head, path)) from error


def test_original_exact_14_and_phase_runner_pins_remain_verified(
    setup: tuple[dict, dict, dict[tuple[str, str], bytes]],
) -> None:
    before, candidate, objects = setup
    for guard in (before, candidate):
        ledger = guard["verified_p5_ledger_pins"](
            LEDGER, objects[PUBLICATION, LEDGER], lambda head, path: read(objects, head, path)
        )
        phase = guard["verified_p5_ledger_pins"](
            EXIT, objects[PUBLICATION, EXIT], lambda head, path: read(objects, head, path)
        )
        assert ledger[984, "src/trader/sys/service/paper_recovery.py"]
        assert ledger[2174, "scripts/linux_gate.py"]
        assert phase[7, "scripts/linux_gate.py"]


def test_actual_published_p5_source_and_baseline_references_are_historical(
    setup: tuple[dict, dict, dict[tuple[str, str], bytes]],
) -> None:
    before, candidate, objects = setup
    consume = lambda guard, path: guard["verified_p5_ledger_pins"](  # noqa: E731 -- Same callback contract.
        path, objects[PUBLICATION, path], lambda head, target: read(objects, head, target)
    )
    old = consume(before, LEDGER)
    assert (504, BOOTSTRAP) not in old
    assert (2516, LEDGER) not in old
    ledger = consume(candidate, LEDGER)
    phase = consume(candidate, EXIT)
    assert (
        ledger[504, BOOTSTRAP] == "e77f082a064fb501a814415be8b0bf453b0f0b82e60279df4b010b9da3ae3543"
    )
    assert (
        ledger[505, BOOTSTRAP_TEST]
        == "aec82b9ece58c2c4a6fca53dae1047d97581d26308c0fe5d1a6b82b8090614c6"
    )
    assert (
        ledger[1999, POSTURE]
        == ledger[2036, POSTURE]
        == "9a9f898e8f907fc68dbcfc83868919b461962aad8852a0d32a6798b40f385dbb"
    )
    old_rows = [
        2516,
        2561,
        2603,
        2653,
        2696,
        2735,
        2748,
        2779,
        2817,
        2855,
        2901,
        2943,
        2989,
        3031,
        3048,
        3083,
        3126,
        3161,
        3196,
        3235,
        3273,
    ]
    assert all(ledger[line, LEDGER] == LEDGER_SHA for line in old_rows)
    assert ledger[3279, REPORT] == REPORT_SHA
    assert phase[387, LEDGER] == LEDGER_SHA
    assert phase[393, REPORT] == REPORT_SHA
    assert (2516, REPORT) not in ledger


def test_modified_or_foreign_consumer_and_wrong_historical_objects_never_authorize(
    setup: tuple[dict, dict, dict[tuple[str, str], bytes]],
) -> None:
    _, guard, objects = setup
    raw = objects[PUBLICATION, LEDGER]
    get = lambda head, path: read(objects, head, path)  # noqa: E731 -- Original read callback.
    assert guard["verified_p5_ledger_pins"](LEDGER, raw + b" ", get) == {}
    assert guard["verified_p5_ledger_pins"]("elsewhere.json", raw, get) == {}
    altered = dict(objects)
    altered[PRODUCT, LEDGER] += b" "
    result = guard["verified_p5_ledger_pins"](LEDGER, raw, lambda h, p: read(altered, h, p))
    assert (2516, LEDGER) not in result
    assert (3273, LEDGER) not in result
    altered = dict(objects)
    altered[PUBLICATION, LEDGER] += b" "
    assert guard["verified_p5_ledger_pins"](LEDGER, raw, lambda h, p: read(altered, h, p)) == {}
    altered = dict(objects)
    altered[PUBLICATION, EXIT] += b" "
    result = guard["verified_p5_ledger_pins"](LEDGER, raw, lambda h, p: read(altered, h, p))
    assert (504, BOOTSTRAP) not in result
    assert (2516, LEDGER) not in result
    altered = dict(objects)
    altered.pop(("9560c5714975be6befa595e8c05f2b9d6312da4e", BOOTSTRAP))
    result = guard["verified_p5_ledger_pins"](LEDGER, raw, lambda h, p: read(altered, h, p))
    assert (504, BOOTSTRAP) not in result
    assert (984, "src/trader/sys/service/paper_recovery.py") in result
