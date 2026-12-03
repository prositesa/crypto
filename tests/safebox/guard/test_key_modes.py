"""Actual account-mode response DATA on the original connect-time reader contract."""

import json
from collections.abc import Callable

import pytest

from trader_safebox.guard.key_modes import check_account_modes
from trader_safebox.guard.shell import ReadAnswer, ReadRow
from trader_safebox.wire import Venue


class _Clock:
    def __init__(self) -> None:
        self.now = 1

    def monotonic_ns(self) -> int:
        return self.now

    def now_utc_ns(self) -> int:
        return self.now


class _Reader:
    def __init__(
        self, answers: dict[str, ReadAnswer | None], after: Callable[[], None] | None = None
    ) -> None:
        self.answers = answers
        self.calls: list[ReadRow] = []
        self.venues: list[Venue] = []
        self.after = after

    def read(self, venue: Venue, row: ReadRow) -> ReadAnswer | None:
        self.calls.append(row)
        self.venues.append(venue)
        if self.after is not None:
            self.after()
        return self.answers.get(row.params.get("symbol", row.path))


def _answer(document: object) -> ReadAnswer:
    return ReadAnswer(200, json.dumps(document).encode("utf-8"))


def _position(symbol: str, index: object = 0, *, cursor: str = "") -> ReadAnswer:
    return _answer(
        {
            "retCode": 0,
            "result": {
                "nextPageCursor": cursor,
                "list": [{"symbol": symbol, "positionIdx": index, "size": "0"}],
            },
        }
    )


def _check(
    venue: Venue,
    reader: _Reader,
    *,
    clock: _Clock | None = None,
    permission: ReadAnswer | None = None,
    positions: ReadAnswer | None = None,
    symbols: tuple[str, ...] = (),
) -> tuple[str, ...]:
    return check_account_modes(
        venue,
        reader,
        permission_answer=permission,
        positions_answer=positions,
        clock=clock or _Clock(),
        deadline_ns=100,
        symbols=symbols,
    )


def test_binance_reads_both_actual_mode_flags_without_writing() -> None:
    reader = _Reader(
        {
            "/fapi/v1/positionSide/dual": _answer({"dualSidePosition": False}),
            "/fapi/v1/multiAssetsMargin": _answer({"multiAssetsMargin": False}),
        }
    )
    assert _check(Venue.BINANCE, reader) == ()
    assert [row.path for row in reader.calls] == [
        "/fapi/v1/positionSide/dual",
        "/fapi/v1/multiAssetsMargin",
    ]
    assert all(row.segment == "USD_M" and not row.params for row in reader.calls)


@pytest.mark.parametrize("bad", [True, "false", 0, None])
def test_binance_never_infers_one_way_from_wrong_native_type(bad: object) -> None:
    reader = _Reader(
        {
            "/fapi/v1/positionSide/dual": _answer({"dualSidePosition": bad}),
            "/fapi/v1/multiAssetsMargin": _answer({"multiAssetsMargin": False}),
        }
    )
    assert _check(Venue.BINANCE, reader) == (
        "BN_ONE_WAY_REQUIRED" if bad is True else "ACCOUNT_MODE_UNPROVEN",
    )


def test_immutable_deadline_blocks_second_read_and_discards_late_first_result() -> None:
    clock = _Clock()
    reader = _Reader(
        {"/fapi/v1/positionSide/dual": _answer({"dualSidePosition": False})},
        after=lambda: setattr(clock, "now", 100),
    )
    assert "MODE_READ_DEADLINE" in _check(Venue.BINANCE, reader, clock=clock)
    assert len(reader.calls) == 1
    reader.calls.clear()
    assert _check(Venue.BINANCE, reader, clock=clock) == ("MODE_READ_DEADLINE",)
    assert not reader.calls


def test_reader_failure_remains_visible() -> None:
    def fail() -> None:
        raise OSError("synthetic owned read failure")

    with pytest.raises(OSError, match="synthetic owned"):
        _check(Venue.BINANCE, _Reader({}, fail))


def test_bybit_flat_symbols_are_proved_individually_from_actual_metadata_scope() -> None:
    reader = _Reader(
        {
            "/v5/account/info": _answer(
                {"retCode": 0, "result": {"marginMode": "ISOLATED_MARGIN"}}
            ),
            "BTCUSDT": _position("BTCUSDT"),
            "ETHUSDT": _position("ETHUSDT"),
        }
    )
    aggregate = _answer({"retCode": 0, "result": {"list": [], "nextPageCursor": ""}})
    assert _check(Venue.BYBIT, reader, positions=aggregate, symbols=("BTCUSDT", "ETHUSDT")) == ()
    assert [dict(row.params) for row in reader.calls] == [
        {},
        {"category": "linear", "symbol": "BTCUSDT"},
        {"category": "linear", "symbol": "ETHUSDT"},
    ]


def test_bybit_reuses_complete_existing_symbol_observation() -> None:
    reader = _Reader(
        {"/v5/account/info": _answer({"retCode": 0, "result": {"marginMode": "ISOLATED_MARGIN"}})}
    )
    assert _check(Venue.BYBIT, reader, positions=_position("BTCUSDT"), symbols=("BTCUSDT",)) == ()
    assert len(reader.calls) == 1


@pytest.mark.parametrize(
    ("position", "expected"),
    [
        (_position("BTCUSDT", 1), "BY_ONE_WAY_REQUIRED"),
        (_position("BTCUSDT", index=True), "POSITION_MODE_UNPROVEN"),
        (_position("ETHUSDT"), "POSITION_MODE_UNPROVEN"),
        (_position("BTCUSDT", cursor="next"), "POSITION_MODE_UNPROVEN"),
        (
            _answer({"retCode": 0, "result": {"list": [], "nextPageCursor": ""}}),
            "POSITION_MODE_UNPROVEN",
        ),
    ],
)
def test_bybit_rejects_hedge_wrong_symbol_incomplete_or_missing_flat_observation(
    position: ReadAnswer, expected: str
) -> None:
    reader = _Reader(
        {
            "/v5/account/info": _answer(
                {"retCode": 0, "result": {"marginMode": "ISOLATED_MARGIN"}}
            ),
            "BTCUSDT": position,
        }
    )
    assert expected in _check(Venue.BYBIT, reader, symbols=("BTCUSDT",))


def test_bybit_missing_scope_and_cross_margin_both_remain_visible() -> None:
    reader = _Reader(
        {"/v5/account/info": _answer({"retCode": 0, "result": {"marginMode": "REGULAR_MARGIN"}})}
    )
    assert _check(Venue.BYBIT, reader) == ("BY_ISOLATED_MARGIN_REQUIRED", "POSITION_MODE_UNPROVEN")


@pytest.mark.parametrize(
    ("level", "mode", "expected"),
    [
        ("2", "net_mode", ()),
        ("3", "net_mode", ("OKX_FUTURES_REQUIRED",)),
        ("2", "long_short_mode", ("OKX_NET_MODE_REQUIRED",)),
        (2, "net_mode", ("ACCOUNT_MODE_UNPROVEN",)),
        ("2", None, ("POSITION_MODE_UNPROVEN",)),
    ],
)
def test_okx_reuses_actual_account_config_without_extra_read(
    level: object, mode: object, expected: tuple[str, ...]
) -> None:
    reader = _Reader({})
    answer = _answer({"code": "0", "data": [{"acctLv": level, "posMode": mode}]})
    assert _check(Venue.OKX, reader, permission=answer) == expected
    assert not reader.calls


def test_kraken_keeps_original_shell_checks_without_inventing_a_mode_read() -> None:
    reader = _Reader({})
    assert _check(Venue.KRAKEN, reader) == ()
    assert not reader.calls
