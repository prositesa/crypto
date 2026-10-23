"""Reviewer's round-2 proposed approval tests (test strength, SB-SI7-CACHE). Each names its mutant."""

from dataclasses import replace

import pytest

from trader_safebox.approve.fingerprints import (
    ActDecision,
    ApprovalAct,
    ApprovalItem,
    ApprovalKind,
    ApprovalRefusal,
    ApprovalRefusedError,
    canonical_content,
    content_sha256,
    decide,
    open_item,
)

NOW = 1_760_000_000_000
DAY_MS = 86_400_000
RELEASE = ApprovalKind.SAFEBOX_RELEASE
CHARTER = ApprovalKind.CHARTER_RULE
CONTENT: dict[str, object] = {"bundle_sha256": "cd" * 32, "sv": 8}
OTHER: dict[str, object] = {"bundle_sha256": "ce" * 32, "sv": 8}


def ident(number: int) -> str:
    return f"{number:032x}"


def opened(number: int, *, kind: ApprovalKind = RELEASE) -> ApprovalItem:
    return open_item(
        (),
        frozenset(),
        approval_id=ident(number),
        kind=kind,
        urgent=False,
        content=CONTENT,
        now_utc_ms=NOW,
    )


def act_for(item: ApprovalItem, *, presented: str | None = None) -> ApprovalAct:
    return ApprovalAct(
        approval_id=item.approval_id,
        kind=item.kind,
        decision=ActDecision.APPROVE,
        presented_sha256=item.content_sha256 if presented is None else presented,
    )


def reason(call: object) -> ApprovalRefusal:
    assert callable(call)
    with pytest.raises(ApprovalRefusedError) as info:
        call()
    return info.value.reason


@pytest.mark.parametrize(
    "change",
    [
        {"opened_utc_ms": -1, "expires_utc_ms": 30 * DAY_MS - 1},  # H01
        {"opened_utc_ms": True},  # H01
        {"expires_utc_ms": 2**64},  # H02
    ],
)
def test_stored_item_times_must_be_uint64(change: dict[str, object]) -> None:
    bad = replace(opened(1), **change)  # type: ignore[arg-type]

    def call() -> object:
        return open_item(
            (bad,),
            frozenset(),
            approval_id=ident(2),
            kind=CHARTER,
            urgent=False,
            content=CONTENT,
            now_utc_ms=NOW,
        )

    assert reason(call) is ApprovalRefusal.BAD_INPUT


def test_the_realistic_replay_is_named_replayed() -> None:
    item = opened(1)
    first = decide(item, act_for(item), frozenset(), current_content=CONTENT, now_utc_ms=NOW)

    def replay() -> object:  # the decided record AND the consumed set, as sbox stores them
        return decide(first.item, act_for(item), first.consumed, current_content=CONTENT, now_utc_ms=NOW)

    assert reason(replay) is ApprovalRefusal.REPLAYED  # H03


def test_an_expired_item_is_named_expired_before_a_fingerprint_mismatch() -> None:
    item = opened(1)
    other = content_sha256(RELEASE, OTHER)

    def call() -> object:
        return decide(
            item,
            act_for(item, presented=other),
            frozenset(),
            current_content=CONTENT,
            now_utc_ms=item.expires_utc_ms,
        )

    assert reason(call) is ApprovalRefusal.EXPIRED  # H04


def test_a_forged_act_with_a_consumed_id_is_named_forged() -> None:
    item = opened(1)
    other = opened(2, kind=CHARTER)

    def call() -> object:
        return decide(
            other, act_for(item), frozenset({item.approval_id}), current_content=CONTENT, now_utc_ms=NOW
        )

    assert reason(call) is ApprovalRefusal.FORGED  # H06


def test_the_canonical_size_limit_is_inclusive() -> None:
    base = len(canonical_content(RELEASE, {"x": ""}))
    fill = 262_144 - base
    assert len(canonical_content(RELEASE, {"x": "a" * fill})) == 262_144  # H05
    assert reason(lambda: canonical_content(RELEASE, {"x": "a" * (fill + 1)})) is (
        ApprovalRefusal.BAD_INPUT
    )
