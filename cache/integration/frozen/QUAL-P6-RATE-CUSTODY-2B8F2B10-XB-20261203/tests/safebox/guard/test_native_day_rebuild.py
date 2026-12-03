"""The first signed economic cut after a missed UTC midnight rebuilds its own day."""

from dataclasses import replace
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

import pytest

from tests.safebox.gate.fakes import own_id
from tests.safebox.guard.test_independent_economic_cut import deposit, native_account
from tests.safebox.guard.test_native_economic_feed import MS, NATIVE, NativeReader, packets
from tests.safebox.guard.test_shell import World
from trader_safebox.gate.journal import WriteAction, WriteKey, WriteState
from trader_safebox.guard.closed_results import Instrument
from trader_safebox.guard.economic_state import EconomicStore
from trader_safebox.guard.shell import GuardReader, GuardShell, ReadAnswer, ReadRow
from trader_safebox.guard.view import DAY_NS, ReadKind
from trader_safebox.wire import Family, Venue

BN = Venue.BINANCE
INCOME = "/fapi/v1/income"
FILLS = "/fapi/v1/userTrades"


class DayReader:
    def __init__(self, account: GuardReader, history: NativeReader) -> None:
        self.account = account
        self.history = history

    def read(self, venue: Venue, row: ReadRow) -> ReadAnswer | None:
        if row.path in {INCOME, FILLS, "/fapi/v1/order"}:
            return self.history.read(venue, row)
        return self.account.read(venue, row)


def prefix_requests(history: NativeReader) -> int:
    """The independent scheduler also polls the account ledger without a history window."""
    return sum(row.path != INCOME or bool(row.params) for row in history.requests)


def install_roundtrip(
    shell: GuardShell, history: NativeReader, store: EconomicStore, start_ms: int, offset: int
) -> None:
    segment, symbol, asset = NATIVE[BN]
    item = shell.runtime.venues[BN]
    item.meta[symbol] = replace(
        item.meta[symbol],
        economic=Instrument(
            venue=BN,
            segment=segment,
            symbol=symbol,
            settle_asset=asset,
            quantity_multiplier=Fraction(1),
            family=Family.CRYPTO_PERPETUAL,
        ),
    )
    source = packets(BN, start_ms, Fraction(1))
    journal = shell.ownership
    assert journal is not None
    for i, fill in enumerate(source.rows[FILLS], 1):
        original = own_id("ent" if i == 1 else "cls", offset + i)
        order = f"o{offset + i}"
        fill["orderId"], fill["id"] = order, offset + i
        history.orders[order] = original
        key = WriteKey(BN.value, segment, symbol, original)
        journal.record(key, original, WriteState.INTENT, action=WriteAction.PLACE)
        journal.record(
            key, original, WriteState.SENT, action=WriteAction.PLACE, status=200, body="{}"
        )
        if i == 1:
            store.entry_signing(BN, segment, symbol, original, arming=True)
    history.rows.setdefault(FILLS, []).extend(source.rows[FILLS])
    for row in source.rows[INCOME]:
        row["tranId"] = offset + int(str(row["tranId"]))
        if row["tradeId"]:
            row["tradeId"] = str(offset + int(str(row["tradeId"])))
        history.rows[INCOME].append(row)


def recover(
    scene: World, shell: GuardShell, history: NativeReader, at_ns: int, wallet: str
) -> None:
    shell.reader = DayReader(shell.reader, history)
    scene.rig.clock.now_ns = at_ns
    scene.reader.account.balance = Decimal(wallet)
    assert shell.read_kind(BN, ReadKind.EQUITY, at_ns)
    assert shell.read_kind(BN, ReadKind.POSITIONS, at_ns)
    for _ in range(80):
        requests = prefix_requests(history)
        shell.tick()
        assert prefix_requests(history) - requests <= 1
        item = shell.runtime.venues[BN]
        if not item.economic_source_pending and not item.day_unbuilt:
            break


@pytest.mark.parametrize("flow", [50, -20])
def test_first_post_gap_native_cut_restores_its_midnight_and_only_its_external_flows(
    tmp_path: Path, flow: int
) -> None:
    with native_account(tmp_path) as (scene, shell, history, store):
        midnight = (shell.now_ns() // DAY_NS + 1) * DAY_NS
        install_roundtrip(shell, history, store, midnight // MS - 10_000, 10)
        install_roundtrip(shell, history, store, midnight // MS - 1_000, 20)
        deposit(history, flow, midnight + 4_000 * MS)
        recover(scene, shell, history, midnight + 5_000 * MS, str(173 + flow))
        item = shell.runtime.venues[BN]
        assert not item.day_unbuilt
        assert not item.economic_pending
        assert item.day_start_usd == Decimal("186.5") + flow
        assert item.realized_day_net_usd == Decimal("-13.5")
        saved = store.load(BN)
        assert saved is not None
        assert saved.control["day_index"] == midnight // DAY_NS
        assert saved.control["day_start_usd"] == str(item.day_start_usd)
        assert saved.control["day_unbuilt"] is False
        assert any(r.path == INCOME and not r.params for r in history.requests)
        assert any(r.params.get("startTime") == str(midnight // MS) for r in history.requests)


@pytest.mark.parametrize("marked", [False, True])
def test_carried_position_requires_its_original_midnight_loss_side_mark(
    tmp_path: Path, *, marked: bool
) -> None:
    with native_account(tmp_path) as (scene, shell, history, store):
        midnight = (shell.now_ns() // DAY_NS + 1) * DAY_NS
        install_roundtrip(shell, history, store, midnight // MS - 2_000, 10)
        if marked:
            scene.rig.clock.now_ns = midnight + 100 * MS
            scene.rig.feed_marks(mark="95")
        recover(scene, shell, history, midnight + 5_000 * MS, "186.5")
        item = shell.runtime.venues[BN]
        assert not item.economic_source_pending
        assert item.day_unbuilt is not marked
        assert item.day_start_usd == (Decimal(194) if marked else None)
        saved = store.load(BN)
        assert saved is not None
        assert saved.control["day_unbuilt"] is not marked
        count = prefix_requests(history)
        shell.tick()
        shell.tick()
        assert prefix_requests(history) == count


def test_midnight_rebuild_in_progress_cannot_install_an_unrelated_day(tmp_path: Path) -> None:
    with native_account(tmp_path) as (scene, shell, history, store):
        midnight = (shell.now_ns() // DAY_NS + 1) * DAY_NS
        install_roundtrip(shell, history, store, midnight // MS - 1_000, 10)
        shell.reader = DayReader(shell.reader, history)
        scene.rig.clock.now_ns = midnight + 5_000 * MS
        scene.reader.account.balance = Decimal("186.5")
        assert shell.read_kind(BN, ReadKind.EQUITY, shell.now_ns())
        assert shell.read_kind(BN, ReadKind.POSITIONS, shell.now_ns())
        for _ in range(70):
            count = prefix_requests(history)
            shell.tick()
            assert prefix_requests(history) - count <= 1
            if any(r.params.get("startTime") == str(midnight // MS) for r in history.requests):
                break
        else:
            pytest.fail("the original-day native rebuild did not start")
        item = shell.runtime.venues[BN]
        assert item.day_unbuilt
        scene.rig.clock.advance(DAY_NS // 1_000_000_000)
        shell.tick()
        assert item.day_index == midnight // DAY_NS + 1
        assert item.day_unbuilt
        assert item.day_start_usd is None
        saved = store.load(BN)
        assert saved is not None
        assert saved.control["day_unbuilt"] is True


def test_a_negative_original_midnight_equity_cannot_release_the_day(tmp_path: Path) -> None:
    with native_account(tmp_path) as (scene, shell, history, store):
        midnight = (shell.now_ns() // DAY_NS + 1) * DAY_NS
        install_roundtrip(shell, history, store, midnight // MS - 2_000, 10)
        for row in history.rows[FILLS]:
            row["qty"] = "3"
            if row["side"] == "SELL":
                row["realizedPnl"] = "-30"
        for row in history.rows[INCOME]:
            if row["incomeType"] == "REALIZED_PNL":
                row["income"] = "-30"
        scene.rig.clock.now_ns = midnight + 100 * MS
        scene.rig.feed_marks(mark="1")
        recover(scene, shell, history, midnight + 5_000 * MS, "166.5")
        item = shell.runtime.venues[BN]
        assert not item.economic_source_pending
        assert item.day_unbuilt
        assert item.day_start_usd is None
        saved = store.load(BN)
        assert saved is not None
        assert saved.control["day_unbuilt"] is True
