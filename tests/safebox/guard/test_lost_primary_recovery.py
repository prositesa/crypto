"""Keyless signed-position protection before reconstruction of a lost PRIMARY."""

import json
from decimal import Decimal
from pathlib import Path

import pytest

from tests.safebox.gate.fakes import FakeClock, make_gate, own_id
from tests.safebox.guard.test_shell import BN, SYM, world
from trader_safebox.gate.journal import WriteAction, WriteKey, WriteState
from trader_safebox.gate.server import ProtectError, protect
from trader_safebox.guard.backstops import SqliteStars
from trader_safebox.guard.economic_state import EconomicStore
from trader_safebox.guard.shell import GuardProtectSteps, GuardShell, ReadAnswer
from trader_safebox.ledger import Ledger


def test_unresolved_order_query_never_prevents_existing_stop_protection(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    stars = SqliteStars(tmp_path / "stars.db")
    stars.declare(BN, SYM, Decimal(99))
    gate = make_gate(tmp_path / "journal")
    ledger = Ledger(tmp_path / "sbox.db", clock=FakeClock())
    try:
        key = WriteKey(BN.value, "USD_M", SYM, own_id("ent", 41))
        gate.journal.record(key, "original", WriteState.INTENT, action=WriteAction.PLACE)
        w = world(journal=gate.journal, stars=stars)
        store = EconomicStore(ledger)
        store.entry_signing(BN, key.segment, key.symbol, key.client_id, arming=False)
        w.shell.economic_store = store
        w.exchange.account.open(SYM, "0.5", "100", leverage=10, liq="90")
        original = w.reader.read
        failed: list[str] = []

        def query_failure(venue: object, row: object) -> object:
            path = getattr(row, "path", "")
            if path in {"/fapi/v1/order", "/fapi/v1/algoOrder"}:
                failed.append(path)
                return None
            return original(venue, row)  # type: ignore[arg-type]

        monkeypatch.setattr(w.reader, "read", query_failure)
        for _ in range(2):
            with pytest.raises(ProtectError, match="unresolved"):
                protect(gate.journal, GuardProtectSteps(w.shell))
            assert gate.journal.unresolved() == (key,)
            (stop,) = w.exchange.account.open_stops
            assert stop["symbol"] == SYM
            assert stop["side"] == "SELL"
            assert stop["closePosition"] is True
            assert stop["reduceOnly"] is True
            assert len(w.exchange.algo_posts()) == 1
        assert failed == ["/fapi/v1/order", "/fapi/v1/order"]
    finally:
        stars.close()
        gate.journal.close()
        ledger.close()


@pytest.mark.parametrize("role", ["gps", "ent"])
def test_unknown_guard_stop_is_not_duplicated_when_query_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, role: str
) -> None:
    stars = SqliteStars(tmp_path / "stars.db")
    stars.declare(BN, SYM, Decimal(99))
    gate = make_gate(tmp_path / "journal")
    try:
        # A client-id role alone does not prove the request was an entry.
        key = WriteKey(BN.value, "USD_M", SYM, own_id(role, 42))
        gate.journal.record(key, "prior-stop", WriteState.INTENT, action=WriteAction.PLACE)
        w = world(journal=gate.journal, stars=stars)
        w.exchange.account.open(SYM, "0.5", "100", leverage=10, liq="90")
        original = w.reader.read

        def query_failure(venue: object, row: object) -> object:
            if getattr(row, "path", "") in {"/fapi/v1/order", "/fapi/v1/algoOrder"}:
                return None
            return original(venue, row)  # type: ignore[arg-type]

        monkeypatch.setattr(w.reader, "read", query_failure)
        with pytest.raises(ProtectError, match="unresolved"):
            protect(gate.journal, GuardProtectSteps(w.shell))
        assert gate.journal.unresolved() == (key,)
        assert not w.exchange.algo_posts()
        assert not w.exchange.account.open_stops
    finally:
        stars.close()
        gate.journal.close()


def test_unknown_stop_blocks_only_its_own_instrument(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    other = "ETHUSDT"
    stars = SqliteStars(tmp_path / "stars.db")
    stars.declare(BN, SYM, Decimal(99))
    stars.declare(BN, other, Decimal(99))
    gate = make_gate(tmp_path / "journal")
    try:
        key = WriteKey(BN.value, "USD_M", SYM, own_id("gps", 43))
        gate.journal.record(key, "prior-stop", WriteState.INTENT, action=WriteAction.PLACE)
        w = world(journal=gate.journal, stars=stars)
        item = w.rig.runtime.venues[BN]
        item.meta[other] = item.meta[SYM]
        w.exchange.account.open(SYM, "0.5", "100", leverage=10, liq="90")
        w.exchange.account.open(other, "0.5", "100", leverage=10, liq="90")
        original = w.reader.read

        def query_failure(venue: object, row: object) -> object:
            if getattr(row, "path", "") in {"/fapi/v1/order", "/fapi/v1/algoOrder"}:
                return None
            return original(venue, row)  # type: ignore[arg-type]

        monkeypatch.setattr(w.reader, "read", query_failure)
        with pytest.raises(ProtectError, match="unresolved"):
            protect(gate.journal, GuardProtectSteps(w.shell))
        assert gate.journal.unresolved() == (key,)
        assert [stop["symbol"] for stop in w.exchange.account.open_stops] == [other]
        assert len(w.exchange.algo_posts()) == 1
    finally:
        stars.close()
        gate.journal.close()


@pytest.mark.parametrize("filled", ["1", "0.5"])
def test_retained_stop_protects_actual_position_without_primary_or_history(
    tmp_path: Path, filled: str
) -> None:
    path = tmp_path / "stars.db"
    original = SqliteStars(path)
    original.declare(BN, SYM, Decimal(99))
    original.close()
    stars = SqliteStars(path)
    gate = make_gate(tmp_path / "journal")
    try:
        w = world(journal=gate.journal, stars=stars)
        w.exchange.account.open(SYM, filled, "100", leverage=10, liq="90")
        steps = GuardProtectSteps(w.shell)
        assert steps.restore(BN).value == "RESTORED"
        assert not w.exchange.account.open_stops
        # No PRIMARY row, GUARD_ENTRY, client-id prefix or native history is used.
        assert steps.cover(BN)
        (stop,) = w.exchange.account.open_stops
        assert stop["symbol"] == SYM
        assert stop["side"] == "SELL"
        assert stop["workingType"] == "MARK_PRICE"
        trigger_price = stop["triggerPrice"]
        assert isinstance(trigger_price, str)
        assert Decimal(0) < Decimal(trigger_price) < Decimal(100)
        assert stop["closePosition"] is True
        assert stop["reduceOnly"] is True
        assert abs(w.exchange.account.positions[SYM].qty) == Decimal(filled)
        assert "/fapi/v1/userTrades" not in w.reader.paths
        assert "/fapi/v1/income" not in w.reader.paths
        assert steps.cover(BN)
        assert len(w.exchange.algo_posts()) == 1
    finally:
        stars.close()
        gate.journal.close()


def test_unregistered_signed_position_cannot_pass_empty_protection_census(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    w = world()
    w.exchange.account.open(SYM, "0.5", "100", leverage=10, liq="90")
    steps = GuardProtectSteps(w.shell)
    original = w.reader.read
    monkeypatch.setattr(
        w.reader,
        "read",
        lambda venue, row: (
            None if getattr(row, "path", "") == "/fapi/v1/exchangeInfo" else original(venue, row)
        ),
    )
    with pytest.raises(ProtectError, match="no instrument terms"):
        steps.restore(BN)
    assert SYM in w.rig.runtime.venues[BN].positions
    assert not steps.cover(BN)
    assert not w.exchange.account.open_stops


def test_temporary_stop_rechecks_a_moved_signed_mark_before_placement(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    stars = SqliteStars(tmp_path / "stars.db")
    gate = make_gate(tmp_path / "journal")
    try:
        w = world(journal=gate.journal, stars=stars)
        w.exchange.account.open(SYM, "0.5", "100", leverage=10, liq="90")
        original = w.reader.read
        positions = 0

        def moving_read(venue: object, row: object) -> object:
            nonlocal positions
            path = getattr(row, "path", "")
            if path == "/fapi/v1/exchangeInfo":
                catalog = {
                    "symbols": [
                        {
                            "symbol": SYM,
                            "pair": SYM,
                            "baseAsset": "BTC",
                            "quoteAsset": "USDT",
                            "marginAsset": "USDT",
                            "status": "TRADING",
                            "contractType": "PERPETUAL",
                            "underlyingType": "COIN",
                            "filters": [
                                {
                                    "filterType": "PRICE_FILTER",
                                    "tickSize": "0.1",
                                    "minPrice": "0.1",
                                    "maxPrice": "1000000",
                                },
                                {"filterType": "LOT_SIZE", "minQty": "0.001"},
                            ],
                        }
                    ]
                }
                return ReadAnswer(200, json.dumps(catalog).encode())
            answer = original(venue, row)  # type: ignore[arg-type]
            if path == "/fapi/v3/positionRisk":
                positions += 1
                if positions > 1:
                    assert isinstance(answer, ReadAnswer)
                    rows = json.loads(answer.body)
                    rows[0]["markPrice"] = "98"
                    w.exchange.mark = Decimal(98)
                    return ReadAnswer(200, json.dumps(rows).encode())
            return answer

        monkeypatch.setattr(w.reader, "read", moving_read)
        protect(gate.journal, GuardProtectSteps(w.shell))
        (stop,) = w.exchange.account.open_stops
        trigger_price = stop["triggerPrice"]
        assert isinstance(trigger_price, str)
        assert Decimal(trigger_price) < Decimal(98)
        assert not [
            p
            for method, path, p in w.exchange.seen
            if method == "POST" and path == "/fapi/v1/order"
        ]
        assert abs(w.exchange.account.positions[SYM].qty) == Decimal("0.5")
    finally:
        stars.close()
        gate.journal.close()


def test_retained_stop_is_not_placed_without_instrument_terms(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    stars = SqliteStars(tmp_path / "stars.db")
    stars.declare(BN, SYM, Decimal(99))
    try:
        w = world(stars=stars)
        w.exchange.account.open(SYM, "0.5", "100", leverage=10, liq="90")
        w.rig.runtime.venues[BN].meta.clear()
        original = w.reader.read
        monkeypatch.setattr(
            w.reader,
            "read",
            lambda venue, row: (
                None
                if getattr(row, "path", "") == "/fapi/v1/exchangeInfo"
                else original(venue, row)
            ),
        )
        with pytest.raises(ProtectError, match="no instrument terms"):
            GuardProtectSteps(w.shell).restore(BN)
        assert not w.exchange.algo_posts()
    finally:
        stars.close()


@pytest.mark.parametrize(
    ("filled", "prices", "side"),
    [
        ("1", ("1", "2", "1000"), "SELL"),
        ("0.5", ("1", "2", "1000"), "SELL"),
        ("-0.5", ("1", "200", "300"), "BUY"),
    ],
)
def test_signed_position_does_not_reuse_unrelated_entry_stops(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, filled: str, prices: tuple[str, ...], side: str
) -> None:
    ledger_path = tmp_path / "sbox.db"
    ledger = Ledger(ledger_path, clock=FakeClock())
    store = EconomicStore(ledger)
    for index, price in enumerate(prices):
        # IDs intentionally have no bot role prefix and are not used for adoption.
        store.entry_signing(
            BN, "USD_M", SYM, f"retained-{index}", arming=False, declared_stop=Decimal(price)
        )
    ledger.close()
    ledger = Ledger(ledger_path, clock=FakeClock())
    stars = SqliteStars(tmp_path / "stars.db")
    # A stale local star has no side or position-generation lineage.
    stars.declare(BN, SYM, Decimal("300" if filled.startswith("-") else "1"))
    gate = make_gate(tmp_path / "journal")
    try:
        store = EconomicStore(ledger)
        w = world(journal=gate.journal, stars=stars)
        original_read = w.reader.read

        def read_with_catalog(venue: object, row: object) -> object:
            if getattr(row, "path", "") != "/fapi/v1/exchangeInfo":
                return original_read(venue, row)  # type: ignore[arg-type]
            native = {
                "symbols": [
                    {
                        "symbol": SYM,
                        "pair": SYM,
                        "baseAsset": "BTC",
                        "quoteAsset": "USDT",
                        "marginAsset": "USDT",
                        "status": "TRADING",
                        "contractType": "PERPETUAL",
                        "underlyingType": "COIN",
                        "filters": [
                            {
                                "filterType": "PRICE_FILTER",
                                "tickSize": "0.1",
                                "minPrice": "0.1",
                                "maxPrice": "1000000",
                            },
                            {"filterType": "LOT_SIZE", "minQty": "0.001"},
                        ],
                    }
                ]
            }
            return ReadAnswer(200, json.dumps(native).encode())

        monkeypatch.setattr(w.reader, "read", read_with_catalog)
        shell = GuardShell(
            runtime=w.rig.runtime,
            publisher=w.rig.publisher,
            schedule=w.shell.schedule,
            b1=w.b1,
            b2=w.shell.b2,
            reader=w.reader,
            writer=w.shell.writer,
            economic_store=store,
            ownership=gate.journal,
        )
        w.exchange.account.open(
            SYM, filled, "100", leverage=10, liq="110" if filled.startswith("-") else "90"
        )
        steps = GuardProtectSteps(shell)
        assert stars.known() == ((BN, SYM),)
        assert steps.restore(BN).value == "RESTORED"
        assert not w.exchange.account.open_stops
        assert steps.cover(BN)
        (stop,) = w.exchange.account.open_stops
        assert stop["side"] == side
        assert stop["triggerPrice"] not in prices
        assert stop["closePosition"] is True
        assert stop["reduceOnly"] is True
        assert abs(w.exchange.account.positions[SYM].qty) == abs(Decimal(filled))
        assert w.rig.runtime.venues[BN].economic_pending
        assert "/fapi/v1/userTrades" not in w.reader.paths
        assert "/fapi/v1/income" not in w.reader.paths
        assert steps.cover(BN)
        assert len(w.exchange.algo_posts()) == 1
    finally:
        stars.close()
        gate.journal.close()
        ledger.close()
