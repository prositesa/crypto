"""Emergency protection rechecks approved inputs after signed reads and durable CAS."""

import json
from dataclasses import replace
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from typing import TYPE_CHECKING, cast
from urllib.parse import parse_qsl

import pytest

from tests.safebox import guard_support as gs
from tests.safebox.gate.fakes import BOOT_A, Events, FakeClock, known_clocks, make_gate
from tests.safebox.guard.fakes import FakeExchange, FakeVenue
from tests.safebox.guard.test_lost_primary_cold_production import NativeReads
from trader_safebox import sbx
from trader_safebox.gate.journal import StatusKind, WriteKey
from trader_safebox.gate.server import Delivered, ProtectError, protect
from trader_safebox.gate.weight import WeightBook
from trader_safebox.guard.accounting import Leg, w_exact_legs
from trader_safebox.guard.rules import Lane
from trader_safebox.guard.shell import GuardProtectSteps, ShellParts, compose_guard
from trader_safebox.guard.view import ReadKind
from trader_safebox.ledger import Ledger
from trader_safebox.wire import CeilingKey, Ladder, Venue

if TYPE_CHECKING:
    from trader_safebox.guard.backstops import SqliteStars


@pytest.mark.parametrize("change_during_cas", [False, True])
def test_recheck_uses_current_ceiling_and_blocks_stale_cas(  # noqa: PLR0915 -- Keep the measured lifecycle in one operation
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
            journal=gate.journal,
            dispatcher=exchange,
            reader=reader,  # type: ignore[arg-type]
            clocks=known_clocks(clock),
            weights=WeightBook(),
            events=events,
            clock=clock,
            streams={},
            economic_ledger=ledger,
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
    writes = 0
    if change_during_cas:
        stars = shell.b1.stars()
        original_change = stars.change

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
            try:  # noqa: SIM105 -- Keep the measured HOLD path explicit
                protect(gate.journal, GuardProtectSteps(shell))
            except ProtectError:
                pass  # an unfinished recheck may leave HOLD instead of signing
            assert writes >= 2
            posts = exchange.algo_posts()
            if posts:
                rechecks = [
                    fields for kind, fields in events.rows if kind == "GUARD_TEMP_STOP_RISK_RECHECK"
                ]
                assert Decimal(str(rechecks[-1]["known_budget_usd"])) <= Decimal("0.002")
                assert Decimal(posts[-1]["triggerPrice"]) == Decimal(str(rechecks[-1]["price"]))
                assert Decimal(posts[-1]["triggerPrice"]) < Decimal(98)
        else:
            protect(gate.journal, GuardProtectSteps(shell))
            rechecks = [
                fields for kind, fields in events.rows if kind == "GUARD_TEMP_STOP_RISK_RECHECK"
            ]
            assert rechecks
            assert Decimal(str(rechecks[-1]["known_budget_usd"])) <= Decimal("0.002")
    finally:
        cast("SqliteStars", shell.b1.stars()).close()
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
            journal=gate.journal,
            dispatcher=exchange,
            reader=NativeReads(account),  # type: ignore[arg-type]
            clocks=known_clocks(clock),
            weights=WeightBook(),
            events=events,
            clock=clock,
            streams={},
            economic_ledger=ledger,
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
        try:  # noqa: SIM105 -- Keep the measured HOLD path explicit
            protect(gate.journal, GuardProtectSteps(shell))
        except ProtectError:
            pass
        posts = exchange.algo_posts()
        if posts:
            rechecks = [
                fields for kind, fields in events.rows if kind == "GUARD_TEMP_STOP_RISK_RECHECK"
            ]
            assert rechecks
            assert Decimal(str(rechecks[-1]["known_budget_usd"])) <= Decimal("0.002")
            assert Decimal(posts[-1]["triggerPrice"]) == Decimal(str(rechecks[-1]["price"]))
        assert abs(account.positions[gs.SYMBOL].qty) == Decimal("0.5")
    finally:
        cast("SqliteStars", shell.b1.stars()).close()
        gate.journal.close()
        ledger.close()


def test_stale_sender_worker_intent_closes_not_sent_and_never_reuses_it(  # noqa: PLR0915 -- Keep the measured lifecycle in one operation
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
    events = Events()
    shell = compose_guard(
        config,
        ShellParts(
            journal=gate.journal,
            dispatcher=exchange,
            reader=NativeReads(account),  # type: ignore[arg-type]
            clocks=known_clocks(clock),
            weights=weights,
            events=events,
            clock=clock,
            streams={},
            economic_ledger=ledger,
        ),
    )
    original_send = exchange.send_protected
    invalidations = 0
    attempts: list[tuple[str, Fraction, Fraction, Fraction]] = []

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
        params = dict(parse_qsl(request.query + "&" + request.body.decode()))  # type: ignore[attr-defined]
        item = shell.runtime.venues[Venue.BINANCE]
        position = item.positions[gs.SYMBOL]
        terms = item.protection_terms[gs.SYMBOL]
        assert position.mark == Decimal(100)
        assert position.entry == Decimal(100)
        # On this long fixture's loss-side grid, the tick immediately below entry minimizes W.
        best_price = position.entry - terms.tick
        leg = Leg(
            price=position.entry, size=position.qty * terms.quantity_multiplier, contract_size=None
        )
        fee = shell.runtime.ceilings.f_v[Venue.BINANCE]
        slip = shell.runtime.ceilings.slippage_allowance
        assert position.entry % terms.tick == 0
        assert fee + slip < 1
        risk = w_exact_legs((leg,), stop=Decimal(params["triggerPrice"]), f_v=fee, a=slip)
        best = w_exact_legs((leg,), stop=best_price, f_v=fee, a=slip)
        assert not shell.runtime.canary.active
        budget = Fraction(item.equity_basis() - item.flows.held_usd) * min(
            Fraction(values[CeilingKey.RISK_PER_TRADE]),
            Fraction(shell.runtime.steps.step(Venue.BINANCE, Ladder.RISK_PER_TRADE)),
        )
        attempts.append((params["clientAlgoId"], risk, best, budget))
        return original_send(venue, request, sign_basis_ms=sign_basis_ms, permit=permit)  # type: ignore[arg-type]

    monkeypatch.setattr(exchange, "send_protected", invalidate_before_consume)
    try:
        try:  # noqa: SIM105 -- Keep the measured HOLD path explicit
            protect(gate.journal, GuardProtectSteps(shell))
        except ProtectError:
            pass
        assert invalidations == len(attempts) > 0
        first_id, first_risk, first_best, first_budget = attempts[0]
        assert first_risk > first_budget
        assert first_risk > first_best
        assert gate.journal.status(first_id, BOOT_A).kind is StatusKind.NEVER_SENT
        assert len({client_id for client_id, _, _, _ in attempts}) == len(attempts)
        sent = {post["clientAlgoId"] for post in exchange.algo_posts()}
        assert first_id not in sent
        for client_id, risk, best, budget in attempts:
            key = WriteKey(Venue.BINANCE.value, "USD_M", gs.SYMBOL, client_id)
            assert not gate.journal.outcome_unknown(key)
            if client_id in sent:
                assert gate.journal.status(client_id, BOOT_A).kind is StatusKind.SENT
                assert risk <= budget or (best > budget and risk <= best)
            else:
                assert gate.journal.status(client_id, BOOT_A).kind is StatusKind.NEVER_SENT
                assert not gate.journal.may_be_live(key)
        risk_records = [
            fields
            for kind, fields in events.rows
            if kind in {"GUARD_TEMP_STOP_RISK", "GUARD_TEMP_STOP_RISK_RECHECK"}
        ]
        assert risk_records
        assert all(row["within_known_budget"] == "UNKNOWN" for row in risk_records)
        with weights._lock:
            assert not weights._pools[Venue.BINANCE].held.get(Lane.BACKSTOP)
        assert abs(account.positions[gs.SYMBOL].qty) == Decimal("0.5")
    finally:
        cast("SqliteStars", shell.b1.stars()).close()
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
            journal=gate.journal,
            dispatcher=exchange,
            reader=NativeReads(account),  # type: ignore[arg-type]
            clocks=known_clocks(clock),
            weights=WeightBook(),
            events=Events(),
            clock=clock,
            streams={},
            economic_ledger=ledger,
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
        try:  # noqa: SIM105 -- Keep the measured HOLD path explicit
            protect(gate.journal, GuardProtectSteps(shell))
        except ProtectError:
            pass
        assert changed
        (_action, old_client_id), *_later = shell.writer.sent  # type: ignore[attr-defined]
        assert gate.journal.status(old_client_id, BOOT_A).kind is StatusKind.NEVER_SENT
        assert all(post["clientAlgoId"] != old_client_id for post in exchange.algo_posts())
        assert shell.b1.stars().proof(Venue.BINANCE, gs.SYMBOL).declared is not None
    finally:
        cast("SqliteStars", shell.b1.stars()).close()
        gate.journal.close()
        ledger.close()


@pytest.mark.parametrize("change_mark", [False, True], ids=["same-facts", "valid-mark-move"])
def test_fresh_signed_read_keeps_still_valid_original_stop_intent(  # noqa: PLR0915 -- Keep the measured lifecycle in one operation
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, change_mark: bool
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
            journal=gate.journal,
            dispatcher=exchange,
            reader=reader,  # type: ignore[arg-type]
            clocks=known_clocks(clock),
            weights=WeightBook(),
            events=events,
            clock=clock,
            streams={},
            economic_ledger=ledger,
        ),
    )
    original_read = reader.read
    original_send = exchange.send_protected
    refresh = False
    attempted: list[dict[str, str]] = []

    def read_with_mark(venue: Venue, request: object, *, sign_basis_ms: int) -> object:
        result = original_read(venue, request, sign_basis_ms=sign_basis_ms)
        if refresh and change_mark and getattr(request, "path", "") == "/fapi/v3/positionRisk":
            assert isinstance(result, Delivered)
            rows = json.loads(result.body)
            rows[0]["markPrice"] = "100.1"
            return replace(result, body=json.dumps(rows).encode())
        return result

    def refresh_before_consume(
        venue: object, request: object, *, sign_basis_ms: int, permit: object
    ) -> object:
        nonlocal refresh
        if not attempted:
            params = dict(parse_qsl(request.query + "&" + request.body.decode()))  # type: ignore[attr-defined]
            attempted.append(params)
            stop = Decimal(params["triggerPrice"])
            item = shell.runtime.venues[Venue.BINANCE]
            position = item.positions[gs.SYMBOL]
            terms = item.protection_terms[gs.SYMBOL]
            risk = w_exact_legs(
                (
                    Leg(
                        price=position.entry,
                        size=position.qty * terms.quantity_multiplier,
                        contract_size=None,
                    ),
                ),
                stop=stop,
                f_v=shell.runtime.ceilings.f_v[Venue.BINANCE],
                a=shell.runtime.ceilings.slippage_allowance,
            )
            records = [row for kind, row in events.rows if kind == "GUARD_TEMP_STOP_RISK"]
            assert risk <= Fraction(str(records[-1]["known_budget_usd"]))
            assert params["side"] == "SELL"
            assert params["closePosition"] == "true"
            assert stop < Decimal("100.1" if change_mark else "100")
            refresh = True
            if change_mark:
                exchange.mark = Decimal("100.1")
            clock.advance(1_000_000)
            assert shell.read_kind(Venue.BINANCE, ReadKind.POSITIONS, shell.now_ns())
        return original_send(venue, request, sign_basis_ms=sign_basis_ms, permit=permit)  # type: ignore[arg-type]

    monkeypatch.setattr(reader, "read", read_with_mark)
    monkeypatch.setattr(exchange, "send_protected", refresh_before_consume)
    try:
        try:  # noqa: SIM105 -- Keep the measured HOLD path explicit
            protect(gate.journal, GuardProtectSteps(shell))
        except ProtectError:
            pass
        assert len(attempted) == 1
        client_id = attempted[0]["clientAlgoId"]
        assert gate.journal.status(client_id, BOOT_A).kind is StatusKind.SENT
        assert any(post["clientAlgoId"] == client_id for post in exchange.algo_posts())
    finally:
        cast("SqliteStars", shell.b1.stars()).close()
        gate.journal.close()
        ledger.close()
