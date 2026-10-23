"""Reviewer archive-copy tamper check for DQ-FINITE6-MATCHER (reads the originals, writes only a copy).

1. Copy the 101 pinned raw files into review-scratch/arch-copy and confirm the copy reproduces the
   receipt sha256 7630c4e0... exactly.
2. Flip one byte in each of the 101 copied files, one at a time: every flip must be refused.
3. Re-pinned semantic tampers that reach the classify_archive/_classify_case checks that the unit
   suite cannot reach (A15, A17, A19, A20): each must be refused by the original matcher.
Usage: python finite6_review_archive_tamper.py [MATCHER_PATH] [OUT_NAME]
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import shutil
import sys
from pathlib import Path

HERE = Path(
    r"C:/Users/NSDAA/CRYPTO/.cache/brain-design/quality-uplift-20261022/actual-b8-owner-cache5-v1"
    r"/finite-causal6-v1/formatter-evidence-v2/review-scratch"
)
ARCHIVE = HERE.parent.parent
COPY = HERE / "arch-copy"
RECEIPT = HERE.parent / "classification-receipt-v2.json"
BASE = "7630c4e0769c406a1b4a77bb5c14e9e54e28ee85fc8423fce2d7f36cd8181c0a"
MATCHER = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "ov" / "tools" / "native_variant_matcher.py"
OUT = sys.argv[2] if len(sys.argv) > 2 else "archive-tamper-results.json"


def load():
    spec = importlib.util.spec_from_file_location("nvm_review", MATCHER)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["nvm_review"] = module
    spec.loader.exec_module(module)
    return module


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def body(m, root: Path) -> str:
    receipt = m.classify_archive(root)
    return sha((json.dumps(receipt, indent=2, sort_keys=True) + "\n").encode())


def refused(m, root: Path) -> str:
    try:
        return "ACCEPTED:" + body(m, root)
    except (OSError, ValueError) as error:
        return "REFUSED:" + type(error).__name__


def fresh_copy(pins: dict[str, str]) -> None:
    if COPY.exists():
        shutil.rmtree(COPY)
    for relative, digest in pins.items():
        source = ARCHIVE / relative
        data = source.read_bytes()
        assert sha(data) == digest, relative
        target = COPY / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)


def rewrite_json(relative: str, edit) -> str:
    path = COPY / relative
    value = json.loads(path.read_bytes())
    edit(value)
    data = (json.dumps(value, indent=2) + "\n").encode()
    path.write_bytes(data)
    return sha(data)


def main() -> int:
    m = load()
    pins: dict[str, str] = json.loads(RECEIPT.read_bytes())["raw_file_pins"]
    out: dict[str, object] = {"matcher_sha256": sha(MATCHER.read_bytes()), "pinned_files": len(pins)}
    fresh_copy(pins)
    out["copy_receipt_sha256"] = body(m, COPY)
    out["copy_reproduces_receipt"] = out["copy_receipt_sha256"] == BASE

    flips: dict[str, str] = {}
    for relative in sorted(pins):
        path = COPY / relative
        original = path.read_bytes()
        flipped = bytearray(original or b"\x00")
        if original:
            flipped[len(flipped) // 2] ^= 0x01
        path.write_bytes(bytes(flipped))
        try:
            flips[relative] = refused(m, COPY)
        finally:
            path.write_bytes(original)
    out["byte_flips_refused"] = sum(v.startswith("REFUSED") for v in flips.values())
    out["byte_flips_accepted"] = [k for k, v in flips.items() if not v.startswith("REFUSED")]

    epoch3 = m._EPOCHS[2]
    semantic: dict[str, str] = {}

    # A19: aggregate credited list changed and re-pinned through _AGGREGATE.
    fresh_copy(pins)
    agg_sha = rewrite_json(m._AGGREGATE[0], lambda v: v.__setitem__("official_credited_kills", ["BC03", "BC04"]))
    saved_agg = m._AGGREGATE
    m._AGGREGATE = (m._AGGREGATE[0], agg_sha)
    try:
        semantic["A19_aggregate_credited_list_changed"] = refused(m, COPY)
    finally:
        m._AGGREGATE = saved_agg

    # A20: aggregate terminal pin for epoch v3 changed and re-pinned.
    fresh_copy(pins)
    key = epoch3.directory.replace("/", "\\") + "\\terminal.json"
    agg_sha = rewrite_json(m._AGGREGATE[0], lambda v: v["terminal_pins"].__setitem__(key, "0" * 64))
    m._AGGREGATE = (m._AGGREGATE[0], agg_sha)
    try:
        semantic["A20_aggregate_terminal_pin_changed"] = refused(m, COPY)
    finally:
        m._AGGREGATE = saved_agg

    def repin_peer(edit) -> None:
        peer_rel = epoch3.peer
        peer_path = COPY / peer_rel
        value = json.loads(peer_path.read_bytes())
        edit(value)
        data = json.dumps(value, indent=1).encode()
        peer_path.write_bytes(data)
        epochs = list(m._EPOCHS)
        epochs[2] = m._Epoch(epoch3.directory, peer_rel, sha(data), epoch3.case_ids, epoch3.legacy_rule)
        m._EPOCHS = tuple(epochs)

    saved_epochs = m._EPOCHS

    # A17: control/source-pins.json of BC03 changed, re-pinned in the v3 peer row.
    fresh_copy(pins)
    control_rel = f"{epoch3.directory}/BC03/control/source-pins.json"
    control_value = json.loads((COPY / control_rel).read_bytes())
    test_key = "tests/unit/brain/test_output_check_owner.py"; assert test_key in control_value
    control_value[test_key] = "0" * 64
    control_data = json.dumps(control_value, indent=2).encode()
    (COPY / control_rel).write_bytes(control_data)

    def edit_control(peer):
        for row in peer["rows"]:
            if row["case_id"] == "BC03":
                row["raw_artifacts"]["BC03/control/source-pins.json"] = sha(control_data)

    repin_peer(edit_control)
    try:
        semantic["A17_control_source_pin_changed"] = refused(m, COPY)
    finally:
        m._EPOCHS = saved_epochs

    # A15: v3 runtime plan statement of BC03 changed, re-pinned in the v3 peer.
    fresh_copy(pins)
    plan_rel = f"{epoch3.directory}/runtime-plan.json"
    plan_value = json.loads((COPY / plan_rel).read_bytes())
    for case in plan_value["cases"]:
        if case.get("id") == "BC03":
            case["assertion_source_contract"]["statement"] = "assert something_else"
    plan_data = json.dumps(plan_value, indent=2).encode()
    (COPY / plan_rel).write_bytes(plan_data)
    repin_peer(lambda peer: peer.__setitem__("plan_sha256", sha(plan_data)))
    try:
        semantic["A15_plan_contract_statement_changed"] = refused(m, COPY)
    finally:
        m._EPOCHS = saved_epochs

    out["semantic_tampers"] = semantic
    out["byte_flip_detail"] = flips
    shutil.rmtree(COPY)
    (HERE / OUT).write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in out.items() if k != "byte_flip_detail"}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
