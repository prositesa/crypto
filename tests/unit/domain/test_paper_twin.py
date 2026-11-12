"""BT21d: the PAPER twin of a LIVE intent (HO13-05) and the twin collision counter.

The twin id is pinned by an independent ``canonical_json.content_id`` computation over the GLOSSARY
2.13 field object (``v`` 2, ``book`` PAPER), not by calling ``trade_intent_id`` on the twin, so a
twin that kept the LIVE book (or a changed id formula) is caught.
"""

from typing import Any, Final

import pytest
from pydantic import ValidationError

from trader_domain.canonical_json import content_id
from trader_domain.contract_family import ContractVenue
from trader_domain.paper_twin import (
    TwinPair,
    count_twin_collisions,
    paper_twin_key,
    twin_pair,
)
from trader_domain.risk_intent import IntentAction, IntentKey, RiskBook, trade_intent_id

_FIELDS: Final = {
    "strategy_version_id": "brk_vol@v1.2#9f3a1c22",
    "venue": ContractVenue.USD_M,
    "symbol": "BTCUSDT",
    "action": IntentAction.ENTER_LONG,
    "trade_ref": "NEW",
    "target_ref": "NONE",
    "trigger_ref": "opp_01JC0000000000000000000000",
    "leg": 0,
}


def _key(book: RiskBook = RiskBook.LIVE, **changes: object) -> IntentKey:
    fields: dict[str, Any] = {**_FIELDS, "book": book, **changes}
    return IntentKey(**fields)


def _independent_id(book: str) -> str:
    return content_id(
        "ti_",
        {
            "v": 2,
            "strategy_version_id": "brk_vol@v1.2#9f3a1c22",
            "book": book,
            "venue": "USD_M",
            "symbol": "BTCUSDT",
            "action": "ENTER_LONG",
            "trade_ref": "NEW",
            "target_ref": "NONE",
            "trigger_ref": "opp_01JC0000000000000000000000",
            "leg": 0,
        },
    )


def _id(n: int) -> str:
    return "ti_" + format(n, "026d")


def test_twin_changes_only_the_book() -> None:
    live = _key()
    twin = paper_twin_key(live)
    assert type(twin) is IntentKey
    assert twin.book is RiskBook.PAPER
    assert live.book is RiskBook.LIVE  # the input is untouched
    for name in IntentKey.model_fields:
        if name != "book":
            assert getattr(twin, name) == getattr(live, name), name
    assert twin == _key(RiskBook.PAPER)


def test_twin_id_is_pinned_by_an_independent_content_id() -> None:
    pair = twin_pair(_key())
    assert pair.live_intent_id == _independent_id("LIVE")
    assert pair.paper_intent_id == _independent_id("PAPER")
    assert pair.paper_intent_id != pair.live_intent_id
    assert pair.live_intent_id == trade_intent_id(_key())


@pytest.mark.parametrize("book", [RiskBook.PAPER, RiskBook.BACKTEST, RiskBook.SIMULATION])
def test_non_live_key_is_refused(book: RiskBook) -> None:
    with pytest.raises(ValueError, match="only a LIVE intent key"):
        paper_twin_key(_key(book))
    with pytest.raises(ValueError, match="only a LIVE intent key"):
        twin_pair(_key(book))


def test_non_key_is_refused() -> None:
    with pytest.raises(TypeError, match="must be an IntentKey"):
        paper_twin_key(dict(_FIELDS, book=RiskBook.LIVE))  # type: ignore[arg-type]


def test_twin_revalidates_through_the_constructor() -> None:
    fields: dict[str, Any] = {**_FIELDS, "book": RiskBook.LIVE, "leg": -1}
    forged = IntentKey.model_construct(**fields)
    with pytest.raises(ValidationError):
        paper_twin_key(forged)


def test_pair_refuses_equal_and_malformed_ids() -> None:
    with pytest.raises(ValueError, match="must not share"):
        TwinPair(live_intent_id=_id(1), paper_intent_id=_id(1))
    with pytest.raises(ValueError, match="paper_intent_id"):
        TwinPair(live_intent_id=_id(1), paper_intent_id="ti_short")
    with pytest.raises(ValueError, match="live_intent_id"):
        TwinPair(live_intent_id="dec_" + "0" * 26, paper_intent_id=_id(1))


def test_distinct_live_keys_never_collide() -> None:
    keys = [
        _key(**changes)
        for changes in (
            {},
            {"leg": 1},
            {"venue": ContractVenue.COIN_M},
            {"symbol": "ETHUSDT"},
            {"action": IntentAction.ENTER_SHORT},
        )
    ]
    pairs = [twin_pair(key) for key in keys]
    assert count_twin_collisions(pairs) == 0
    every_id = {pair.live_intent_id for pair in pairs} | {pair.paper_intent_id for pair in pairs}
    assert len(every_id) == 2 * len(pairs)


def test_collision_counter_on_crafted_inputs() -> None:
    assert count_twin_collisions([]) == 0
    clean = [TwinPair(_id(1), _id(2)), TwinPair(_id(3), _id(4))]
    assert count_twin_collisions(clean) == 0
    # The same pair repeated is the same twin, not a collision.
    assert count_twin_collisions([*clean, TwinPair(_id(1), _id(2))]) == 0
    # A paper id equal to ANOTHER pair's live id (cross-set).
    assert count_twin_collisions([TwinPair(_id(1), _id(2)), TwinPair(_id(2), _id(3))]) == 1
    # One paper id shared by two live ids.
    assert count_twin_collisions([TwinPair(_id(1), _id(9)), TwinPair(_id(2), _id(9))]) == 1
    assert (
        count_twin_collisions(
            [TwinPair(_id(1), _id(9)), TwinPair(_id(2), _id(9)), TwinPair(_id(3), _id(9))]
        )
        == 2
    )
    # Both at once: 2 shares id 9 with 1, and 9 is also a live id.
    both = [TwinPair(_id(1), _id(9)), TwinPair(_id(2), _id(9)), TwinPair(_id(9), _id(5))]
    assert count_twin_collisions(both) == 3


def test_collision_counter_refuses_foreign_elements() -> None:
    with pytest.raises(TypeError, match="TwinPair"):
        count_twin_collisions([(_id(1), _id(2))])  # type: ignore[list-item]
