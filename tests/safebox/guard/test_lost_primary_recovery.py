"""SI9 listens only after protecting a signed entry whose core PRIMARY was lost."""

import json
from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

import pytest

from tests.safebox.gate.fakes import BOOT_A, BOOT_B, FakeClock
from tests.safebox.guard import support
from tests.safebox.guard.fakes import FakeGuardReader
from tests.safebox.guard.test_native_economic_feed import (
    ENTRY,
    MS,
    NATIVE,
    NativeReader,
    make_shell,
    packets,
)
from tests.safebox.guard.test_shell import world
from trader_safebox.gate.journal import Journal, WriteAction, WriteKey, WriteState
from trader_safebox.gate.server import ProtectError
from trader_safebox.guard.backstops import SqliteStars
from trader_safebox.guard.closed_results import decode_state
from trader_safebox.guard.economic_state import EconomicStore
from trader_safebox.guard.shell import GuardProtectSteps, GuardShell, ReadAnswer, ReadRow
from trader_safebox.ledger import Ledger
from trader_safebox.wire import Venue


@dataclass
class AccountReads:
    history: NativeReader
    account: FakeGuardReader
    filled: str

    def read(self, venue: Venue, row: ReadRow) -> ReadAnswer | None:
        if row.path == "/fapi/v1/order" and "orderId" in row.params:
            self.history.requests.append(row)
            assert row.params["orderId"] == "o1"
            body = {
                "symbol": row.params["symbol"],
                "orderId": "o1",
                "clientOrderId": ENTRY,
                "origQty": "1",
                "executedQty": self.filled,
                "side": "BUY",
                "status": "FILLED" if self.filled == "1" else "PARTIALLY_FILLED",
            }
            return ReadAnswer(200, json.dumps(body).encode("ascii"))
        if row.path in self.history.rows:
            return self.history.read(venue, row)
        answer = self.account.read(venue, row)
        assert answer is None or isinstance(answer, ReadAnswer)
        return answer


def original_signing(tmp_path: Path, filled: str) -> tuple[NativeReader, GuardShell, WriteKey]:
    venue = Venue("BINANCE")
    segment, symbol, _asset = NATIVE[venue]
    path = tmp_path / "journal"
    path.mkdir(mode=0o700)
    ledger = Ledger(tmp_path / "sbox.db", clock=FakeClock())
    journal = Journal(path, boot_id=BOOT_A, clock=FakeClock())
    store = EconomicStore(ledger)
    key = WriteKey(venue.value, segment, symbol, ENTRY)
    journal.record(key, ENTRY, WriteState("INTENT"), action=WriteAction("PLACE"))
    store.entry_signing(venue, segment, symbol, ENTRY, arming=True, declared_stop=Decimal(99))
    journal.record(
        key, ENTRY, WriteState("SENT"), action=WriteAction("PLACE"), status=200, body="{}"
    )
    history = packets(venue, support.NOW_NS // MS, Fraction(1, 2))
    fill = history.rows["/fapi/v1/userTrades"][0]
    fill["qty"] = filled
    history.rows["/fapi/v1/userTrades"] = [fill]
    history.rows["/fapi/v1/income"] = history.rows["/fapi/v1/income"][:1]
    seed = make_shell(venue, history, store, journal, Fraction(1, 2))
    assert not seed.runtime.venues[venue].ours
    ledger.close()
    journal.close()
    return history, seed, key


@pytest.mark.parametrize(("filled", "observed"), [("1", "1"), ("0.5", "0.5"), ("0.5", "1")])
def test_restart_covers_the_quantity_executed_without_core_primary(
    tmp_path: Path, filled: str, observed: str
) -> None:
    history, seed, key = original_signing(tmp_path, filled)
    venue = Venue("BINANCE")
    symbol = key.symbol
    ledger = Ledger(tmp_path / "sbox.db", clock=FakeClock())
    journal = Journal(tmp_path / "journal", boot_id=BOOT_B, clock=FakeClock())
    stars = SqliteStars(tmp_path / "stars.db")
    try:
        store = EconomicStore(ledger)
        exchange = world(stars=stars, journal=journal)
        exchange.rig.runtime.venues[venue].meta = dict(seed.runtime.venues[venue].meta)
        exchange.rig.clock.advance(3)
        exchange.exchange.account.open(symbol, observed, "100", leverage=10, liq="90")
        exchange.exchange.account.balance = Decimal(199)
        reads = AccountReads(history, exchange.reader, filled)
        shell = GuardShell(
            runtime=exchange.rig.runtime,
            publisher=exchange.rig.publisher,
            schedule=exchange.shell.schedule,
            b1=exchange.b1,
            b2=exchange.shell.b2,
            reader=reads,
            writer=exchange.shell.writer,
            economic_store=store,
            ownership=journal,
        )
        assert stars.known() == ()
        assert not exchange.exchange.account.open_stops
        steps = GuardProtectSteps(shell)
        if observed != filled:
            with pytest.raises(ProtectError, match="complete native history"):
                steps.restore(venue)
            assert exchange.exchange.algo_posts() == []
            assert not shell.runtime.venues[venue].ours
            assert not stars.known()
            return
        assert steps.restore(venue).value == "RESTORED"
        assert steps.cover(venue)
        assert [p["triggerPrice"] for p in exchange.exchange.algo_posts()] == ["99"]
        (stop,) = exchange.exchange.account.open_stops
        assert stop["symbol"] == symbol
        assert stop["side"] == "SELL"
        assert stop["workingType"] == "MARK_PRICE"
        assert stop["closePosition"] is True
        assert journal.may_be_live(key)
        source = store.load(venue)
        assert source is not None
        assert source.allocator is not None
        (carry,) = decode_state(dict(source.allocator)).positions
        assert carry.signed_qty == Fraction(filled)
        assert carry.entry_price == Fraction(100)
        assert stars.refresh(venue, symbol).declared == Decimal(99)
        assert any(row.path == "/fapi/v1/order" for row in history.requests)
        assert steps.cover(venue)
        assert len(exchange.exchange.algo_posts()) == 1
    finally:
        stars.close()
        journal.close()
        ledger.close()
