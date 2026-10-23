"""Proposed checks for the SB-SI3-CONS tooling (reviewer, test strength). Each one FAILS on the
current tools/evidence (that failure is the finding) and passes once the stated fix is made.
Run from review-scratch/test-strength:  python -m pytest -q -p no:cacheprovider proposed/test_tooling_review.py
"""

import json
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
import vpp_harness as h  # noqa: E402

CAND = Path("C:/Users/NSDAA/CRYPTO/.cache/si-impl/SI3/candidate")
B = h.BASE


def test_rebase_map_block_equal_everywhere_matches_its_own_hashes() -> None:
    # build_rebase_map.py:430-432 iterates `for side in blocks` after adding the
    # "block_equal_everywhere" key to `blocks`; fix: iterate the four sides explicitly.
    blocks = json.loads((CAND.parent / "rebase-map.json").read_bytes())["pyproject_blocks"]
    sides = ("main", "pr", "worktree", "candidate")
    for contract, flag in blocks["block_equal_everywhere"].items():
        assert flag == (len({blocks[s][contract]["sha256"] for s in sides}) == 1), contract


def test_verifier_fails_when_a_pinned_evidence_file_is_deleted() -> None:
    # verify_part_pins.check_part collects `missing` but never adds it to `problems`.
    deleted = {h.norm(B / "held-auth-reader-v1/close_runtime_four_packet_linux_01a16039_v1.py")}
    assert h.run_part("held-auth-reader", deleted=deleted)["verdict"] == "MISMATCH"


def test_verifier_does_not_satisfy_a_pin_with_another_parts_twin() -> None:
    # Single-pin groups are ranked over every folder of every part; an identical copy in
    # authenticated-payload-v1/mutation-run0001 satisfies subkeys' own mutation-run pin.
    flipped = h.flip(B / "subkeys-v1/mutation-run0001/source/pyproject.toml")
    assert h.run_part("subkeys", overlay=flipped)["verdict"] == "MISMATCH"


def test_verifier_fails_when_handoff_records_no_closure_prefix_of_a_part() -> None:
    # handoff_lines() is recorded, never judged (verify_part_pins.check_part:385): with every
    # closure prefix scrubbed from HANDOFF the part still verifies. Fix: a part whose CLOSED
    # root/peer documents have no HANDOFF line is a problem; the other documents must stay
    # reachable from an anchored one through the verified links.
    record = json.loads((CAND / "evidence/part-pins.json").read_bytes())
    prefixes = {d["recorded_prefix"] for p in record["parts"] for d in p["closure_documents"].values()}
    handoff = Path("C:/Users/NSDAA/CRYPTO/docs/HANDOFF.md").read_text(encoding="utf-8")
    for prefix in prefixes:
        handoff = handoff.replace(prefix, "")
    assert h.run_part("held-auth-reader", handoff_text=handoff)["verdict"] == "MISMATCH"


@pytest.mark.parametrize("leg", ["linux-gate-vault-tmpfs/leg-A", "linux-gate-vault-tmpfs/leg-B"])
def test_union_run_snapshot_is_exactly_archive_plus_overlay(leg: str) -> None:
    # git archive 8bf76011 (1092 files) + 38 new candidate paths, pruned as linux_gate.snapshot:
    # 1130 files / 127 directories (review-scratch/test-strength/scratch-count.json).
    snap = json.loads((CAND / "evidence" / leg / "summary.json").read_bytes())["steps"]["snapshot"]
    assert (snap["files"], snap["directories"]) == (1130, 127)
