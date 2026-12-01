"""Native guard reads, its actual journal and FULL economics form one independent producer."""

import json
from contextlib import closing
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

import pytest

from tests.safebox.gate.fakes import BOOT_A, BOOT_B, FakeClock, own_id
from tests.safebox.guard import support
from tests.safebox.guard.test_shell import world
from trader_safebox.gate.journal import Journal, WriteAction, WriteKey, WriteState
from trader_safebox.guard.closed_results import (
    AllocatorState,
    Instrument,
    decode_state,
    encode_state,
)
from trader_safebox.guard.economic_state import EconomicStore, control_of
from trader_safebox.guard.money import exact_decimal
from trader_safebox.guard.shell import GUARD_READS, GuardShell, ReadAnswer, ReadRow
from trader_safebox.guard.view import ReadKind, parse_equity
from trader_safebox.ledger import Ledger
from trader_safebox.wire import Family, Venue

D = Decimal
F = Fraction
MS = 1_000_000
ENTRY = own_id("ent")
EXIT = own_id("cls", 2)
NATIVE = {
    Venue.BINANCE: ("USD_M", "BTCUSDT", "USDT"),
    Venue.BYBIT: ("BYBIT_LINEAR", "BTCUSDT", "USDT"),
    Venue.OKX: ("OKX_SWAP", "BTC-USDT-SWAP", "USDT"),
    Venue.KRAKEN: ("KRAKEN_PF", "PF_XBTUSD", "USD"),
}


def date(milliseconds: int) -> str:
    return datetime.fromtimestamp(milliseconds // 1000, UTC).isoformat().replace("+00:00", "Z")


@dataclass
class NativeReader:
    venue: Venue
    rows: dict[str, list[dict[str, object]]]
    orders: dict[str, str] = field(default_factory=lambda: {"o1": ENTRY, "o2": EXIT})
    requests: list[ReadRow] = field(default_factory=list)
    positions: bytes = b""

    def read(self, venue: Venue, row: ReadRow) -> ReadAnswer:
        assert venue is self.venue
        self.requests.append(row)
        if row.path == GUARD_READS[venue][ReadKind.POSITIONS].path:
            return ReadAnswer(200, self.positions)
        if row.path == "/fapi/v1/order":
            body: object = {
                "symbol": row.params["symbol"],
                "orderId": row.params["orderId"],
                "clientOrderId": self.orders[row.params["orderId"]],
            }
        else:
            begin = int(
                row.params.get("startTime", row.params.get("begin", row.params.get("since", "0")))
            )
            end = int(
                row.params.get(
                    "endTime", row.params.get("end", row.params.get("before", str(10**18)))
                )
            )
            native = [
                item for item in self.rows[row.path] if begin <= self._time(row.path, item) <= end
            ]
            if venue is Venue.BINANCE:
                body = native
            elif venue is Venue.BYBIT:
                body = {"retCode": 0, "result": {"list": native, "nextPageCursor": ""}}
            elif venue is Venue.OKX:
                body = {"code": "0", "data": native}
            else:
                body = {"logs" if row.path.endswith("account-log") else "elements": native}
        return ReadAnswer(200, json.dumps(body).encode("ascii"))

    def _time(self, path: str, row: dict[str, object]) -> int:
        if self.venue is Venue.BINANCE:
            return int(str(row["time"]))
        if self.venue is Venue.BYBIT:
            return int(
                str(row["execTime" if path.endswith("execution/list") else "transactionTime"])
            )
        if self.venue is Venue.OKX:
            return int(str(row["fillTime" if path.endswith("fills-history") else "ts"]))
        if path.endswith("account-log"):
            return int(datetime.fromisoformat(str(row["date"])).timestamp()) * 1000
        return int(str(row["timestamp"]))


def packets(venue: Venue, at_ms: int, closed: Fraction) -> NativeReader:
    """Native gross/cash/fee fields, including partial cost carry, retain their own identities."""
    _segment, symbol, asset = NATIVE[venue]
    first, funding, last = at_ms + 1000, at_ms + 2000, at_ms + 3000
    qty, pnl, remaining = (
        str(exact_decimal(closed)),
        str(exact_decimal(-10 * closed)),
        str(exact_decimal(1 - closed)),
    )
    if venue is Venue.BINANCE:
        fills = [
            {
                "id": 1,
                "orderId": "o1",
                "symbol": symbol,
                "side": "BUY",
                "qty": "1",
                "price": "100",
                "commission": "1",
                "commissionAsset": asset,
                "realizedPnl": "0",
                "time": first,
            },
            {
                "id": 2,
                "orderId": "o2",
                "symbol": symbol,
                "side": "SELL",
                "qty": qty,
                "price": "90",
                "commission": "0.5",
                "commissionAsset": asset,
                "realizedPnl": pnl,
                "time": last,
            },
        ]
        cash = [
            {
                "tranId": 1,
                "tradeId": "1",
                "symbol": symbol,
                "asset": asset,
                "incomeType": "COMMISSION",
                "income": "-1",
                "time": first,
            },
            {
                "tranId": 2,
                "tradeId": "",
                "symbol": symbol,
                "asset": asset,
                "incomeType": "FUNDING_FEE",
                "income": "-2",
                "time": funding,
            },
            {
                "tranId": 3,
                "tradeId": "2",
                "symbol": symbol,
                "asset": asset,
                "incomeType": "REALIZED_PNL",
                "income": pnl,
                "time": last,
            },
            {
                "tranId": 4,
                "tradeId": "2",
                "symbol": symbol,
                "asset": asset,
                "incomeType": "COMMISSION",
                "income": "-0.5",
                "time": last,
            },
        ]
        return NativeReader(venue, {"/fapi/v1/userTrades": fills, "/fapi/v1/income": cash})
    if venue is Venue.BYBIT:
        fills = [
            {
                "execId": "e1",
                "orderId": "o1",
                "orderLinkId": ENTRY,
                "symbol": symbol,
                "side": "Buy",
                "execType": "Trade",
                "execQty": "1",
                "execPrice": "100",
                "execFee": "1",
                "feeCurrency": asset,
                "closedSize": "0",
                "execTime": str(first),
            },
            {
                "execId": "e2",
                "orderId": "o2",
                "orderLinkId": EXIT,
                "symbol": symbol,
                "side": "Sell",
                "execType": "Trade",
                "execQty": qty,
                "execPrice": "90",
                "execFee": "0.5",
                "feeCurrency": asset,
                "closedSize": qty,
                "execTime": str(last),
            },
        ]
        common: dict[str, object] = {
            "category": "linear",
            "symbol": symbol,
            "currency": asset,
            "extraFees": "",
            "transSubType": "",
            "bonusChange": "",
        }
        cash = [
            {
                **common,
                "id": "b1",
                "tradeId": "e1",
                "orderId": "o1",
                "orderLinkId": ENTRY,
                "side": "Buy",
                "type": "TRADE",
                "qty": "1",
                "size": "1",
                "tradePrice": "100",
                "cashFlow": "0",
                "funding": "",
                "fee": "1",
                "change": "-1",
                "transactionTime": str(first),
            },
            {
                **common,
                "id": "bf",
                "tradeId": "",
                "orderId": "",
                "orderLinkId": "",
                "side": "Buy",
                "type": "SETTLEMENT",
                "size": "1",
                "cashFlow": "0",
                "funding": "-2",
                "fee": "0",
                "change": "-2",
                "transactionTime": str(funding),
            },
            {
                **common,
                "id": "b2",
                "tradeId": "e2",
                "orderId": "o2",
                "orderLinkId": EXIT,
                "side": "Sell",
                "type": "TRADE",
                "qty": qty,
                "size": remaining,
                "tradePrice": "90",
                "cashFlow": pnl,
                "funding": "",
                "fee": "0.5",
                "change": str(exact_decimal(-10 * closed - F(1, 2))),
                "transactionTime": str(last),
            },
        ]
        return NativeReader(
            venue, {"/v5/execution/list": fills, "/v5/account/transaction-log": cash}
        )
    if venue is Venue.OKX:
        fills = [
            {
                "tradeId": "1",
                "ordId": "o1",
                "clOrdId": ENTRY,
                "instId": symbol,
                "side": "buy",
                "posSide": "net",
                "fillSz": "10",
                "fillPx": "100",
                "fee": "-1",
                "feeCcy": asset,
                "fillPnl": "0",
                "fillTime": str(first),
            },
            {
                "tradeId": "2",
                "ordId": "o2",
                "clOrdId": EXIT,
                "instId": symbol,
                "side": "sell",
                "posSide": "net",
                "fillSz": str(exact_decimal(10 * closed)),
                "fillPx": "90",
                "fee": "-0.5",
                "feeCcy": asset,
                "fillPnl": pnl,
                "fillTime": str(last),
            },
        ]
        common = {"instType": "SWAP", "instId": symbol, "ccy": asset}
        cash = [
            {
                **common,
                "billId": "b1",
                "type": "2",
                "subType": "3",
                "pnl": "0",
                "fee": "-1",
                "balChg": "-1",
                "ts": str(first),
            },
            {
                **common,
                "billId": "bf",
                "type": "8",
                "subType": "173",
                "pnl": "-2",
                "fee": "0",
                "balChg": "-2",
                "ts": str(funding),
            },
            {
                **common,
                "billId": "b2",
                "type": "2",
                "subType": "5",
                "pnl": pnl,
                "fee": "-0.5",
                "balChg": str(exact_decimal(-10 * closed - F(1, 2))),
                "ts": str(last),
            },
        ]
        return NativeReader(
            venue, {"/api/v5/trade/fills-history": fills, "/api/v5/account/bills-archive": cash}
        )
    common = {
        "tradeable": symbol,
        "feeCurrency": "USD",
        "tradeType": "userExecution",
        "fundingRealizationTime": first,
    }
    updates = [
        {
            "uid": "p1",
            "timestamp": first,
            "event": {
                "PositionUpdate": {
                    **common,
                    "oldPosition": "0",
                    "newPosition": "1",
                    "oldAverageEntryPrice": "0",
                    "newAverageEntryPrice": "100",
                    "positionChange": "open",
                    "updateReason": "trade",
                    "timestamp": first,
                    "fillTime": first,
                    "executionUid": "e1",
                    "executionPrice": "100",
                    "executionSize": "1",
                    "realizedPnL": "0",
                    "realizedFunding": "0",
                    "fee": "1",
                }
            },
        },
        {
            "uid": "pf",
            "timestamp": funding,
            "event": {
                "PositionUpdate": {
                    **common,
                    "oldPosition": "1",
                    "newPosition": "1",
                    "oldAverageEntryPrice": "100",
                    "newAverageEntryPrice": "100",
                    "positionChange": "noChange",
                    "updateReason": "fundingRealisation",
                    "timestamp": funding,
                    "fundingRealizationTime": funding,
                    "realizedPnL": "0",
                    "realizedFunding": "-2",
                    "fee": "0",
                }
            },
        },
        {
            "uid": "p2",
            "timestamp": last,
            "event": {
                "PositionUpdate": {
                    **common,
                    "oldPosition": "1",
                    "newPosition": remaining,
                    "oldAverageEntryPrice": "100",
                    "newAverageEntryPrice": "100" if remaining != "0" else "0",
                    "positionChange": "decrease" if closed < 1 else "close",
                    "updateReason": "trade",
                    "timestamp": last,
                    "fillTime": last,
                    "executionUid": "e2",
                    "executionPrice": "90",
                    "executionSize": qty,
                    "realizedPnL": pnl,
                    "realizedFunding": "0",
                    "fee": "0.5",
                }
            },
        },
    ]
    executions = [
        {
            "uid": f"x{n}",
            "timestamp": when,
            "event": {
                "execution": {
                    "execution": {
                        "uid": f"e{n}",
                        "order": {"uid": f"o{n}", "tradeable": symbol, "clientId": client},
                    }
                }
            },
        }
        for n, when, client in ((1, first, ENTRY), (2, last, EXIT))
    ]
    cash = [
        {
            "id": 1,
            "booking_uid": "p1",
            "date": date(first),
            "margin_account": "flex",
            "asset": "USD",
            "contract": symbol,
            "execution": "e1",
            "info": "futures trade",
            "old_balance": "200",
            "new_balance": "199",
            "realized_pnl": "0",
            "realized_funding": "0",
            "fee": "1",
            "liquidation_fee": "0",
        },
        {
            "id": 2,
            "booking_uid": "pf",
            "date": date(funding),
            "margin_account": "flex",
            "asset": "USD",
            "contract": symbol,
            "execution": "",
            "info": "funding rate change",
            "old_balance": "199",
            "new_balance": "197",
            "realized_funding": "-2",
        },
        {
            "id": 3,
            "booking_uid": "p2",
            "date": date(last),
            "margin_account": "flex",
            "asset": "USD",
            "contract": symbol,
            "execution": "e2",
            "info": "futures trade",
            "old_balance": "197",
            "new_balance": str(exact_decimal(197 - 10 * closed - F(1, 2))),
            "realized_pnl": pnl,
            "realized_funding": "0",
            "fee": "0.5",
            "liquidation_fee": "0",
        },
    ]
    return NativeReader(
        venue,
        {
            "/api/history/v3/positions": updates,
            "/api/history/v3/executions": executions,
            "/api/history/v3/account-log": cash,
        },
    )


def make_shell(
    venue: Venue,
    reader: NativeReader,
    store: EconomicStore,
    journal: Journal,
    closed: Fraction,
    *,
    deposit: bool = False,
    observe_transfer: bool = False,
) -> GuardShell:
    rig = support.rig(venue)
    item = rig.runtime.venues[venue]
    segment, symbol, asset = NATIVE[venue]
    original = item.meta[support.SYMBOL]
    instrument = Instrument(
        venue=venue,
        segment=segment,
        symbol=symbol,
        settle_asset=asset,
        quantity_multiplier=F(1, 10) if venue is Venue.OKX else F(1),
        family=Family.CRYPTO_PERPETUAL,
    )
    item.meta = {symbol: replace(original, economic=instrument)}
    if store.load(venue) is None:
        store.commit(
            venue,
            expected_revision=0,
            control=control_of(item, rig.runtime.latches, rig.runtime.steps),
            allocator=encode_state(AllocatorState(venue=venue, inventory_complete=True)),
            cursors={"genesis_ns": rig.clock.now_ns},
        )
    old = world()
    shell = GuardShell(
        runtime=rig.runtime,
        publisher=rig.publisher,
        schedule=old.shell.schedule,
        b1=old.b1,
        b2=old.shell.b2,
        reader=reader,
        writer=old.shell.writer,
        economic_store=store,
        ownership=journal,
    )
    rig.clock.advance(4 if deposit else 3)
    peer = rig.fakes[venue]
    wallet = exact_decimal(200 - 3 - 10 * closed - F(1, 2))
    if observe_transfer:
        # Read the untransferred wallet after the final fill/fee. The transfer occurs
        # in this native millisecond, followed by a separate funded account reading.
        peer.balance = wallet
        item.equity_read(parse_equity(venue, peer.equity_body()), rig.clock.now_ns)
        rig.clock.advance(0.0002)
    peer.balance = wallet + (50 if deposit else 0)
    item.equity_read(parse_equity(venue, peer.equity_body()), rig.clock.now_ns)
    if closed != 1:
        contracts = (1 - closed) / instrument.quantity_multiplier
        peer.open(symbol, str(exact_decimal(contracts)), "100", leverage=10, liq="90")
    reader.positions = peer.positions_body().encode("ascii")
    assert shell.read_kind(venue, ReadKind.POSITIONS, rig.clock.now_ns)
    return shell


def run_history_window(shell: GuardShell, reader: NativeReader) -> None:
    """Advance one original prefix to completion or hold, with one native read per step."""
    while True:
        previous = len(reader.requests)
        shell._economic_history()
        assert len(reader.requests) - previous <= 1
        if reader.venue not in shell._history_work:
            return


def add_deposit(reader: NativeReader, at_ms: int, closed: Fraction) -> None:
    venue = reader.venue
    if venue is Venue.BINANCE:
        row: dict[str, object] = {
            "tranId": 99,
            "symbol": "",
            "asset": "USDT",
            "incomeType": "TRANSFER",
            "income": "50",
            "time": at_ms,
        }
        path = "/fapi/v1/income"
    elif venue is Venue.BYBIT:
        row = {
            "id": "deposit99",
            "currency": "USDT",
            "type": "TRANSFER_IN",
            "change": "50",
            "transactionTime": str(at_ms),
        }
        path = "/v5/account/transaction-log"
    elif venue is Venue.OKX:
        row = {
            "billId": "deposit99",
            "ccy": "USDT",
            "type": "1",
            "subType": "11",
            "balChg": "50",
            "ts": str(at_ms),
        }
        path = "/api/v5/account/bills-archive"
    else:
        before = 200 - 3 - 10 * closed - F(1, 2)
        row = {
            "id": 99,
            "booking_uid": "deposit99",
            "date": date(at_ms),
            "margin_account": "flex",
            "asset": "USD",
            "info": "deposit",
            "old_balance": str(exact_decimal(before)),
            "new_balance": str(exact_decimal(before + 50)),
        }
        path = "/api/history/v3/account-log"
    reader.rows[path].append(row)


def assert_funded_nav(shell: GuardShell, venue: Venue, fast: Fraction, *, deposit: bool) -> None:
    item = shell.runtime.venues[venue]
    assert item.nav is not None
    assert item.nav.hwm_nav == D(1)
    assert item.nav.total_hwm_nav == D(1)
    assert item.day_start_usd == (D(250) if deposit else D(200))
    assert item.reference_usd == (D(250) if deposit else D(200))
    if deposit:
        before_flow_nav = (200 + fast) / 200
        assert item.nav.nav(item.equity_basis()) <= before_flow_nav
        assert before_flow_nav - item.nav.nav(item.equity_basis()) < F(1, 10**30)


@pytest.mark.parametrize("venue", list(Venue))
@pytest.mark.parametrize("closed", [F(1, 2), F(1)])
@pytest.mark.parametrize("deposit", [False, True])
def test_native_closed_net_fast_cash_and_original_lineage_survive_actual_restart(
    tmp_path: Path,
    venue: Venue,
    closed: Fraction,
    *,
    deposit: bool,
) -> None:
    gate_path = tmp_path / "gate"
    gate_path.mkdir(mode=0o700)
    path = tmp_path / "sbox.db"
    with (
        closing(Journal(gate_path, boot_id=BOOT_A, clock=FakeClock())) as journal,
        closing(Ledger(path, clock=FakeClock())) as ledger,
    ):
        segment, symbol, _asset = NATIVE[venue]
        for client in (ENTRY, EXIT):
            key = WriteKey(venue.value, segment, symbol, client)
            journal.record(key, client, WriteState.INTENT, action=WriteAction.PLACE)
            journal.record(
                key, client, WriteState.SENT, action=WriteAction.PLACE, status=200, body="{}"
            )
        store = EconomicStore(ledger)
        store.entry_signing(venue, segment, symbol, ENTRY, arming=True)
        reader = packets(venue, support.NOW_NS // MS, closed)
        if deposit:
            add_deposit(reader, support.NOW_NS // MS + 4000, closed)
        shell = make_shell(
            venue, reader, store, journal, closed, deposit=deposit, observe_transfer=deposit
        )
        run_history_window(shell, reader)
        day = support.NOW_NS // 86_400_000_000_000
        expected = (-13 * closed - F(1, 2), -3 - 10 * closed - F(1, 2))
        assert store.day_result(venue, day) == expected
        assert not shell.runtime.venues[venue].economic_source_pending
        assert_funded_nav(shell, venue, expected[1], deposit=deposit)
        item = shell.runtime.venues[venue]
        before = store.load(venue)
        assert before is not None
        assert before.allocator is not None
        assert len(decode_state(dict(before.allocator)).positions) == (0 if closed == 1 else 1)
    ledger = Ledger(path, clock=FakeClock())
    journal = Journal(gate_path, boot_id=BOOT_B, clock=FakeClock())
    try:
        reopened = EconomicStore(ledger)
        restarted = make_shell(venue, reader, reopened, journal, closed, deposit=deposit)
        assert restarted.runtime.venues[venue].economic_source_pending
        # Exact native closing-time overlap after original carry vanished.
        run_history_window(restarted, reader)
        assert reopened.day_result(venue, day) == expected
        assert not restarted.runtime.venues[venue].economic_source_pending
        after = reopened.load(venue)
        assert after is not None
        assert after.allocator == before.allocator
        assert restarted.runtime.venues[venue].nav == item.nav
    finally:
        ledger.close()
        journal.close()


@pytest.mark.parametrize("venue", list(Venue))
def test_disagreeing_native_cash_holds_before_booking_and_recovers_from_actual_rows(
    tmp_path: Path, venue: Venue
) -> None:
    gate_path = tmp_path / "gate"
    gate_path.mkdir(mode=0o700)
    journal = Journal(gate_path, boot_id=BOOT_A, clock=FakeClock())
    ledger = Ledger(tmp_path / "sbox.db", clock=FakeClock())
    try:
        segment, symbol, _asset = NATIVE[venue]
        for client in (ENTRY, EXIT):
            key = WriteKey(venue.value, segment, symbol, client)
            journal.record(key, client, WriteState.INTENT, action=WriteAction.PLACE)
        store = EconomicStore(ledger)
        store.entry_signing(venue, segment, symbol, ENTRY, arming=True)
        reader = packets(venue, support.NOW_NS // MS, F(1))
        shell = make_shell(venue, reader, store, journal, F(1))
        path = {
            Venue.BINANCE: "/fapi/v1/income",
            Venue.BYBIT: "/v5/account/transaction-log",
            Venue.OKX: "/api/v5/account/bills-archive",
            Venue.KRAKEN: "/api/history/v3/account-log",
        }[venue]
        good = dict(reader.rows[path][-1])
        row = reader.rows[path][-1]
        if venue is Venue.BINANCE:
            row["income"] = "-0.6"
        elif venue is Venue.BYBIT:
            row["fee"], row["change"] = "0.6", "-10.6"
        elif venue is Venue.OKX:
            row["fee"], row["balChg"] = "-0.6", "-10.6"
        else:
            row["fee"], row["new_balance"] = "0.6", "186.4"
        run_history_window(shell, reader)
        day = support.NOW_NS // 86_400_000_000_000
        assert store.day_result(venue, day) == (F(0), F(0))
        assert shell.runtime.venues[venue].economic_source_pending
        snapshot = store.load(venue)
        assert snapshot is not None
        assert snapshot.allocator is not None
        assert not decode_state(dict(snapshot.allocator)).positions
        reader.rows[path][-1] = good
        run_history_window(shell, reader)
        assert store.day_result(venue, day) == (F(-27, 2), F(-27, 2))
        assert not shell.runtime.venues[venue].economic_source_pending
    finally:
        ledger.close()
        journal.close()
