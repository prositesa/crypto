"""Approval fingerprints and the approval-item rules (si-design 4.8, 4.13, 4.16, 4.17; task SI7).

SI7: an approval is bound to its content by the full sha256 fingerprint; it expires; it is single
use; at most 5 are open across all kinds, of which at most 1 normal and 1 URGENT safe-box release;
a forged, replayed or content-swapped approval is refused, and so is a fingerprint mismatch.
"""

import json
import random
from dataclasses import FrozenInstanceError, replace
from hashlib import sha256
from types import MappingProxyType

import pytest

from trader_safebox.approve.fingerprints import (
    APPROVAL_TABLE_FIELDS,
    APPROVAL_TTL_MS,
    CONTENT_DOMAIN,
    MAX_OPEN,
    ActDecision,
    ApprovalAct,
    ApprovalItem,
    ApprovalKind,
    ApprovalOutcome,
    ApprovalRefusal,
    ApprovalRefusedError,
    ApprovalState,
    canonical_content,
    content_sha256,
    decide,
    display_fingerprint,
    expire_items,
    open_item,
)

# Independent literals, not the candidate's constants.
DAY_MS = 86_400_000
NOW = 1_760_000_000_000
RELEASE = ApprovalKind.SAFEBOX_RELEASE
CHARTER = ApprovalKind.CHARTER_RULE
CONTENT: dict[str, object] = {
    "bundle_sha256": "cd" * 32,
    "sv": 8,
    "parent_sv": 7,
    "files": ["src/trader_safebox/guard/gr1.py", "src/trader_safebox/mail/sanitize.py"],
    "lines_changed": {"guard": 12, "mail": 3},
    "origin": "BOT",
    "allow_list_diff": None,
    "new_wheels": [],
    "urgent_evidence": False,
}
SWAPPED: dict[str, object] = {**CONTENT, "bundle_sha256": "ce" * 32}


def nested(depth: int) -> object:
    value: object = "deep"
    for _ in range(depth):
        value = [value]
    return value


def ident(number: int) -> str:
    return f"{number:032x}"


def opened(
    number: int = 1,
    *,
    kind: ApprovalKind = RELEASE,
    urgent: bool = False,
    content: dict[str, object] | None = None,
    items: tuple[ApprovalItem, ...] = (),
    now: int = NOW,
) -> ApprovalItem:
    return open_item(
        items,
        frozenset(),
        approval_id=ident(number),
        kind=kind,
        urgent=urgent,
        content=CONTENT if content is None else content,
        now_utc_ms=now,
    )


def act(
    item: ApprovalItem,
    *,
    decision: ActDecision = ActDecision.APPROVE,
    presented: str | None = None,
    approval_id: str | None = None,
    kind: ApprovalKind | None = None,
) -> ApprovalAct:
    return ApprovalAct(
        approval_id=item.approval_id if approval_id is None else approval_id,
        kind=item.kind if kind is None else kind,
        decision=decision,
        presented_sha256=item.content_sha256 if presented is None else presented,
    )


def refusal(call: object) -> ApprovalRefusal:
    assert callable(call)
    with pytest.raises(ApprovalRefusedError) as info:
        call()
    return info.value.reason


# --- the fingerprint ----------------------------------------------------------------------------


def test_the_canonical_bytes_golden() -> None:
    data = canonical_content(RELEASE, {"b": 1, "a": "ب", "c": [True, None]})
    assert CONTENT_DOMAIN == b"trader-safebox/approval-content/v1\n"
    assert data == (
        b"trader-safebox/approval-content/v1\nSAFEBOX_RELEASE\n"
        b'{"a":"\\u0628","b":1,"c":[true,null]}'
    )
    assert content_sha256(RELEASE, {"b": 1, "a": "ب", "c": [True, None]}) == (
        sha256(data).hexdigest()
    )


def test_the_fingerprint_ignores_key_order_and_tuple_versus_list() -> None:
    reordered = json.loads(json.dumps(CONTENT, sort_keys=True))
    reordered = dict(reversed(list(reordered.items())))
    assert content_sha256(RELEASE, reordered) == content_sha256(RELEASE, CONTENT)
    assert content_sha256(RELEASE, {"x": (1, 2)}) == content_sha256(RELEASE, {"x": [1, 2]})


def test_the_kind_is_part_of_the_fingerprint() -> None:
    assert content_sha256(RELEASE, CONTENT) != content_sha256(CHARTER, CONTENT)


def test_every_one_value_change_changes_the_fingerprint() -> None:
    generator = random.Random(20261023)  # noqa: S311 - a fixed seed for reproducible cases
    base = content_sha256(RELEASE, CONTENT)
    seen = {base}
    for _ in range(300):
        changed = dict(CONTENT)
        key = generator.choice(sorted(CONTENT))
        changed[key] = generator.choice(["x", 0, 1, True, False, None, [], {}, "cd" * 31])
        if changed[key] == CONTENT[key] and type(changed[key]) is type(CONTENT[key]):
            continue
        digest = content_sha256(RELEASE, changed)
        assert digest != base
        seen.add(digest)
    assert len(seen) > 10
    assert content_sha256(RELEASE, {"flag": True}) != content_sha256(RELEASE, {"flag": 1})


@pytest.mark.parametrize(
    "content",
    [
        {"x": 1.5},
        {"x": float("nan")},
        {"x": {1, 2}},
        {"x": b"bytes"},
        {1: "key"},
        {"x": "\ud800"},
        {"x": 2**64},
        {"x": -(2**63) - 1},
        {"x": MappingProxyType({"y": 1})},
        {"x": nested(17)},
        {"x": "a" * 262_144},
    ],
)
def test_content_that_is_not_canonical_is_refused(content: object) -> None:
    assert refusal(lambda: content_sha256(RELEASE, content)) is ApprovalRefusal.BAD_INPUT  # type: ignore[arg-type]


def test_nesting_up_to_the_depth_limit_is_canonical() -> None:
    assert len(content_sha256(RELEASE, {"x": nested(15)})) == 64


def test_the_root_must_be_a_dict_and_the_kind_a_kind() -> None:
    assert refusal(lambda: content_sha256(RELEASE, MappingProxyType(CONTENT))) is (  # type: ignore[arg-type]
        ApprovalRefusal.BAD_INPUT
    )
    assert refusal(lambda: content_sha256("SAFEBOX_RELEASE", CONTENT)) is (  # type: ignore[arg-type]
        ApprovalRefusal.BAD_INPUT
    )


def test_the_display_fingerprint_is_the_first_8_hex() -> None:
    digest = content_sha256(RELEASE, CONTENT)
    assert display_fingerprint(digest) == digest[:8]
    for bad in ["", digest[:63], digest.upper(), digest + "0", 5]:
        assert refusal(lambda bad=bad: display_fingerprint(bad)) is ApprovalRefusal.BAD_INPUT


def test_the_approval_fields_that_identify_an_item_are_listed() -> None:
    assert {"approval_id", "content_sha256", "presented_sha256"} <= APPROVAL_TABLE_FIELDS


# --- opening items ------------------------------------------------------------------------------


def test_an_opened_item_is_bound_to_its_content_and_expires_in_30_days() -> None:
    item = opened()
    assert item == ApprovalItem(
        approval_id=ident(1),
        kind=RELEASE,
        urgent=False,
        content_sha256=content_sha256(RELEASE, CONTENT),
        opened_utc_ms=NOW,
        expires_utc_ms=NOW + 30 * DAY_MS,
        state=ApprovalState.OPEN,
    )
    assert APPROVAL_TTL_MS == 30 * DAY_MS
    with pytest.raises(FrozenInstanceError):
        item.state = ApprovalState.APPROVED  # type: ignore[misc]


def test_at_most_five_items_are_open_across_all_kinds() -> None:
    assert MAX_OPEN == 5
    items: tuple[ApprovalItem, ...] = ()
    kinds = [RELEASE, CHARTER, CHARTER, ApprovalKind.LAPTOP_BUNDLE, CHARTER]
    for number, kind in enumerate(kinds, start=1):
        items += (opened(number, kind=kind, items=items),)
    assert refusal(lambda: opened(9, kind=CHARTER, items=items)) is ApprovalRefusal.CAP_TOTAL
    decided = (replace(items[1], state=ApprovalState.REJECTED), *items[2:], items[0])
    assert opened(9, kind=CHARTER, items=decided).state is ApprovalState.OPEN


@pytest.mark.parametrize(("delta", "frees"), [(-1, False), (0, True), (1, True)])
def test_an_expired_item_no_longer_counts(delta: int, frees: bool) -> None:
    items = tuple(opened(n, kind=CHARTER, items=()) for n in range(1, 6))
    now = NOW + 30 * DAY_MS + delta
    if frees:
        assert opened(9, kind=CHARTER, items=items, now=now).opened_utc_ms == now
    else:
        assert (
            refusal(lambda: opened(9, kind=CHARTER, items=items, now=now))
            is ApprovalRefusal.CAP_TOTAL
        )


def test_one_normal_and_one_urgent_release_at_most() -> None:
    normal = opened(1)
    urgent = opened(2, urgent=True, items=(normal,))
    both = (normal, urgent)
    assert refusal(lambda: opened(3, items=both)) is ApprovalRefusal.CAP_RELEASE_NORMAL
    assert refusal(lambda: opened(3, urgent=True, items=both)) is (
        ApprovalRefusal.CAP_RELEASE_URGENT
    )
    assert opened(3, kind=CHARTER, items=both).kind is CHARTER
    approved = (replace(normal, state=ApprovalState.APPROVED), urgent)
    assert opened(3, items=approved).urgent is False


def test_only_a_release_may_be_urgent() -> None:
    for kind in (CHARTER, ApprovalKind.LAPTOP_BUNDLE):
        assert refusal(lambda kind=kind: opened(1, kind=kind, urgent=True)) is (
            ApprovalRefusal.URGENT_NOT_ALLOWED
        )


def test_an_id_is_never_reused() -> None:
    first = opened(1)
    assert refusal(lambda: opened(1, kind=CHARTER, items=(first,))) is (
        ApprovalRefusal.DUPLICATE_ID
    )

    def consumed_again() -> object:
        return open_item(
            (),
            frozenset({ident(1)}),
            approval_id=ident(1),
            kind=CHARTER,
            urgent=False,
            content=CONTENT,
            now_utc_ms=NOW,
        )

    assert refusal(consumed_again) is ApprovalRefusal.DUPLICATE_ID


@pytest.mark.parametrize(
    "change",
    [
        {"approval_id": "XYZ"},
        {"approval_id": "AB" * 16},
        {"approval_id": 1},
        {"kind": "SAFEBOX_RELEASE"},
        {"urgent": 1},
        {"now_utc_ms": -1},
        {"now_utc_ms": True},
        {"now_utc_ms": 2**64},
        {"now_utc_ms": 2**64 - 1},
        {"items": [None]},
        {"items": (None,)},
        {"consumed": {ident(2)}},
        {"consumed": frozenset({"x"})},
        {"content": {"x": 1.5}},
    ],
)
def test_malformed_open_input_is_refused(change: dict[str, object]) -> None:
    arguments: dict[str, object] = {
        "items": (),
        "consumed": frozenset(),
        "approval_id": ident(1),
        "kind": RELEASE,
        "urgent": False,
        "content": CONTENT,
        "now_utc_ms": NOW,
    } | change

    def call() -> object:
        return open_item(**arguments)  # type: ignore[arg-type]

    assert refusal(call) is ApprovalRefusal.BAD_INPUT


def test_corrupt_stored_items_are_refused() -> None:
    item = opened(1)
    for bad in (
        (item, item),
        (replace(item, opened_utc_ms=NOW + 1),),
        (replace(item, expires_utc_ms=NOW - 1),),
        (replace(item, content_sha256="0" * 63),),
        (replace(item, kind=CHARTER, urgent=True),),
    ):
        assert refusal(lambda bad=bad: opened(2, kind=CHARTER, items=bad)) is (
            ApprovalRefusal.BAD_INPUT
        )


def test_expire_items_marks_only_open_items_whose_expiry_came() -> None:
    open_one = opened(1)
    charter = opened(2, kind=CHARTER, items=(open_one,), now=NOW + DAY_MS)
    approved = replace(opened(3, kind=CHARTER), state=ApprovalState.APPROVED)
    now = NOW + 30 * DAY_MS
    assert expire_items((open_one, charter, approved), now_utc_ms=now) == (
        replace(open_one, state=ApprovalState.EXPIRED),
        charter,
        approved,
    )
    assert refusal(lambda: expire_items((open_one,), now_utc_ms=-1)) is ApprovalRefusal.BAD_INPUT


# --- deciding -----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("decision", "state"),
    [(ActDecision.APPROVE, ApprovalState.APPROVED), (ActDecision.REJECT, ApprovalState.REJECTED)],
)
def test_his_act_on_an_open_item_is_accepted_once(
    decision: ActDecision, state: ApprovalState
) -> None:
    item = opened()
    outcome = decide(
        item, act(item, decision=decision), frozenset(), current_content=CONTENT, now_utc_ms=NOW + 1
    )
    assert outcome == ApprovalOutcome(
        item=replace(item, state=state), consumed=frozenset({item.approval_id})
    )


def test_a_forged_approval_is_refused() -> None:
    item = opened(1)
    other = opened(2, kind=CHARTER)

    def unknown() -> object:
        return decide(None, act(item), frozenset(), current_content=CONTENT, now_utc_ms=NOW)

    def wrong_item() -> object:
        return decide(other, act(item), frozenset(), current_content=CONTENT, now_utc_ms=NOW)

    assert (refusal(unknown), refusal(wrong_item)) == (
        ApprovalRefusal.FORGED,
        ApprovalRefusal.FORGED,
    )


def test_a_replayed_approval_is_refused() -> None:
    item = opened()
    first = decide(item, act(item), frozenset(), current_content=CONTENT, now_utc_ms=NOW)

    def replay_open_record() -> object:
        return decide(item, act(item), first.consumed, current_content=CONTENT, now_utc_ms=NOW)

    def replay_decided_record() -> object:
        return decide(first.item, act(item), frozenset(), current_content=CONTENT, now_utc_ms=NOW)

    assert refusal(replay_open_record) is ApprovalRefusal.REPLAYED
    assert refusal(replay_decided_record) is ApprovalRefusal.NOT_OPEN


def test_a_content_swapped_approval_is_refused() -> None:
    item = opened()

    def swapped() -> object:
        return decide(item, act(item), frozenset(), current_content=SWAPPED, now_utc_ms=NOW)

    assert refusal(swapped) is ApprovalRefusal.CONTENT_SWAPPED


def test_a_reject_is_never_blocked_by_a_swap() -> None:
    item = opened()
    outcome = decide(
        item,
        act(item, decision=ActDecision.REJECT),
        frozenset(),
        current_content=SWAPPED,
        now_utc_ms=NOW,
    )
    assert outcome.item.state is ApprovalState.REJECTED


@pytest.mark.parametrize("decision", list(ActDecision))
def test_a_fingerprint_mismatch_is_refused(decision: ActDecision) -> None:
    item = opened()
    shown_other = content_sha256(RELEASE, SWAPPED)

    def call() -> object:
        return decide(
            item,
            act(item, decision=decision, presented=shown_other),
            frozenset(),
            current_content=CONTENT,
            now_utc_ms=NOW,
        )

    assert refusal(call) is ApprovalRefusal.FINGERPRINT_MISMATCH


def test_a_presented_display_prefix_is_not_enough() -> None:
    item = opened()
    prefix_only = item.content_sha256[:8] + "0" * 56

    def call() -> object:
        return decide(
            item,
            act(item, presented=prefix_only),
            frozenset(),
            current_content=CONTENT,
            now_utc_ms=NOW,
        )

    assert refusal(call) is ApprovalRefusal.FINGERPRINT_MISMATCH


def test_a_kind_mismatch_is_refused() -> None:
    item = opened()

    def call() -> object:
        return decide(
            item, act(item, kind=CHARTER), frozenset(), current_content=CONTENT, now_utc_ms=NOW
        )

    assert refusal(call) is ApprovalRefusal.KIND_MISMATCH


@pytest.mark.parametrize(("delta", "accepted"), [(-1, True), (0, False), (1, False)])
def test_an_item_is_approvable_until_its_expiry(delta: int, accepted: bool) -> None:
    item = opened()
    now = item.expires_utc_ms + delta

    def call() -> ApprovalOutcome:
        return decide(item, act(item), frozenset(), current_content=CONTENT, now_utc_ms=now)

    if accepted:
        assert call().item.state is ApprovalState.APPROVED
    else:
        assert refusal(call) is ApprovalRefusal.EXPIRED


@pytest.mark.parametrize(
    "case",
    ["act-type", "act-id", "act-sha", "consumed", "now", "future-item", "content", "item-type"],
)
def test_malformed_decide_input_is_refused(case: str) -> None:
    item = opened()
    good = act(item)
    arguments: dict[str, object] = {
        "item": item,
        "act": good,
        "consumed": frozenset(),
        "current_content": CONTENT,
        "now_utc_ms": NOW,
    }
    changes: dict[str, dict[str, object]] = {
        "act-type": {"act": "APPROVE"},
        "act-id": {"act": replace(good, approval_id="x")},
        "act-sha": {"act": replace(good, presented_sha256=good.presented_sha256.upper())},
        "consumed": {"consumed": [ident(1)]},
        "now": {"now_utc_ms": -1},
        "future-item": {"now_utc_ms": NOW - 1},
        "content": {"current_content": {"x": 1.5}},
        "item-type": {"item": "item"},
    }
    arguments |= changes[case]

    def call() -> object:
        return decide(
            arguments["item"],  # type: ignore[arg-type]
            arguments["act"],  # type: ignore[arg-type]
            arguments["consumed"],  # type: ignore[arg-type]
            current_content=arguments["current_content"],  # type: ignore[arg-type]
            now_utc_ms=arguments["now_utc_ms"],  # type: ignore[arg-type]
        )

    assert refusal(call) is ApprovalRefusal.BAD_INPUT


def test_the_refusal_names_no_offered_value() -> None:
    item = opened()
    with pytest.raises(ApprovalRefusedError) as info:
        decide(None, act(item), frozenset(), current_content=CONTENT, now_utc_ms=NOW)
    assert str(info.value) == "approval refused: FORGED"
    assert item.approval_id not in str(info.value)
