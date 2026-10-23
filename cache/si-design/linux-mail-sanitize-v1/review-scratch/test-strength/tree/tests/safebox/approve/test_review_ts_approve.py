"""Reviewer's proposed approval tests (test strength, SB-SI7-CACHE). Each names its mutant."""

from dataclasses import replace

import pytest

from trader_safebox.approve.fingerprints import (
    APPROVAL_TABLE_FIELDS,
    ActDecision,
    ApprovalAct,
    ApprovalItem,
    ApprovalKind,
    ApprovalRefusal,
    ApprovalRefusedError,
    content_sha256,
    decide,
    open_item,
)

NOW = 1_760_000_000_000
RELEASE = ApprovalKind.SAFEBOX_RELEASE
CHARTER = ApprovalKind.CHARTER_RULE
CONTENT: dict[str, object] = {"bundle_sha256": "cd" * 32, "sv": 8}


def ident(number: int) -> str:
    return f"{number:032x}"


def opened(
    number: int, *, kind: ApprovalKind = RELEASE, items: tuple[ApprovalItem, ...] = ()
) -> ApprovalItem:
    return open_item(
        items,
        frozenset(),
        approval_id=ident(number),
        kind=kind,
        urgent=False,
        content=CONTENT,
        now_utc_ms=NOW,
    )


def reason(call: object) -> ApprovalRefusal:
    assert callable(call)
    with pytest.raises(ApprovalRefusedError) as info:
        call()
    return info.value.reason


@pytest.mark.parametrize("other", [CHARTER, ApprovalKind.LAPTOP_BUNDLE])
def test_an_open_item_of_another_kind_does_not_fill_the_release_slot(other: ApprovalKind) -> None:
    first = opened(1, kind=other)  # F01
    assert opened(2, items=(first,)).kind is RELEASE


def test_the_depth_limit_is_exact() -> None:
    value: object = "deep"
    for _ in range(16):
        value = [value]
    assert reason(lambda: content_sha256(RELEASE, {"x": value})) is ApprovalRefusal.BAD_INPUT  # F02


@pytest.mark.parametrize("number", [2**64 - 1, -(2**63)])
def test_the_integer_bounds_are_inclusive(number: int) -> None:
    assert len(content_sha256(RELEASE, {"x": number})) == 64  # F04, F10


def test_a_key_that_is_not_utf8_is_refused() -> None:
    assert reason(lambda: content_sha256(RELEASE, {"\ud800": 1})) is ApprovalRefusal.BAD_INPUT  # F05


@pytest.mark.parametrize(
    "change",
    [
        {"approval_id": "X" * 32},  # F06
        {"state": "OPEN"},  # F07
        {"kind": "SAFEBOX_RELEASE"},  # F08
        {"urgent": 0},  # F11
    ],
)
def test_a_stored_item_with_a_field_of_the_wrong_type_is_refused(change: dict[str, object]) -> None:
    bad = replace(opened(1), **change)  # type: ignore[arg-type]
    assert reason(lambda: opened(2, kind=CHARTER, items=(bad,))) is ApprovalRefusal.BAD_INPUT


def test_an_act_whose_decision_is_a_plain_string_is_refused() -> None:
    item = opened(1)
    act = ApprovalAct(
        approval_id=item.approval_id,
        kind=RELEASE,
        decision="APPROVE",  # type: ignore[arg-type]
        presented_sha256=item.content_sha256,
    )

    def call() -> object:
        return decide(item, act, frozenset(), current_content=CONTENT, now_utc_ms=NOW)

    assert reason(call) is ApprovalRefusal.BAD_INPUT  # F09
    assert ActDecision.APPROVE == "APPROVE"


def test_the_approval_field_set_is_pinned() -> None:
    assert APPROVAL_TABLE_FIELDS == frozenset(  # T13, T14
        {
            "approval_id",
            "content_sha256",
            "presented_sha256",
            "canonical_content",
            "consumed",
            "consumed_ids",
            "install_token",
            "rollback_token",
            "signature",
        }
    )
