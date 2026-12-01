"""OP17: the MANAGE pack content (``trader_domain.manage_pack``): its golden bytes and hashes, the
agreement of its ``ReviewPackIndex`` with the packed rows, canonical reorder invariance, its
refusals, and one mutant per control that turns the control RED (lesson 81).

Every control is a plain function that runs the real builder on a concrete input and compares
the actual output; ``MUTANTS`` maps each control to an in-test mutant of the subject under which
the SAME control body must fail. All values are SYNTHETIC; nothing here is a real pack, a brain
call, a native run or phase acceptance.
"""

import hashlib
import itertools
from collections.abc import Callable
from dataclasses import replace
from decimal import Decimal
from typing import Any, cast

import pytest

from tests.unit.position.support import FILL_NS, HOUR_NS, make_profile, make_short, make_state
from trader_domain import manage_pack as mp
from trader_domain.canonical_json import canonical_bytes, content_id, loads_strict
from trader_domain.contract_family import ContractVenue
from trader_domain.exchange_models import PositionDirection
from trader_domain.manage_pack import (
    ContextFact,
    ManagePackError,
    PackPosition,
    PackRefusalCode,
    PositionContext,
    Unknown,
    index_of_document,
    manage_pack_of,
    unknown_context,
)
from trader_domain.manage_review import (
    MAX_REVIEW_POSITIONS,
    PackedPosition,
    ValidatedReview,
    review_answers_of,
)
from trader_domain.manage_vocab import ExitCategory, ManageAction, TpKind, TpTarget
from trader_domain.risk_intent import RiskBook
from trader_domain.venues import InstrumentKey

D = Decimal
BOOK = RiskBook.PAPER
AS_OF = FILL_NS + 2 * HOUR_NS
LONG_TRADE = "trd_01JA0000000000000000000001"
SHORT_TRADE = "trd_01JA0000000000000000000002"
THIRD_TRADE = "trd_01JA0000000000000000000003"

LONG_PROFILE = make_profile(
    take_profits=(
        TpTarget(kind=TpKind.R_MULTIPLE, value=D("1.5"), fraction=D("0.5")),
        TpTarget(kind=TpKind.LEVEL, value=D("106.00"), fraction=D("0.25")),
    )
)
LONG_STATE = make_state(
    LONG_PROFILE,
    quantity=D("5.000"),
    stop=D("100.00"),
    best_mark=D("103.00"),
    best_at_ns=FILL_NS + HOUR_NS,
    worst_mark=D("99.00"),
    worst_at_ns=FILL_NS + HOUR_NS // 2,
    tp_filled=1,
    state_ver=4,
)
SHORT_PROFILE = make_short()
SHORT_STATE = make_state(
    SHORT_PROFILE,
    best_mark=D("97.00"),
    best_at_ns=FILL_NS + HOUR_NS,
    worst_mark=D("100.70"),
    worst_at_ns=FILL_NS + 600_000_000_000,
    exchange_trail_placed=False,
    state_ver=2,
)
LONG_CONTEXT = replace(
    unknown_context(),
    structure=ContextFact(reading="HIGHER_LOWS", data_ref="mkt_h1_0001"),
    funding=ContextFact(reading="0.0001", data_ref="fund_0001"),
    regime_at_entry=ContextFact(reading="TREND_UP", data_ref="reg_0001"),
    regime_now=ContextFact(reading="RANGE", data_ref="reg_0002"),
)


def _position(**changes: Any) -> PackPosition:
    base = PackPosition(
        book=BOOK,
        trade_ref=LONG_TRADE,
        instrument=InstrumentKey(ContractVenue.USD_M, "BTCUSDT"),
        thesis_ref="pln_thesis_0001",
        profile=LONG_PROFILE,
        state=LONG_STATE,
        closed=False,
        context=LONG_CONTEXT,
    )
    return replace(base, **changes)


LONG = _position()
SHORT = _position(
    trade_ref=SHORT_TRADE,
    instrument=InstrumentKey(ContractVenue.BYBIT_LINEAR, "ETHUSDT"),
    thesis_ref="pln_thesis_0002",
    profile=SHORT_PROFILE,
    state=SHORT_STATE,
    context=unknown_context(),
)
POSITIONS = (SHORT, LONG)
"""Given out of ``trade_ref`` order on purpose: the pack sorts them."""

GOLDEN_BYTES = (
    b'{"as_of_ns":1760007200000000000,"book":"PAPER","exit_reasons":["THESIS_INVALIDATED","R'
    b'EGIME_CHANGE","TARGET_REACHED","MOMENTUM_EXHAUSTION","REVERSAL","RISK_INCREASE","LIQUI'
    b'DITY_CHANGE","BETTER_OPPORTUNITY","PORTFOLIO_RISK","EMERGENCY"],"positions":[{"context'
    b'":{"btc_state":"UNKNOWN","funding":{"data_ref":"fund_0001","reading":"0.0001"},"liquid'
    b'ity":"UNKNOWN","momentum":"UNKNOWN","oi":"UNKNOWN","opposing_signals":"UNKNOWN","regim'
    b'e_at_entry":{"data_ref":"reg_0001","reading":"TREND_UP"},"regime_now":{"data_ref":"reg'
    b'_0002","reading":"RANGE"},"structure":{"data_ref":"mkt_h1_0001","reading":"HIGHER_LOWS'
    b'"},"volatility":"UNKNOWN"},"entry":"100","exit_profile":{"break_even_r":"1","entry_sto'
    b'p":"98","stop_in_force":"100","take_profits":[{"fraction":"0.5","kind":"R_MULTIPLE","u'
    b'sed":true,"value":"1.5"},{"fraction":"0.25","kind":"LEVEL","used":false,"value":"106"}'
    b'],"time_stop":{"fill_ns":1760000000000000000,"hard_at_ns":1760014400000000000,"soft_at'
    b'_ns":1760007200000000000,"soft_fraction":"0.5","soft_mfe_r":"0.5"},"trail":{"atr_multi'
    b'ple":"3","exchange_trail":true,"placed":true,"start_r":"1.5"}},"instrument":"USD_M:BTC'
    b'USDT","mae":{"at_ns":1760001800000000000,"mark":"99","r":"-0.5"},"mfe":{"at_ns":176000'
    b'3600000000000,"mark":"103","r":"1.5"},"r":{"distance":"2","quantity_entry":"10","quant'
    b'ity_open":"5"},"side":"LONG","state_ver":4,"thesis_ref":"pln_thesis_0001","trade_ref":'
    b'"trd_01JA0000000000000000000001"},{"context":{"btc_state":"UNKNOWN","funding":"UNKNOWN'
    b'","liquidity":"UNKNOWN","momentum":"UNKNOWN","oi":"UNKNOWN","opposing_signals":"UNKNOW'
    b'N","regime_at_entry":"UNKNOWN","regime_now":"UNKNOWN","structure":"UNKNOWN","volatilit'
    b'y":"UNKNOWN"},"entry":"100","exit_profile":{"break_even_r":"1","entry_stop":"102","sto'
    b'p_in_force":"102","take_profits":[],"time_stop":{"fill_ns":1760000000000000000,"hard_a'
    b't_ns":1760014400000000000,"soft_at_ns":1760007200000000000,"soft_fraction":"0.5","soft'
    b'_mfe_r":"0.5"},"trail":{"atr_multiple":"3","exchange_trail":true,"placed":false,"start'
    b'_r":"1.5"}},"instrument":"BYBIT_LINEAR:ETHUSDT","mae":{"at_ns":1760000600000000000,"ma'
    b'rk":"100.7","r":"-0.35"},"mfe":{"at_ns":1760003600000000000,"mark":"97","r":"1.5"},"r"'
    b':{"distance":"2","quantity_entry":"10","quantity_open":"10"},"side":"SHORT","state_ver'
    b'":2,"thesis_ref":"pln_thesis_0002","trade_ref":"trd_01JA0000000000000000000002"}],"sch'
    b'ema":"manage.pack.v1"}'
)
GOLDEN_SHA256 = "c968adf5bb3d5baa9ed24a59fe5f33640d1ccd1c4bce70f378e96e2a502e8b85"
GOLDEN_REF = "mpk_S5MAVXDV7NDTN7PJ99CZWQSKCG"

Mutant = Callable[[pytest.MonkeyPatch], None]


def _built(positions: tuple[PackPosition, ...] = POSITIONS) -> mp.ManagePack:
    return manage_pack_of(BOOK, positions, as_of_ns=AS_OF)


def _refusal(positions: tuple[PackPosition, ...], book: RiskBook = BOOK) -> PackRefusalCode | None:
    try:
        manage_pack_of(book, positions, as_of_ns=AS_OF)
    except ManagePackError as error:
        return error.code
    return None


# ---------------------------------------------------------------------------------------------
# Controls
# ---------------------------------------------------------------------------------------------


def check_golden() -> None:
    pack = _built()
    assert pack.document == GOLDEN_BYTES
    assert pack.pack_sha256 == GOLDEN_SHA256
    assert hashlib.sha256(GOLDEN_BYTES).hexdigest() == GOLDEN_SHA256
    assert pack.pack_ref == GOLDEN_REF
    assert content_id("mpk_", loads_strict(GOLDEN_BYTES)) == GOLDEN_REF


def check_index_agrees() -> None:
    """The index equals the inputs' captured state, AND what the bytes say, row for row."""
    pack = _built()
    expected = {
        p.trade_ref: PackedPosition(p.state.state_ver, p.profile.side, p.state.stop)
        for p in POSITIONS
    }
    assert pack.index.pack_ref == pack.pack_ref
    assert dict(pack.index.positions) == expected
    record: Any = loads_strict(pack.document)
    rows = record["positions"]
    from_bytes = {
        row["trade_ref"]: PackedPosition(
            row["state_ver"],
            PositionDirection(row["side"]),
            D(row["exit_profile"]["stop_in_force"]),
        )
        for row in rows
    }
    assert dict(pack.index.positions) == from_bytes


def check_fields_complete() -> None:
    """Every M§22 field is in each row; every context record is the caller's or UNKNOWN."""
    record: Any = loads_strict(_built().document)
    assert sorted(record) == ["as_of_ns", "book", "exit_reasons", "positions", "schema"]
    row_keys = sorted(
        [
            "trade_ref",
            "instrument",
            "side",
            "thesis_ref",
            "state_ver",
            "entry",
            "r",
            "mfe",
            "mae",
            "exit_profile",
            "context",
        ]
    )
    context_keys = sorted(
        [
            "structure",
            "momentum",
            "liquidity",
            "volatility",
            "funding",
            "oi",
            "opposing_signals",
            "regime_at_entry",
            "regime_now",
            "btc_state",
        ]
    )
    by_trade = {p.trade_ref: p for p in POSITIONS}
    for row in record["positions"]:
        assert sorted(row) == row_keys
        assert sorted(row["context"]) == context_keys
        given = by_trade[row["trade_ref"]]
        assert row["thesis_ref"] == given.thesis_ref
        for key in context_keys:
            fact = getattr(given.context, key)
            if fact is Unknown.UNKNOWN:
                assert row["context"][key] == "UNKNOWN"
            else:
                assert row["context"][key] == {"reading": fact.reading, "data_ref": fact.data_ref}


def check_reorder_invariant() -> None:
    first = _built()
    for order in itertools.permutations(POSITIONS):
        again = _built(order)
        assert again.document == first.document
        assert again.pack_ref == first.pack_ref
    record: Any = loads_strict(first.document)
    trades = [row["trade_ref"] for row in record["positions"]]
    assert trades == sorted(trades)


def check_exit_reasons() -> None:
    record: Any = loads_strict(_built().document)
    literals = [
        "THESIS_INVALIDATED",
        "REGIME_CHANGE",
        "TARGET_REACHED",
        "MOMENTUM_EXHAUSTION",
        "REVERSAL",
        "RISK_INCREASE",
        "LIQUIDITY_CHANGE",
        "BETTER_OPPORTUNITY",
        "PORTFOLIO_RISK",
        "EMERGENCY",
    ]
    assert record["exit_reasons"] == literals
    assert [category.value for category in ExitCategory] == literals


def check_r_rounding() -> None:
    """R of 3.00 and a best mark 1.00 above the entry: 1/3 R, written 0.3333 (half-even)."""
    profile = make_profile(stop=D("97.00"))
    state = make_state(profile, best_mark=D("101.00"), worst_mark=D("98.00"))
    record: Any = loads_strict(
        _built((_position(trade_ref=THIRD_TRADE, profile=profile, state=state),)).document
    )
    row = record["positions"][0]
    assert row["r"]["distance"] == "3"
    assert row["mfe"]["r"] == "0.3333"
    assert row["mae"]["r"] == "-0.6667"


def check_refuses_empty() -> None:
    assert _refusal(()) is PackRefusalCode.EMPTY


def check_refuses_duplicate() -> None:
    assert _refusal((LONG, replace(LONG, thesis_ref="pln_other"))) is (
        PackRefusalCode.DUPLICATE_TRADE
    )


def check_refuses_closed() -> None:
    assert _refusal((SHORT, replace(LONG, closed=True))) is PackRefusalCode.CLOSED_POSITION


def check_refuses_book_mismatch() -> None:
    assert _refusal((SHORT, replace(LONG, book=RiskBook.LIVE))) is PackRefusalCode.BOOK_MISMATCH
    assert _refusal(POSITIONS, RiskBook.LIVE) is PackRefusalCode.BOOK_MISMATCH


def check_document_strict() -> None:
    """A document missing a row field does not read back into an index."""
    record: Any = loads_strict(_built().document)
    del record["positions"][0]["thesis_ref"]
    damaged = canonical_bytes(record)
    code: PackRefusalCode | None = None
    try:
        index_of_document(damaged, GOLDEN_REF)
    except ManagePackError as error:
        code = error.code
    assert code is PackRefusalCode.MALFORMED


def check_review_round_trip() -> None:
    """A ReviewV1 reply for this pack validates against its index with the packed state_ver."""
    pack = _built()
    reply = {
        "schema": "review.v1",
        "pack_ref": pack.pack_ref,
        "positions": [
            {
                "trade_ref": LONG_TRADE,
                "action": "TIGHTEN_STOP",
                "reduce_fraction": "0",
                "stop_price": "101.00",
                "trail_callback_pct": "NONE",
                "reason": "REGIME_CHANGE",
                "data_used": ["reg_0002"],
            },
            {
                "trade_ref": SHORT_TRADE,
                "action": "HOLD",
                "reduce_fraction": "0",
                "stop_price": "NONE",
                "trail_callback_pct": "NONE",
                "reason": "THESIS_INVALIDATED",
                "data_used": [],
            },
        ],
    }
    result = review_answers_of(reply, pack.index)
    assert isinstance(result, ValidatedReview)
    versions = {a.trade_ref: a.directive.state_ver for a in result.answers}
    assert versions == {LONG_TRADE: LONG_STATE.state_ver, SHORT_TRADE: SHORT_STATE.state_ver}
    assert result.answers[0].directive.action is ManageAction.TIGHTEN_STOP


CONTROLS: dict[str, Callable[[], None]] = {
    "golden": check_golden,
    "index_agrees": check_index_agrees,
    "fields_complete": check_fields_complete,
    "reorder_invariant": check_reorder_invariant,
    "exit_reasons": check_exit_reasons,
    "r_rounding": check_r_rounding,
    "refuses_empty": check_refuses_empty,
    "refuses_duplicate": check_refuses_duplicate,
    "refuses_closed": check_refuses_closed,
    "refuses_book_mismatch": check_refuses_book_mismatch,
    "document_strict": check_document_strict,
    "review_round_trip": check_review_round_trip,
}


@pytest.mark.parametrize("name", sorted(CONTROLS))
def test_control(name: str) -> None:
    CONTROLS[name]()


# ---------------------------------------------------------------------------------------------
# One mutant per control
# ---------------------------------------------------------------------------------------------


def _set(name: str, value: object) -> Mutant:
    def apply(monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(mp, name, value)

    return apply


def _stale_state_ver(monkeypatch: pytest.MonkeyPatch) -> None:
    original = mp._packed_of_row

    def stale(row: Any) -> PackedPosition:
        packed = original(row)
        return PackedPosition(max(packed.state_ver - 1, 0), packed.side, packed.stop)

    monkeypatch.setattr(mp, "_packed_of_row", stale)


def _dropped_field(name: str) -> Mutant:
    """The row loses ``name`` and the reader's key list loses it too (so the pack still builds)."""

    def apply(monkeypatch: pytest.MonkeyPatch) -> None:
        original = mp._row_of

        def dropped(position: PackPosition) -> dict[str, object]:
            row = original(position)
            del row[name]
            return row

        monkeypatch.setattr(mp, "_row_of", dropped)
        monkeypatch.setattr(mp, "POSITION_KEYS", tuple(k for k in mp.POSITION_KEYS if k != name))

    return apply


def _invented_context(monkeypatch: pytest.MonkeyPatch) -> None:
    original = mp._context_row

    def invented(context: PositionContext) -> dict[str, object]:
        return {k: ("NEUTRAL" if v == "UNKNOWN" else v) for k, v in original(context).items()}

    monkeypatch.setattr(mp, "_context_row", invented)


def _unsorted(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(mp, "sorted", lambda rows, **_ignored: list(rows), raising=False)


def _lax_checks(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(mp, "_checked", lambda _book, positions: list(positions))


def _lax_reader(monkeypatch: pytest.MonkeyPatch) -> None:
    def lax(value: object, _keys: object, _what: str) -> object:
        return value

    monkeypatch.setattr(mp, "_mapping", lax)


MUTANTS: dict[str, Mutant] = {
    "golden": _dropped_field("thesis_ref"),
    "index_agrees": _stale_state_ver,
    "fields_complete": _invented_context,
    "reorder_invariant": _unsorted,
    "exit_reasons": _set("M23_EXIT_REASONS", tuple(c.value for c in ExitCategory)[:-1]),
    "r_rounding": _set("R_PLACES", D("0.01")),
    "refuses_empty": _lax_checks,
    "refuses_duplicate": _lax_checks,
    "refuses_closed": _lax_checks,
    "refuses_book_mismatch": _lax_checks,
    "document_strict": _lax_reader,
    "review_round_trip": _stale_state_ver,
}


def test_every_control_has_its_mutant() -> None:
    assert set(MUTANTS) == set(CONTROLS)


@pytest.mark.parametrize("name", sorted(CONTROLS))
def test_each_mutant_turns_its_control_red(name: str, monkeypatch: pytest.MonkeyPatch) -> None:
    MUTANTS[name](monkeypatch)
    with pytest.raises(AssertionError):
        CONTROLS[name]()


def test_dropped_field_turns_the_completeness_control_red(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _dropped_field("context")(monkeypatch)
    with pytest.raises(AssertionError):
        check_fields_complete()


def test_a_row_missing_a_field_is_refused_when_the_reader_still_wants_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original = mp._row_of

    def dropped(position: PackPosition) -> dict[str, object]:
        row = original(position)
        del row["mfe"]
        return row

    monkeypatch.setattr(mp, "_row_of", dropped)
    assert _refusal(POSITIONS) is PackRefusalCode.MALFORMED


# ---------------------------------------------------------------------------------------------
# Construction refusals
# ---------------------------------------------------------------------------------------------


def test_too_many_positions_is_refused() -> None:
    many = tuple(
        _position(trade_ref=f"trd_01JA{index:022d}") for index in range(1, MAX_REVIEW_POSITIONS + 2)
    )
    assert _refusal(many) is PackRefusalCode.TOO_MANY_POSITIONS
    assert _refusal(many[:-1]) is None


@pytest.mark.parametrize(
    "changes",
    [
        {"trade_ref": "NEW"},
        {"trade_ref": "trd_01JA000000000000000000000I"},
        {"thesis_ref": "has space"},
        {"thesis_ref": ""},
        {"closed": 1},
        {"book": "PAPER"},
    ],
)
def test_malformed_position_is_refused(changes: dict[str, object]) -> None:
    with pytest.raises(ManagePackError) as caught:
        _position(**changes)
    assert caught.value.code is PackRefusalCode.MALFORMED


def test_context_accepts_only_facts_or_unknown() -> None:
    with pytest.raises(ManagePackError):
        replace(unknown_context(), oi=cast("Any", "UNKNOWN"))
    with pytest.raises(ManagePackError):
        ContextFact(reading="two words", data_ref="oi_0001")
    assert replace(unknown_context(), oi=Unknown.UNKNOWN) == unknown_context()


def test_negative_as_of_is_refused() -> None:
    with pytest.raises(ManagePackError):
        manage_pack_of(BOOK, POSITIONS, as_of_ns=-1)


def test_manage_pack_position_allocation_is_explicit() -> None:
    assert MAX_REVIEW_POSITIONS == 64
