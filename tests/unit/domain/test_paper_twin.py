"""BT21d: the PAPER twin of a LIVE intent (HO13-05) and the twin collision counter.

The twin id is pinned by an independent ``canonical_json.content_id`` computation over the GLOSSARY
2.13 field object (``v`` 2, ``book`` PAPER), not by calling ``trade_intent_id`` on the twin, so a
twin that kept the LIVE book (or a changed id formula) is caught.

The mutation tests at the end recompile ``count_twin_collisions`` from its source text with one
textual change (tests/hardening/h2/mutants.py: a missing or ambiguous anchor is
``MutantNotAppliedError``, never a pass) and install it for that test only. The checks call it
through the module, so the installed mutant is the one they run; each first passes on the real
product, then must fail with an AssertionError on the mutant.
"""

from collections.abc import Callable
from functools import partial
from typing import Any, Final

import pytest
from pydantic import ValidationError

import trader_domain.paper_twin as twin_module
from tests.hardening.h2.mutants import assert_bites, install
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


def _refused(call: Callable[[], object], text: str) -> bool:
    try:
        call()
    except ValueError as caught:
        return text in str(caught)
    return False


# --- checks (each runs the product on a concrete input; reused by the mutation tests) -----------


def check_collision_counter_on_crafted_inputs() -> None:
    count = twin_module.count_twin_collisions
    assert count([]) == 0
    clean = [TwinPair(_id(1), _id(2)), TwinPair(_id(3), _id(4))]
    assert count(clean) == 0
    # The same pair repeated is the same twin, not a collision.
    assert count([*clean, TwinPair(_id(1), _id(2))]) == 0


def check_a_paper_id_equal_to_a_live_id_collides() -> None:
    count = twin_module.count_twin_collisions
    # A paper id equal to ANOTHER pair's live id (cross-set).
    assert count([TwinPair(_id(1), _id(2)), TwinPair(_id(2), _id(3))]) == 1


def check_one_paper_id_with_two_live_ids_collides() -> None:
    count = twin_module.count_twin_collisions
    assert count([TwinPair(_id(1), _id(9)), TwinPair(_id(2), _id(9))]) == 1
    assert (
        count([TwinPair(_id(1), _id(9)), TwinPair(_id(2), _id(9)), TwinPair(_id(3), _id(9))]) == 2
    )
    # Both at once: 2 shares id 9 with 1, and 9 is also a live id.
    both = [TwinPair(_id(1), _id(9)), TwinPair(_id(2), _id(9)), TwinPair(_id(9), _id(5))]
    assert count(both) == 3


def check_one_live_id_with_two_paper_ids_collides() -> None:
    """A LIVE intent has exactly one twin: every extra distinct PAPER id of one LIVE id is a
    collision, symmetric with the shared PAPER id rule (corrupted or forged pairs)."""
    count = twin_module.count_twin_collisions
    one_live = [TwinPair(_id(1), _id(2)), TwinPair(_id(1), _id(3))]
    assert count(one_live) == 1
    assert count([*one_live, TwinPair(_id(1), _id(4))]) == 2
    # The same pair repeated is still the same twin.
    assert count([*one_live, TwinPair(_id(1), _id(2))]) == 1
    # Combined with a cross-set collision: 3 is a paper id of 1 and the live id of another pair.
    assert count([*one_live, TwinPair(_id(3), _id(4))]) == 2


def check_forged_pairs_are_refused() -> None:
    """A pair forged outside its constructor is refused, never counted as a clean twin."""
    count = twin_module.count_twin_collisions
    for field, value, text in (
        ("paper_intent_id", "ti_short", "paper_intent_id"),
        ("live_intent_id", _id(2), "must not share"),
    ):
        forged = TwinPair(_id(1), _id(2))
        object.__setattr__(forged, field, value)
        assert _refused(partial(count, [TwinPair(_id(5), _id(6)), forged]), text), field


_CHECKS: Final = (
    check_collision_counter_on_crafted_inputs,
    check_a_paper_id_equal_to_a_live_id_collides,
    check_one_paper_id_with_two_live_ids_collides,
    check_one_live_id_with_two_paper_ids_collides,
    check_forged_pairs_are_refused,
)


@pytest.mark.parametrize("check", _CHECKS, ids=[check.__name__ for check in _CHECKS])
def test_check_holds_on_the_product(check: Callable[[], None]) -> None:
    check()


def test_collision_counter_refuses_foreign_elements() -> None:
    with pytest.raises(TypeError, match="TwinPair"):
        count_twin_collisions([(_id(1), _id(2))])  # type: ignore[list-item]


# --- mutations ---------------------------------------------------------------------------------

_MUTANTS: Final = [
    pytest.param(
        "return cross + ",
        "return 0 + ",
        check_a_paper_id_equal_to_a_live_id_collides,
        id="cross-set-not-counted",
    ),
    pytest.param(
        " + shared_paper",
        "",
        check_one_paper_id_with_two_live_ids_collides,
        id="shared-paper-id-not-counted",
    ),
    pytest.param(
        " + shared_live",
        "",
        check_one_live_id_with_two_paper_ids_collides,
        id="extra-paper-id-per-live-not-counted",
    ),
    pytest.param(
        "papers_by_live.setdefault(live, set()).add(paper)",
        "papers_by_live.setdefault(live, set()).add(live)",
        check_one_live_id_with_two_paper_ids_collides,
        id="papers-per-live-keyed-wrong",
    ),
    pytest.param(
        "TwinPair.__post_init__(pair)",
        "pass",
        check_forged_pairs_are_refused,
        id="forged-pair-trusted",
    ),
]


@pytest.mark.parametrize(("old", "new", "check"), _MUTANTS)
def test_mutant_is_caught(
    monkeypatch: pytest.MonkeyPatch, old: str, new: str, check: Callable[[], None]
) -> None:
    check()
    install(monkeypatch, twin_module, "count_twin_collisions", old, new)
    assert_bites(check)
