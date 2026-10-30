"""P5 E12 Guard jobs over SimExchange and the real ExecEngine system path.

PROTECT, BACKSTOP, BREACH_ACTION, ENTRY_GATE_CANCEL, OUTAGE_POLICY (HOLD_PROTECTED: the AI_NONE
scenario keeps protection), LIQ_REDUCE and KILL (from the KillSwitchEngaged outbox event), and
the static boundaries: no trader.risk (M5-81: the AR-P-05-GUARD contract kills it), no margin
verb, no bulk cancel, no dead-man path.
"""

import ast
import asyncio
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import pytest

from tests.unit.execution.e12_support import KEYS, TRADE_ID, E12Rig, filled_rig
from trader.execution.guard import EntryTarget, Guard, GuardJob, GuardJobKind, OutagePolicy
from trader.execution.protection import ProtectionError, ProtectionStatus
from trader.execution.system import SystemStatus
from trader_domain.contract_family import ContractVenue
from trader_domain.exchange_models import AlgoStatus
from trader_domain.exec_ids import DispatchPurpose
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_records import EventKind, KillSwitchEngaged

D = Decimal
STOP = D("81518.60")
SOURCES = Path(__file__).resolve().parents[3] / "src" / "trader" / "execution"


def guard(rig: E12Rig) -> Guard:
    return Guard(clock=rig.clock, desk=rig.desk, writer=rig.engine, keys=rig.keys)


def run(g: Guard) -> tuple[object, ...]:
    return asyncio.run(g.run_due())


def protected(rig: E12Rig) -> Guard:
    g = guard(rig)
    g.enqueue(GuardJob(kind=GuardJobKind.PROTECT, binding=rig.binding, fills=rig.fills))
    (result,) = run(g)
    assert result.status is ProtectionStatus.VERIFIED  # type: ignore[attr-defined]
    return g


def kill(book: RiskBook, *, flatten: bool) -> KillSwitchEngaged:
    return KillSwitchEngaged(
        event_kind=EventKind.KILL_SWITCH_ENGAGED,
        book=book,
        trip_id="trip-e12-1",
        reason_codes=(RiskCode.KILL_SWITCH_ACTIVE,),
        flatten=flatten,
        source="GUARD",
    )


def emg_like(rig: E12Rig, prefix: str) -> list[str | None]:
    return [c for c in rig.executed("submit_order") if c and c.startswith(prefix)]


def test_protect_job_places_and_verifies_the_stop() -> None:
    rig = filled_rig()
    protected(rig)
    assert len(rig.executed("submit_algo")) == 1


def test_backstop_job_closes_after_the_hold_without_progress() -> None:
    rig = filled_rig()
    g = protected(rig)
    below = STOP - D(1)
    g.enqueue(GuardJob(kind=GuardJobKind.BACKSTOP, trade_id=TRADE_ID, mark=below))
    run(g)
    rig.advance_ms(KEYS.breach_hold_s * 1000)
    g.enqueue(GuardJob(kind=GuardJobKind.BACKSTOP, trade_id=TRADE_ID, mark=below))
    (result,) = run(g)
    assert result.status is ProtectionStatus.FLAT  # type: ignore[attr-defined]
    assert len(emg_like(rig, "bkp")) == 1
    assert rig.position().signed_quantity == 0


def test_breach_action_closes_reduce_only() -> None:
    rig = filled_rig()
    g = protected(rig)
    g.enqueue(GuardJob(kind=GuardJobKind.BREACH_ACTION, trade_id=TRADE_ID))
    (result,) = run(g)
    assert result.status is ProtectionStatus.FLAT  # type: ignore[attr-defined]
    assert len(emg_like(rig, "brc")) == 1
    (record,) = [
        r for k, r in rig.sink.journal.records.items() if k.purpose is DispatchPurpose.EMERGENCY
    ]
    assert record.reduce_only is True
    assert record.safety_exit is True


def test_liq_reduce_job_uses_the_configured_fraction() -> None:
    rig = filled_rig()
    g = protected(rig)
    before = rig.position().signed_quantity
    g.enqueue(GuardJob(kind=GuardJobKind.LIQ_REDUCE, trade_id=TRADE_ID))
    run(g)
    assert rig.position().signed_quantity == before - before * KEYS.liq_reduce_fraction
    assert len(emg_like(rig, "lqr")) == 1


def test_outage_policy_holds_a_protected_trade_and_closes_nothing() -> None:
    """The AI_NONE scenario keeps protection: verify only, no close, the stop stays."""
    rig = filled_rig()
    g = protected(rig)
    jobs = g.outage(RiskBook.SIMULATION)
    assert [job.kind for job in jobs] == [GuardJobKind.OUTAGE_POLICY]
    (result,) = run(g)
    assert result.status is ProtectionStatus.VERIFIED  # type: ignore[attr-defined]
    assert rig.executed("submit_order")[1:] == []
    working = [
        row
        for row in rig.venue.cores[rig.binding.trade.key].algos.values()
        if row.status is AlgoStatus.NEW
    ]
    assert len(working) == 1
    assert OutagePolicy.HOLD_PROTECTED.value == "HOLD_PROTECTED"


def test_kill_with_flatten_closes_every_own_trade_of_the_book() -> None:
    rig = filled_rig()
    g = protected(rig)
    jobs = g.kill_command(kill(RiskBook.SIMULATION, flatten=True), ())
    assert [job.kind for job in jobs] == [GuardJobKind.KILL]
    (result,) = run(g)
    assert result.status is ProtectionStatus.FLAT  # type: ignore[attr-defined]
    assert len(emg_like(rig, "kfl")) == 1
    assert rig.position().signed_quantity == 0
    # Leftover stop canceled by its own id.
    assert len(rig.executed("cancel_algo")) == 1


def test_kill_without_flatten_or_of_another_book_closes_nothing() -> None:
    rig = filled_rig()
    g = protected(rig)
    assert g.kill_command(kill(RiskBook.SIMULATION, flatten=False), ()) == ()
    assert g.kill_command(kill(RiskBook.PAPER, flatten=True), ()) == ()
    run(g)
    assert rig.position().signed_quantity != 0


def test_entry_gate_cancel_is_by_own_client_id_and_never_resent() -> None:
    rig = filled_rig()
    g = guard(rig)
    trade = rig.binding.trade
    entry = EntryTarget(
        intent_id=rig.binding.intent_id,
        scope=trade.scope,
        key=trade.key,
        family=trade.family,
        client_id=trade.entry_client_id,
    )
    g.enqueue(GuardJob(kind=GuardJobKind.ENTRY_GATE_CANCEL, entry=entry))
    (first,) = run(g)
    assert first.report is not None  # type: ignore[attr-defined]
    assert first.report.status is SystemStatus.RECORDED  # type: ignore[attr-defined]
    g.enqueue(GuardJob(kind=GuardJobKind.ENTRY_GATE_CANCEL, entry=entry))
    (second,) = run(g)
    assert second.report.status is SystemStatus.DUPLICATE  # type: ignore[attr-defined]
    assert rig.calls("cancel_order") == [trade.entry_client_id]
    kill_jobs = g.kill_command(kill(RiskBook.SIMULATION, flatten=False), (entry,))
    assert [job.kind for job in kill_jobs] == [GuardJobKind.ENTRY_GATE_CANCEL]


def test_foreign_client_ids_are_refused_as_entry_targets() -> None:
    rig = filled_rig()
    trade = rig.binding.trade
    with pytest.raises(ProtectionError):
        EntryTarget(
            intent_id=rig.binding.intent_id,
            scope=trade.scope,
            key=trade.key,
            family=trade.family,
            client_id="web_FOREIGN_0001",
        )


def test_jobs_run_most_protective_first_and_only_when_due() -> None:
    rig = filled_rig()
    g = guard(rig)
    later = GuardJob(
        kind=GuardJobKind.OUTAGE_POLICY,
        trade_id=TRADE_ID,
        due_mono_ns=rig.clock.monotonic_ns() + 10**9,
    )
    g.enqueue(later)
    g.enqueue(GuardJob(kind=GuardJobKind.PROTECT, binding=rig.binding, fills=rig.fills))
    results = run(g)
    assert [r.job.kind for r in results] == [GuardJobKind.PROTECT]  # type: ignore[attr-defined]
    assert g.pending() == (later,)


def test_coinm_protection_is_polled_on_its_own_cadence(monkeypatch: pytest.MonkeyPatch) -> None:
    rig = filled_rig()
    g = guard(rig)
    calls: list[str] = []

    async def verify(trade_id: str) -> ProtectionStatus:
        calls.append(trade_id)
        return ProtectionStatus.VERIFIED

    fake = SimpleNamespace(
        trade=SimpleNamespace(
            trade_id="trd_coinm", scope=SimpleNamespace(segment=ContractVenue.COIN_M)
        ),
        status=ProtectionStatus.VERIFIED,
    )
    monkeypatch.setattr(rig.desk, "covers", lambda: (fake,))
    monkeypatch.setattr(rig.desk, "verify", verify)
    assert asyncio.run(g.poll()) == ("trd_coinm",)
    rig.advance_ms(KEYS.coinm_algo_poll_s * 1000 - 1)
    assert asyncio.run(g.poll()) == ()
    rig.advance_ms(1)
    assert asyncio.run(g.poll()) == ("trd_coinm",)
    assert calls == ["trd_coinm", "trd_coinm"]


def test_guard_composition_refuses_foreign_parts() -> None:
    rig = filled_rig()
    with pytest.raises(ProtectionError):
        Guard(clock=rig.clock, desk=object(), writer=rig.engine, keys=rig.keys)  # type: ignore[arg-type]
    with pytest.raises(ProtectionError):
        GuardJob(kind=GuardJobKind.BACKSTOP, trade_id=TRADE_ID)


def _imports(path: Path) -> set[str]:
    names: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module)
    return names


@pytest.mark.parametrize("name", ["guard.py", "protection.py", "settings_writes.py", "system.py"])
def test_protective_modules_never_import_risk_or_the_engine_composition(name: str) -> None:
    """M5-81 (static form; the import contract AR-P-05-GUARD checks indirect imports)."""
    imported = _imports(SOURCES / name)
    assert not any(module.split(".")[:2] == ["trader", "risk"] for module in imported)
    assert "trader.execution.engine" not in imported
    assert "trader.execution.oms" not in imported


@pytest.mark.parametrize("name", ["guard.py", "protection.py", "settings_writes.py"])
def test_no_bulk_cancel_dead_man_or_margin_add_path(name: str) -> None:
    text = (SOURCES / name).read_text(encoding="utf-8")
    tree = ast.parse(text)
    docstrings = {
        id(node.value)
        for node in ast.walk(tree)
        if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant)
    }
    literals = {
        node.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant)
        and isinstance(node.value, str)
        and id(node) not in docstrings
    }
    called = {
        node.func.attr if isinstance(node.func, ast.Attribute) else getattr(node.func, "id", "")
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
    }
    for forbidden in ("allOpenOrders", "countdownCancelAll", "positionMargin", "isAutoAddMargin"):
        assert not any(forbidden in literal for literal in literals)
    assert not called & {"set_margin_type", "set_leverage", "deadman", "countdown"}
