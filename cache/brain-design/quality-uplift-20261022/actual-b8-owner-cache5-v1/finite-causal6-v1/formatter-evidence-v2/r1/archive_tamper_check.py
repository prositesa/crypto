"""Archive-copy tamper check of the finite6 matcher on the REAL pinned bytes (author, r1).

Adopted from the different-peer reviewer's finite6_review_archive_tamper.py (review-scratch),
rewritten to re-pin through the ``aggregate``/``epochs`` parameters of ``classify_archive``
instead of patching module constants. It reads the originals only and writes only below COPY:

1. copy every file the receipt pins and confirm the copy reproduces the receipt sha256;
2. unless ``--no-flips``: flip one byte in each copied file, one file at a time; each must be
   refused;
3. semantic tampers that keep every pin valid (the changed file is re-pinned in its peer or the
   aggregate, and the new peer/aggregate sha is passed in): each must be refused.

Run from the overlay root (it imports ``tools.native_variant_matcher``):
python -B -m tools.finite6_archive_tamper_check ARCHIVE RECEIPT COPY OUT [--no-flips]
Exit 0 when every expectation holds, 1 otherwise.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import sys
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING, Final

from tools import native_variant_matcher as m

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

# The real archive's anchors, read on purpose by this check of the same author.
REAL_AGGREGATE: Final = m._AGGREGATE  # noqa: SLF001
REAL_EPOCHS: Final = m._EPOCHS  # noqa: SLF001
V3_INDEX: Final = 2
ZERO_SHA: Final = "0" * 64
ARGUMENTS: Final = 4


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _dict(value: object) -> dict[str, object]:
    if not isinstance(value, dict):
        message = "expected a JSON object"
        raise TypeError(message)
    return value


def _list(value: object) -> list[object]:
    if not isinstance(value, list):
        message = "expected a JSON array"
        raise TypeError(message)
    return value


def _load(path: Path) -> dict[str, object]:
    loaded: object = json.loads(path.read_bytes())
    return _dict(loaded)


def _dump(path: Path, value: object) -> str:
    data = (json.dumps(value, indent=2) + "\n").encode()
    path.write_bytes(data)
    return _sha(data)


def _receipt_sha(copy: Path, aggregate: tuple[str, str], epochs: tuple[m._Epoch, ...]) -> str:
    receipt = m.classify_archive(copy, aggregate=aggregate, epochs=epochs)
    return _sha((json.dumps(receipt, indent=2, sort_keys=True) + "\n").encode())


def _outcome(
    copy: Path,
    aggregate: tuple[str, str] = REAL_AGGREGATE,
    epochs: tuple[m._Epoch, ...] = REAL_EPOCHS,
) -> str:
    try:
        return "ACCEPTED:" + _receipt_sha(copy, aggregate, epochs)
    except (OSError, ValueError) as error:
        return "REFUSED:" + type(error).__name__


def _fresh_copy(archive: Path, copy: Path, pins: dict[str, str]) -> None:
    if copy.exists():
        shutil.rmtree(copy)
    for relative, digest in pins.items():
        data = (archive / relative).read_bytes()
        if _sha(data) != digest:
            message = "an original file no longer matches its pin"
            raise ValueError(message)
        target = copy / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)


def _repin_v3_peer(copy: Path, edit: Callable[[dict[str, object]], None]) -> tuple[m._Epoch, ...]:
    """Apply ``edit`` to the v3 peer, store it, and return epochs that pin the new peer."""
    epoch = REAL_EPOCHS[V3_INDEX]
    peer = _load(copy / epoch.peer)
    edit(peer)
    sha = _dump(copy / epoch.peer, peer)
    return tuple(
        replace(item, peer_sha256=sha) if index == V3_INDEX else item
        for index, item in enumerate(REAL_EPOCHS)
    )


def _set_artifact(peer: dict[str, object], case_id: str, name: str, sha: str) -> None:
    for row in _list(peer["rows"]):
        entry = _dict(row)
        if entry["case_id"] == case_id:
            _dict(entry["raw_artifacts"])[f"{case_id}/{name}"] = sha


def _aggregate_tamper(copy: Path, edit: Callable[[dict[str, object]], None]) -> str:
    path = copy / REAL_AGGREGATE[0]
    value = _load(path)
    edit(value)
    return _outcome(copy, aggregate=(REAL_AGGREGATE[0], _dump(path, value)))


def _control_tamper(copy: Path, case_id: str, edit: Callable[[dict[str, object]], None]) -> str:
    epoch = REAL_EPOCHS[V3_INDEX]
    path = copy / epoch.directory / case_id / "control" / "source-pins.json"
    value = _load(path)
    edit(value)
    sha = _dump(path, value)
    epochs = _repin_v3_peer(
        copy, lambda peer: _set_artifact(peer, case_id, "control/source-pins.json", sha)
    )
    return _outcome(copy, epochs=epochs)


def _semantic(archive: Path, copy: Path, pins: dict[str, str]) -> dict[str, str]:
    epoch = REAL_EPOCHS[V3_INDEX]
    terminal_key = epoch.directory.replace("/", "\\") + "\\terminal.json"
    results: dict[str, str] = {}

    _fresh_copy(archive, copy, pins)
    results["A19_aggregate_credited_list_changed"] = _aggregate_tamper(
        copy, lambda value: value.__setitem__("official_credited_kills", ["BC03", "BC04"])
    )
    _fresh_copy(archive, copy, pins)
    results["A20_aggregate_terminal_pin_changed"] = _aggregate_tamper(
        copy, lambda value: _dict(value["terminal_pins"]).__setitem__(terminal_key, ZERO_SHA)
    )
    _fresh_copy(archive, copy, pins)
    results["A17_BC03_control_test_pin_changed"] = _control_tamper(
        copy,
        "BC03",
        lambda value: value.__setitem__("tests/unit/brain/test_output_check_owner.py", ZERO_SHA),
    )
    _fresh_copy(archive, copy, pins)
    results["N06_BC04_control_module_pin_changed"] = _control_tamper(
        copy,
        "BC04",
        lambda value: value.__setitem__("src/trader_domain/brain_grounding.py", ZERO_SHA),
    )

    _fresh_copy(archive, copy, pins)
    plan_path = copy / epoch.directory / "runtime-plan.json"
    plan = _load(plan_path)
    for case in _list(plan["cases"]):
        entry = _dict(case)
        if entry.get("id") == "BC03":
            _dict(entry["assertion_source_contract"])["statement"] = "assert something_else"
    plan_sha = _dump(plan_path, plan)
    epochs = _repin_v3_peer(copy, lambda peer: peer.__setitem__("plan_sha256", plan_sha))
    results["A15_BC03_plan_contract_statement_changed"] = _outcome(copy, epochs=epochs)

    _fresh_copy(archive, copy, pins)
    control_case = copy / epoch.directory / "BC05" / "control" / "case.json"
    data = control_case.read_bytes() + b"\n"
    control_case.write_bytes(data)
    epochs = _repin_v3_peer(
        copy, lambda peer: _set_artifact(peer, "BC05", "control/case.json", _sha(data))
    )
    results["N07_BC05_control_case_json_changed"] = _outcome(copy, epochs=epochs)
    return results


def _flips(copy: Path, pins: dict[str, str]) -> dict[str, str]:
    outcomes: dict[str, str] = {}
    for relative in sorted(pins):
        path = copy / relative
        original = path.read_bytes()
        flipped = bytearray(original or b"\x00")
        if original:
            flipped[len(flipped) // 2] ^= 0x01
        path.write_bytes(bytes(flipped))
        try:
            outcomes[relative] = _outcome(copy)
        finally:
            path.write_bytes(original)
    return outcomes


def main(argv: Sequence[str]) -> int:
    """Run the copy, flip and semantic checks; write OUT; exit 0 only if all hold."""
    flips_wanted = "--no-flips" not in argv
    arguments = [value for value in argv if value != "--no-flips"]
    if len(arguments) != ARGUMENTS:
        print(__doc__)
        return 2
    archive, receipt_path, copy, out = (Path(value) for value in arguments)
    expected = _sha(receipt_path.read_bytes())
    pins = {key: str(value) for key, value in _dict(_load(receipt_path)["raw_file_pins"]).items()}
    document: dict[str, object] = {
        "matcher_sha256": _sha(Path(m.__file__).read_bytes()),
        "receipt_sha256_expected": expected,
        "pinned_files": len(pins),
    }
    try:
        _fresh_copy(archive, copy, pins)
        reproduced = _outcome(copy)
        document["copy_outcome"] = reproduced
        flips = _flips(copy, pins) if flips_wanted else {}
        accepted = sorted(key for key, value in flips.items() if not value.startswith("REFUSED"))
        document["byte_flips_run"] = len(flips)
        document["byte_flips_refused"] = len(flips) - len(accepted)
        document["byte_flips_accepted"] = accepted
        semantic = _semantic(archive, copy, pins)
        document["semantic_tampers"] = semantic
    finally:
        if copy.exists():
            shutil.rmtree(copy)
    holds = (
        reproduced == "ACCEPTED:" + expected
        and not accepted
        and all(value.startswith("REFUSED") for value in semantic.values())
    )
    document["all_expectations_hold"] = holds
    out.write_text(json.dumps(document, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(document))
    return 0 if holds else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
