"""Fresh byte-owned replay equivalence and hostile anchors; no timing/default change."""

from __future__ import annotations

from typing import TypedDict

import pytest

from tests.unit.risk.test_cash_requirement import _anchors, _fees, _oracles
from tests.unit.risk.test_paper_native_context import RELEASE, native_context, paper_native_case
from tests.unit.risk.test_reservation_factory import _case
from trader.risk.cash import opening_cash_requirement_from_context
from trader.risk.reservations import _reservation_from_replayed, reservation_spec_from_context
from trader_domain.risk_replay import (
    DecisionContextV2,
    DecisionContextV3,
    ReplayedDecision,
    _decode_replayed_context,
)


class Anchors(TypedDict):
    expected_context_hash: str
    expected_release_sha256: str
    expected_record_bytes: bytes


def evidence(version: int) -> tuple[DecisionContextV2 | DecisionContextV3, bytes, Anchors]:
    if version == 2:
        context, _answer, rows = _anchors(_fees(_case()))
        refs: Anchors = {
            "expected_context_hash": rows["expected_context_hash"],
            "expected_release_sha256": rows["expected_release_sha256"],
            "expected_record_bytes": rows["expected_record_bytes"],
        }
        return context, context.to_bytes(), refs
    native = native_context(paper_native_case())
    return (
        native,
        native.to_bytes(),
        {
            "expected_context_hash": native.context_hash,
            "expected_release_sha256": RELEASE,
            "expected_record_bytes": native.cited_record().to_json().encode("ascii"),
        },
    )


@pytest.mark.parametrize("version", [2, 3])
def test_fresh_byte_replay_equals_original_public_reconstruction_and_reservation(
    version: int,
) -> None:
    original, data, refs = evidence(version)
    expected = original.replay(**refs)  # Original public reconstruction/StageB is retained.
    fresh, replayed = _decode_replayed_context(data, **refs)
    assert fresh is not original
    assert fresh.payload.decision.inputs is not original.payload.decision.inputs
    assert replayed == expected
    assert fresh.to_bytes() == data
    assert replayed.record.to_json().encode("ascii") == refs["expected_record_bytes"]
    assert _reservation_from_replayed(fresh, replayed) == reservation_spec_from_context(
        data, **refs
    )


def test_unchanged_independent_native_cash_oracles_hold_after_local_replay_reuse() -> None:
    case = _fees(_case())
    context, answer, refs = _anchors(case)
    requirement = opening_cash_requirement_from_context(context.to_bytes(), **refs)
    e_usd, v_usd, price = _oracles(case, answer)
    assert (requirement.e_usd, requirement.v_usd) == (e_usd, v_usd)
    assert requirement.collateral_usd_price == price
    assert requirement.reservation_spec == reservation_spec_from_context(context.to_bytes(), **refs)


@pytest.mark.parametrize("version", [2, 3])
@pytest.mark.parametrize("corrupt", ["context", "release", "record", "bytes", "mutable"])
def test_every_external_anchor_and_exact_byte_custody_remains_mandatory(
    version: int, corrupt: str
) -> None:
    original, data, refs = evidence(version)
    if corrupt == "context":
        refs["expected_context_hash"] = "f" * 64
    elif corrupt == "release":
        refs["expected_release_sha256"] = "f" * 64
    elif corrupt == "record":
        refs["expected_record_bytes"] += b" "
    elif corrupt == "bytes":
        data += b" "
    if corrupt == "mutable":
        with pytest.raises(ValueError, match="canonical bytes"):
            _decode_replayed_context(bytearray(data), **refs)  # type: ignore[arg-type]
    else:
        match = {
            "context": (
                "v2 context differs from the external context reference"
                if version == 2
                else "canonical bytes or external reference changed"
            ),
            "release": "external release reference",
            "record": "external record bytes are not canonical",
            "bytes": (
                "v2 context bytes are not canonical"
                if version == 2
                else "canonical bytes or external reference changed"
            ),
        }[corrupt]
        with pytest.raises(ValueError, match=match):
            _decode_replayed_context(data, **refs)
    assert original.context_hash != "f" * 64


@pytest.mark.parametrize("version", [2, 3])
def test_mutated_nested_caller_graph_is_revalidated_and_never_cached_between_calls(
    version: int,
) -> None:
    original, data, refs = evidence(version)
    first, answer = _decode_replayed_context(data, **refs)
    assert answer == original.replay(**refs)
    inputs = first.payload.decision.inputs
    object.__setattr__(inputs, "now_utc_ns", inputs.now_utc_ns + 1)
    with pytest.raises(ValueError, match="context hash"):
        first.replay(**refs)  # Public model API must not trust even its previously checked object.
    second, repeated = _decode_replayed_context(data, **refs)
    assert second is not first
    assert second.payload.decision.inputs is not inputs
    assert second.to_bytes() == data
    assert repeated == answer
    object.__setattr__(original.payload.decision.inputs, "now_utc_ns", inputs.now_utc_ns)
    with pytest.raises(ValueError, match="context hash"):
        original.replay(**refs)


@pytest.mark.parametrize("version", [2, 3])
@pytest.mark.parametrize("anchor", ["release", "record"])
def test_inherited_public_replay_cannot_dispatch_to_hostile_new_checked_hook(
    version: int, anchor: str
) -> None:
    original, data, refs = evidence(version)
    forged = original.replay(**refs)
    calls: list[tuple[str, str, bytes]] = []

    class HostileV2(DecisionContextV2):
        def _replay_checked(
            self, *, expected_release_sha256: str, expected_record_bytes: bytes
        ) -> ReplayedDecision:
            calls.append(("v2", expected_release_sha256, expected_record_bytes))
            return forged

    class HostileV3(DecisionContextV3):
        def _replay_checked(
            self, *, expected_release_sha256: str, expected_record_bytes: bytes
        ) -> ReplayedDecision:
            calls.append(("v3", expected_release_sha256, expected_record_bytes))
            return forged

    hostile = (
        HostileV2.from_bytes(data, expected_context_hash=refs["expected_context_hash"])
        if version == 2
        else HostileV3.from_bytes(data, expected_context_hash=refs["expected_context_hash"])
    )
    assert type(hostile) is (HostileV2 if version == 2 else HostileV3)
    if anchor == "release":
        refs["expected_release_sha256"] = "f" * 64
        match = "external release reference"
    else:
        refs["expected_record_bytes"] += b" "
        match = "external record bytes are not canonical"
    with pytest.raises(ValueError, match=match):
        hostile.replay(**refs)
    assert calls == []  # Neither inherited public API may call the new untrusted hook.
