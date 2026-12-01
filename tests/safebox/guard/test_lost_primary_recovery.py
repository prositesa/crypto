"""Keyless signed-position protection before reconstruction of a lost PRIMARY."""

from decimal import Decimal
from pathlib import Path

import pytest

from tests.safebox.gate.fakes import FakeClock, make_gate
from tests.safebox.guard.test_shell import BN, SYM, world
from trader_safebox.gate.server import ProtectError
from trader_safebox.guard.backstops import SqliteStars
from trader_safebox.guard.economic_state import EconomicStore
from trader_safebox.guard.shell import GuardProtectSteps, GuardShell
from trader_safebox.ledger import Ledger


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
        assert stop["triggerPrice"] == "99"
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


def test_unregistered_signed_position_cannot_pass_empty_protection_census() -> None:
    w = world()
    w.exchange.account.open(SYM, "0.5", "100", leverage=10, liq="90")
    steps = GuardProtectSteps(w.shell)
    assert steps.restore(BN).value == "RESTORED"
    assert SYM in w.rig.runtime.venues[BN].positions
    assert not steps.cover(BN)
    assert not w.exchange.account.open_stops


def test_retained_stop_is_not_placed_without_instrument_terms(tmp_path: Path) -> None:
    stars = SqliteStars(tmp_path / "stars.db")
    stars.declare(BN, SYM, Decimal(99))
    try:
        w = world(stars=stars)
        w.exchange.account.open(SYM, "0.5", "100", leverage=10, liq="90")
        w.rig.runtime.venues[BN].meta.clear()
        with pytest.raises(ProtectError, match="no instrument terms"):
            GuardProtectSteps(w.shell).restore(BN)
        assert not w.exchange.algo_posts()
    finally:
        stars.close()


@pytest.mark.parametrize(
    ("filled", "prices", "expected", "side"),
    [
        ("1", ("96", "99", "104"), "99", "SELL"),
        ("0.5", ("96", "99", "104"), "99", "SELL"),
        ("-0.5", ("96", "101", "104"), "101", "BUY"),
    ],
)
def test_signed_position_uses_retained_entry_stop_before_native_history(
    tmp_path: Path, filled: str, prices: tuple[str, ...], expected: str, side: str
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
    gate = make_gate(tmp_path / "journal")
    try:
        store = EconomicStore(ledger)
        w = world(journal=gate.journal, stars=stars)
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
        assert stars.known() == ()
        assert steps.restore(BN).value == "RESTORED"
        assert not w.exchange.account.open_stops
        assert steps.cover(BN)
        (stop,) = w.exchange.account.open_stops
        assert stop["side"] == side
        assert stop["triggerPrice"] == expected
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
