"""Emergency protection rechecks approved inputs after signed reads and durable CAS."""

import json
from dataclasses import replace
from decimal import Decimal
from pathlib import Path

import pytest

from tests.safebox import guard_support as gs
from tests.safebox.gate.fakes import BOOT_A, Events, FakeClock, known_clocks, make_gate
from tests.safebox.guard.fakes import FakeExchange, FakeVenue
from tests.safebox.guard.test_lost_primary_cold_production import NativeReads
from trader_safebox import sbx
from trader_safebox.gate.journal import StatusKind, WriteKey
from trader_safebox.gate.server import Delivered, ProtectError, protect
from trader_safebox.gate.weight import WeightBook
from trader_safebox.guard.rules import Lane
from trader_safebox.guard.shell import GuardProtectSteps, ShellParts, compose_guard
from trader_safebox.guard.view import ReadKind
from trader_safebox.ledger import Ledger
from trader_safebox.wire import CeilingKey, Venue


@pytest.mark.parametrize("change_during_cas", [False, True])
def test_recheck_uses_current_ceiling_and_blocks_stale_cas(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, change_during_cas: bool
) -> None:
    gate = make_gate(tmp_path / "journal")
    clock = FakeClock()
    ledger = Ledger(tmp_path / "sbox.db", clock=clock)
    events = Events()
    account = FakeVenue(venue=Venue.BINANCE, balance=Decimal(200))
    account.open(gs.SYMBOL, "0.5", "100", leverage=10, liq="90")
    exchange = FakeExchange(account=account)
    reader = NativeReads(account)
    config = replace(sbx.production_guard_config(gs.ceilings()), stars_path=tmp_path / "stars.db")
    shell = compose_guard(
        config,
        ShellParts(
            journal=gate.journal, dispatcher=exchange, reader=reader,  # type: ignore[arg-type]
            clocks=known_clocks(clock), weights=WeightBook(), events=events,
            clock=clock, streams={}, economic_ledger=ledger,
        ),
    )

    def lower_ceiling() -> None:
        old = shell.runtime.ceilings
        values = dict(old.values)
        values[CeilingKey.RISK_PER_TRADE] = Decimal("0.00001")
        shell.runtime.ceilings = replace(old, values=values)

    original_read = reader.read
    position_reads = 0

    def changed_read(venue: object, request: object, *, sign_basis_ms: int) -> object:
        nonlocal position_reads
        result = original_read(venue, request, sign_basis_ms=sign_basis_ms)  # type: ignore[arg-type]
        if getattr(request, "path", "") != "/fapi/v3/positionRisk":
            return result
        position_reads += 1
        if position_reads < 2:
            return result
        if not change_during_cas:
            lower_ceiling()
        else:
            assert isinstance(result, Delivered)
            rows = json.loads(result.body)
            rows[0]["markPrice"] = "98"
            exchange.mark = Decimal(98)
            return replace(result, body=json.dumps(rows).encode())
        return result

    monkeypatch.setattr(reader, "read", changed_read)
    if change_during_cas:
        stars = shell.b1.stars()
        original_change = stars.change
        writes = 0

        def changed_cas(*args: object, **kwargs: object) -> object:
            nonlocal writes
            result = original_change(*args, **kwargs)  # type: ignore[arg-type]
            writes += 1
            if writes == 2:
                lower_ceiling()
            return result

        monkeypatch.setattr(stars, "change", changed_cas)
    try:
        if change_during_cas:
            try:
                protect(gate.journal, GuardProtectSteps(shell))
            except ProtectError:
                pass  # an unfinished recheck may leave HOLD instead of signing
            assert writes >= 2
            posts = exchange.algo_posts()
            if posts:
                rechecks = [fields for kind, fields in events.rows
                            if kind == "GUARD_TEMP_STOP_RISK_RECHECK"]
                assert Decimal(str(rechecks[-1]["known_budget_usd"])) <= Decimal("0.002")
                assert Decimal(posts[-1]["triggerPrice"]) == Decimal(str(rechecks[-1]["price"]))
                assert Decimal(posts[-1]["triggerPrice"]) < Decimal(98)
        else:
            protect(gate.journal, GuardProtectSteps(shell))
            rechecks = [fields for kind, fields in events.rows if kind == "GUARD_TEMP_STOP_RISK_RECHECK"]
            assert rechecks
            assert Decimal(str(rechecks[-1]["known_budget_usd"])) <= Decimal("0.002")
    finally:
        shell.b1.stars().close()
        gate.journal.close()
        ledger.close()


def test_ceiling_change_immediately_before_dispatch_never_sends_stale_stop(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    gate = make_gate(tmp_path / "journal")
    clock = FakeClock()
    ledger = Ledger(tmp_path / "sbox.db", clock=clock)
    account = FakeVenue(venue=Venue.BINANCE, balance=Decimal(200))
    account.open(gs.SYMBOL, "0.5", "100", leverage=10, liq="90")
    exchange = FakeExchange(account=account)
    events = Events()
    config = replace(sbx.production_guard_config(gs.ceilings()), stars_path=tmp_path / "stars.db")
    shell = compose_guard(
        config,
        ShellParts(
            journal=gate.journal, dispatcher=exchange, reader=NativeReads(account),  # type: ignore[arg-type]
            clocks=known_clocks(clock), weights=WeightBook(), events=events,
            clock=clock, streams={}, economic_ledger=ledger,
        ),
    )
    original_execute = shell._execute

    def change_before_dispatch(action: object, now: int, budget: int) -> None:
        old = shell.runtime.ceilings
        values = dict(old.values)
        values[CeilingKey.RISK_PER_TRADE] = Decimal("0.00001")
        shell.runtime.ceilings = replace(old, values=values)
        original_execute(action, now, budget)  # type: ignore[arg-type]

    monkeypatch.setattr(shell, "_execute", change_before_dispatch)
    try:
        try:
            protect(gate.journal, GuardProtectSteps(shell))
        except ProtectError:
            pass
        posts = exchange.algo_posts()
        if posts:
            rechecks = [fields for kind, fields in events.rows
                        if kind == "GUARD_TEMP_STOP_RISK_RECHECK"]
            assert rechecks
            assert Decimal(str(rechecks[-1]["known_budget_usd"])) <= Decimal("0.002")
            assert Decimal(posts[-1]["triggerPrice"]) == Decimal(str(rechecks[-1]["price"]))
        assert abs(account.positions[gs.SYMBOL].qty) == Decimal("0.5")
    finally:
        shell.b1.stars().close()
        gate.journal.close()
        ledger.close()


def test_stale_sender_worker_intent_closes_not_sent_and_never_reuses_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    gate = make_gate(tmp_path / "journal")
    clock = FakeClock()
    ledger = Ledger(tmp_path / "sbox.db", clock=clock)
    account = FakeVenue(venue=Venue.BINANCE, balance=Decimal(200))
    account.open(gs.SYMBOL, "0.5", "100", leverage=10, liq="90")
    exchange = FakeExchange(account=account)
    config = replace(sbx.production_guard_config(gs.ceilings()), stars_path=tmp_path / "stars.db")
    weights = WeightBook()
    shell = compose_guard(
        config,
        ShellParts(
            journal=gate.journal, dispatcher=exchange, reader=NativeReads(account),  # type: ignore[arg-type]
            clocks=known_clocks(clock), weights=weights, events=Events(),
            clock=clock, streams={}, economic_ledger=ledger,
        ),
    )
    original_send = exchange.send_protected
    invalidations = 0

    def invalidate_before_consume(
        venue: object, request: object, *, sign_basis_ms: int, permit: object
    ) -> object:
        nonlocal invalidations
        old = shell.runtime.ceilings
        values = dict(old.values)
        values[CeilingKey.RISK_PER_TRADE] = Decimal(
            "0.00001" if invalidations % 2 == 0 else "0.00002"
        )
        shell.runtime.ceilings = replace(old, values=values)
        invalidations += 1
        return original_send(venue, request, sign_basis_ms=sign_basis_ms, permit=permit)  # type: ignore[arg-type]

    monkeypatch.setattr(exchange, "send_protected", invalidate_before_consume)
    try:
        try:
            protect(gate.journal, GuardProtectSteps(shell))
        except ProtectError:
            pass
        assert invalidations > 0
        assert shell.writer.sent  # type: ignore[attr-defined]
        assert not exchange.algo_posts()
        for _action, old_client_id in shell.writer.sent:  # type: ignore[attr-defined]
            old = WriteKey(Venue.BINANCE.value, "USD_M", gs.SYMBOL, old_client_id)
            assert gate.journal.status(old_client_id, BOOT_A).kind is StatusKind.NEVER_SENT
            assert not gate.journal.may_be_live(old)
            assert not gate.journal.outcome_unknown(old)
        with weights._lock:
            assert not weights._pools[Venue.BINANCE].held.get(Lane.BACKSTOP)
            assert not weights._pools[Venue.BINANCE].lanes[Lane.BACKSTOP]
        assert abs(account.positions[gs.SYMBOL].qty) == Decimal("0.5")
    finally:
        shell.b1.stars().close()
        gate.journal.close()
        ledger.close()


def test_identical_reopened_position_cannot_consume_old_intent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    gate = make_gate(tmp_path / "journal")
    clock = FakeClock()
    ledger = Ledger(tmp_path / "sbox.db", clock=clock)
    account = FakeVenue(venue=Venue.BINANCE, balance=Decimal(200))
    account.open(gs.SYMBOL, "0.5", "100", leverage=10, liq="90")
    exchange = FakeExchange(account=account)
    config = replace(sbx.production_guard_config(gs.ceilings()), stars_path=tmp_path / "stars.db")
    shell = compose_guard(
        config,
        ShellParts(
            journal=gate.journal, dispatcher=exchange, reader=NativeReads(account),  # type: ignore[arg-type]
            clocks=known_clocks(clock), weights=WeightBook(), events=Events(),
            clock=clock, streams={}, economic_ledger=ledger,
        ),
    )
    original_send = exchange.send_protected
    changed = False

    def reopen_before_consume(
        venue: object, request: object, *, sign_basis_ms: int, permit: object
    ) -> object:
        nonlocal changed
        if not changed:
            changed = True
            old_position = account.positions.pop(gs.SYMBOL)
            clock.advance(1_000_000)
            assert shell.read_kind(Venue.BINANCE, ReadKind.POSITIONS, shell.now_ns())
            account.positions[gs.SYMBOL] = old_position
            clock.advance(1_000_000)
            assert shell.read_kind(Venue.BINANCE, ReadKind.POSITIONS, shell.now_ns())
        return original_send(venue, request, sign_basis_ms=sign_basis_ms, permit=permit)  # type: ignore[arg-type]

    monkeypatch.setattr(exchange, "send_protected", reopen_before_consume)
    try:
        try:
            protect(gate.journal, GuardProtectSteps(shell))
        except ProtectError:
            pass
        assert changed
        (_action, old_client_id), *_later = shell.writer.sent  # type: ignore[attr-defined]
        assert gate.journal.status(old_client_id, BOOT_A).kind is StatusKind.NEVER_SENT
        assert all(post["clientAlgoId"] != old_client_id for post in exchange.algo_posts())
        assert shell.b1.stars().proof(Venue.BINANCE, gs.SYMBOL).declared is not None
    finally:
        shell.b1.stars().close()
        gate.journal.close()
        ledger.close()
