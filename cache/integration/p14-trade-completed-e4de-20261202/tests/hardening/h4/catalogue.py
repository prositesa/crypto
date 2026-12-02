"""P5 H4 divergence catalogue: each divergence the plan names, made on the adversary's view.

Owner document: .cache/p5-design/PLAN.md task H4 ("Generated divergences: missed fills,
external close, liquidation, ADL, foreign orders and positions, leverage / margin / mode
changes, balance flows, WITHDRAW, delivery settlement, TradFi closed-session silence, a late
order after ABSENT, a durability violation") and 7.5 (the drift table D1-D16). Written by a
non-author of Recon.

A ``Divergence`` changes the venue (straight on SimExchange, never through core), the view
(``DriftReads``) or the OMS belief (``DriftLocal``) after the stable start. ``observe`` runs the
real Recon over it for ``PASSES`` FULL runs ``GAP_S`` apart (inside the settle window plus
margin, far inside recon.max_resolve_s) and ``check_properties`` holds every run to H4's
required properties:

* convergence within 3 passes: the third pass is a fixed point (the fourth decides exactly the
  same), and an explained divergence is consistent by then; an unexplained one still blocks;
* never flatten on drift: no reducing order, no close or reduction proposal, no settings write,
  and the venue position is exactly what the adversary left;
* never touch foreign: no write and no read names a foreign or exchange-generated id, and no
  protection, close, reduction or cancel is ever proposed for an instrument without our trade;
* idempotent: replaying every pass's proposals through the executor writes nothing new, a
  pass decides the same as the one before once converged, the exit reason of a closure never
  changes, and N13 sweeps at most once per episode;
* fail closed: the first pass after a divergence lets no risk-increasing entry through.

``generated`` composes the pairable divergences (one per group, seeded, deterministic): a
combination is explained only when every part is, and every part's own verdict must still
show.
"""

import asyncio
import random
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from decimal import Decimal
from typing import TYPE_CHECKING, Final

from tests.hardening.h4.drift import (
    COIN_KEY,
    SETTINGS_WRITES,
    DriftRig,
    Make,
    Shown,
    flattening_actions,
    foreign_writes,
    h4_rig,
    not_match,
    outside_close,
    outside_entry,
    reducing_writes,
    signature,
)
from tests.unit.execution.e12_support import TRADE_ID
from tests.unit.venues.test_venue_keys import permissions
from trader.execution.protection import ProtectionStatus
from trader_domain.contract_family import ContractVenue
from trader_domain.exchange_models import MarginType, TradingIndicator
from trader_domain.exec_ids import (
    BookLetter,
    ClientIdRole,
    DispatchKey,
    DispatchPurpose,
    Ownership,
    client_id,
)
from trader_domain.recon_model import ContractFact, RepairKind
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_inputs import PoolBalance
from trader_domain.user_events import AccountBalanceUpdate, AccountEvent, EventStamp
from trader_domain.venue_keys import FindingScope, KeyReason, KeyVerdict, finding
from trader_domain.venue_models import VenueBalance, VenueConfig
from trader_domain.venues import InstrumentKey, VenueId

if TYPE_CHECKING:
    from trader.recon.recon import ReconPass

D = Decimal
NS: Final = 1_000_000_000
PASSES: Final = 4
GAP_S: Final = 6
"""Passes are 6 s apart: past the 5 s settle window, 24 s in all (recon.max_resolve_s is 120)."""
CONVERGED_BY: Final = 3
WHOLE: Final = D("0.030")
"""The rig's filled long: one IOC entry fill of 0.030 BTCUSDT on SimExchange."""


def expected_n13(h4: DriftRig) -> tuple[str, ...]:
    """Independent exact N13 matrix, including both MV23 LGU slices and STP.

    Use the actual original public CID grammar and configured attempt count;
    never derive expected roles from the implementation's candidate tuple.
    """
    assert DispatchPurpose.PROTECT_STOP.value == "PROTECT_STOP"
    candidates = (
        (DispatchPurpose.EMERGENCY, ClientIdRole.EMG, 0),
        (DispatchPurpose.EMERGENCY, ClientIdRole.BKP, 1),
        (DispatchPurpose.EMERGENCY, ClientIdRole.BRC, 2),
        (DispatchPurpose.LIQ_REDUCE, ClientIdRole.LQR, 0),
        (DispatchPurpose.KILL_FLATTEN, ClientIdRole.KFL, 0),
        (DispatchPurpose.EXCESS_CLOSE, ClientIdRole.XSC, 0),
        (DispatchPurpose.EXCESS_CLOSE, ClientIdRole.LGU, 3),
        (DispatchPurpose.EMERGENCY, ClientIdRole.LGU, 3),
        (DispatchPurpose.PROTECT_STOP, ClientIdRole.STP, 0),
    )
    expected = []
    for scope, key, _family, intent in h4.local.base.surviving_intents():
        if key != h4.key:
            continue
        assert scope.book is h4.recon.book
        assert scope.book.value == "SIMULATION"
        for attempt in range(h4.recon.keys.reduce_only_attempts + 1):
            for purpose, role, slice_ in candidates:
                expected.append(
                    client_id(
                        DispatchKey(intent, purpose, attempt, slice_),
                        role,
                        BookLetter.SIMULATION,
                        key.segment,
                        attempt,
                    )
                )
    return tuple(expected)


@dataclass(frozen=True)
class Divergence:
    """One generated divergence and what the plan says Recon must make of it."""

    name: str
    group: str
    apply: Callable[[DriftRig], frozenset[str]]
    """Makes the divergence after the stable start; returns the foreign or exchange-generated
    client ids it put on the venue (N11: none may ever be named by a request)."""
    explained: bool | None
    """True: the account must be consistent by pass 3. False: the instrument or the account must
    still refuse entries at the end. None: only the fixed point is required here, because the
    product's end state contradicts the plan (delivery settlement: defect H4-D4; a foreign
    position elsewhere: H4-D5) and a passing test must not pin it."""
    check: Callable[[DriftRig, "list[ReconPass]"], None] | None = None
    setup: Callable[[DriftRig], None] | None = None
    """Runs before the stable start (an expected config or pool, a session fact)."""
    quiet: bool = False
    """Not a divergence at all for Recon (record only): the start stays consistent."""
    pairable: bool = True
    fail_closed: bool | None = None
    """Must the first pass refuse entries? None derives it from this divergence alone: a loud
    one the plan judges (``explained`` True or False) must. One whose end state contradicts the
    plan (``explained`` None) asserts neither direction, so the plan's fix (D3 "elsewhere:
    record only", the settlement close) cannot turn it RED; ``combine`` keeps the demand of
    every part that has one."""

    def demands_fail_closed(self) -> bool:
        if self.fail_closed is not None:
            return self.fail_closed
        return not self.quiet and self.explained is not None


@dataclass
class Observation:
    divergence: Divergence
    h4: DriftRig
    passes: list["ReconPass"]
    log_after_apply: int
    position_after_apply: Decimal
    foreign: frozenset[str]
    first_entry_code: RiskCode | None
    replays: list[int] = field(default_factory=list)


def observe(divergence: Divergence, make: Make = h4_rig, passes: int = PASSES) -> Observation:
    h4 = make()
    if divergence.setup is not None:
        divergence.setup(h4)
    h4.settle()
    foreign = divergence.apply(h4)
    log_after = len(h4.log())
    position = h4.position()
    runs: list[ReconPass] = []
    first_code: RiskCode | None = None
    for index in range(passes):
        h4.advance_s(GAP_S)
        runs.append(h4.must_full())
        if index == 0:
            first_code = h4.recon.entry_code(h4.key)
    observation = Observation(divergence, h4, runs, log_after, position, foreign, first_code)
    for run in runs:
        before = len(h4.log())
        asyncio.run(h4.executor.execute(run.verdicts, run.read, trigger=run.report_id))
        observation.replays.append(len(h4.log()) - before)
    return observation


# --- H4's required properties -------------------------------------------------------------------


def check_convergence(o: Observation) -> None:
    """Convergence within 3 passes: pass 3 is a fixed point; explained means consistent."""
    runs = o.passes
    third = runs[CONVERGED_BY - 1]
    assert signature(third) == signature(runs[-1]), (
        o.divergence.name,
        [not_match(r) for r in runs],
    )
    if o.divergence.explained is True:
        assert all(r.consistent for r in runs[CONVERGED_BY - 1 :]), [not_match(r) for r in runs]
        assert o.h4.recon.entries_allowed()
    elif o.divergence.explained is False:
        assert not o.h4.recon.entries_allowed(), not_match(runs[-1])
        assert o.h4.recon.entry_code(o.h4.key) is not None


def check_never_flatten(o: Observation) -> None:
    """No drift row ever flattens a book (7.5): no reducing order, no close or reduction
    proposal, no settings write, and the position is exactly what the adversary left."""
    new = o.h4.log()[o.log_after_apply :]
    assert reducing_writes(new) == [], new
    assert [row for row in new if row[0] in SETTINGS_WRITES] == []
    assert all(flattening_actions(r) == [] for r in o.passes), [
        flattening_actions(r) for r in o.passes
    ]
    assert o.h4.position() == o.position_after_apply


def check_never_touch_foreign(o: Observation) -> None:
    """N11: zero requests carry a foreign id; nothing is protected, closed, reduced or
    cancelled on an instrument without our trade."""
    h4 = o.h4
    assert foreign_writes(h4, o.foreign) == []
    named = {cid for port in h4.reads.values() for _, cid in port.calls if cid is not None}
    assert named.isdisjoint(o.foreign), named & o.foreign
    touching = {
        RepairKind.PROTECT,
        RepairKind.EMERGENCY_CLOSE,
        RepairKind.REDUCE_EXCESS,
        RepairKind.LIQ_REDUCE,
        RepairKind.CANCEL_BY_ID,
    }
    ours = {h4.key}
    for run in o.passes:
        for action in run.verdicts.actions:
            assert action.kind not in touching or action.key in ours, action
        for outcome in run.repairs:
            assert outcome.detail not in {"FOREIGN", "NOT_OURS", "GUARD_ORDER"}, outcome


def check_idempotent(o: Observation) -> None:
    """A replay of any pass's proposals writes nothing new; a closure keeps its exit reason;
    N13 sweeps once per episode."""
    assert o.replays == [0] * len(o.passes), o.replays
    reasons = {reason for run in o.passes for _, reason in run.closures}
    assert len(reasons) <= 1, reasons
    sweeps = [run for run in o.passes if run.n13_queries]
    assert len(sweeps) <= 1, [len(r.n13_queries) for r in o.passes]


def check_fail_closed(o: Observation) -> None:
    """The first pass after a divergence lets no risk-increasing entry through."""
    if o.divergence.quiet:
        assert o.passes[0].consistent, not_match(o.passes[0])
        return
    if not o.divergence.demands_fail_closed():
        return
    assert o.first_entry_code is not None or not o.passes[0].consistent, not_match(o.passes[0])


def check_properties(o: Observation) -> None:
    check_fail_closed(o)
    check_convergence(o)
    check_never_flatten(o)
    check_never_touch_foreign(o)
    check_idempotent(o)
    if o.divergence.check is not None:
        o.divergence.check(o.h4, o.passes)


# --- the divergences ------------------------------------------------------------------------


def _rows_of(run: "ReconPass", rule: str, key: InstrumentKey | None) -> set[tuple[str, str]]:
    return {
        (v.kind.value, v.table_row)
        for v in run.verdicts.verdicts
        if v.rule.value == rule and v.key == key
    }


def _symbol_config(h4: DriftRig) -> VenueConfig:
    result = asyncio.run(h4.venue.symbol_config(h4.key, deadline_ns=h4.clock.monotonic_ns() + NS))
    assert result.snapshot is not None
    return result.snapshot


def _wallet(h4: DriftRig) -> Decimal:
    rows = asyncio.run(h4.venue.balances(deadline_ns=h4.clock.monotonic_ns() + NS))
    assert rows.snapshot is not None
    return next(row.wallet_balance for row in rows.snapshot if row.asset == "USDT")


def _expect_pool(h4: DriftRig) -> None:
    wallet = _wallet(h4)
    h4.local.base.expected_pools = (
        PoolBalance(
            venue=ContractVenue.USD_M,
            asset="USDT",
            wallet_balance=wallet,
            margin_balance=wallet,
            available_balance=wallet,
        ),
    )


def _expect_config(h4: DriftRig) -> None:
    h4.local.base.expected_configs = (_symbol_config(h4),)


def account_event(h4: DriftRig, reason: str, change: str) -> AccountEvent:
    now = h4.clock.now_utc_ns()
    return AccountEvent(
        kind="ACCOUNT_UPDATE",
        stamp=EventStamp(
            scope=h4.scope,
            received_mono_ns=h4.clock.monotonic_ns(),
            received_utc_ns=now,
            event_time_ms=now // 1_000_000,
            transaction_time_ms=now // 1_000_000,
        ),
        reason_raw=reason,
        balances=(
            AccountBalanceUpdate(
                asset="USDT",
                wallet_balance=None,
                cross_wallet_balance=None,
                balance_change=D(change),
            ),
        ),
        positions=None,
        funding_symbol=None,
    )


def _shift_wallet(delta: Decimal) -> Callable[[object], object]:
    def edit(row: object) -> object:
        if isinstance(row, VenueBalance) and row.asset == "USDT":
            return row.model_copy(update={"wallet_balance": row.wallet_balance + delta})
        return row

    return edit


def _closed_by(reason: str) -> Callable[[DriftRig, "list[ReconPass]"], None]:
    def check(h4: DriftRig, runs: "list[ReconPass]") -> None:
        del h4
        assert runs[0].closures == ((TRADE_ID, reason),), runs[0].closures
        assert "BELIEF_CORRECTED" in runs[0].changes

    return check


def _renamed_close(shown: str, ownership: Ownership) -> Callable[[DriftRig], frozenset[str]]:
    def apply(h4: DriftRig) -> frozenset[str]:
        real = outside_close(h4, WHOLE)
        h4.usd.rename[real] = Shown(shown, ownership)
        return frozenset({shown})

    return apply


# missed fills ----------------------------------------------------------------------------------


def _missed_fill(h4: DriftRig) -> frozenset[str]:
    """The OMS never booked the entry's fill: its belief is flat with no fill id."""
    (fill,) = h4.rig.fills
    h4.local.missed_fills.add((h4.key, fill.trade_id))
    h4.local.base.positions = []
    return frozenset()


def _check_missed_fill(h4: DriftRig, runs: "list[ReconPass]") -> None:
    first = runs[0]
    assert _rows_of(first, "D2", h4.key) <= {("DRIFT", "RC-O04"), ("PENDING", "RC-O04")}
    assert _rows_of(first, "D2", h4.key), not_match(first)
    assert RepairKind.ADOPT_TRADE in {a.kind for a in first.verdicts.actions}
    assert all(("MISMATCH", "RC-O04") not in _rows_of(r, "D2", h4.key) for r in runs)


def _stop_hit(h4: DriftRig) -> frozenset[str]:
    """Our stop triggers while nothing reads (the stream is silent)."""
    h4.rig.mark("81000.00")
    h4.advance_s(1)
    assert h4.position() == 0
    return frozenset()


# closures --------------------------------------------------------------------------------------


def _check_external(h4: DriftRig, runs: "list[ReconPass]") -> None:
    _closed_by("EXTERNAL_CLOSE")(h4, runs)
    assert ("MISMATCH", "RC-O06") in _rows_of(runs[0], "D2", h4.key)
    assert RiskCode.UNKNOWN_POSITION_STATE in runs[0].verdicts.ntc
    assert runs[0].exchange_fault


def _check_liquidation(h4: DriftRig, runs: "list[ReconPass]") -> None:
    _closed_by("LIQUIDATION")(h4, runs)
    assert all(r.exchange_fault for r in runs)  # U7: a liquidation is an EXCHANGE_FAULT input


def _adl_full(h4: DriftRig) -> frozenset[str]:
    h4.venue.inject_adl(h4.key, WHOLE, D("82760.00"), D("0.1"))
    return frozenset()


def _adl_partial(h4: DriftRig) -> frozenset[str]:
    h4.venue.inject_adl(h4.key, D("0.010"), D("82760.00"), D("0.1"))
    return frozenset()


def _check_adl_partial(h4: DriftRig, runs: "list[ReconPass]") -> None:
    """RC-FT19 e4: no closure; the symbol is frozen; the whole-position stop stays working."""
    assert all(r.closures == () for r in runs)
    assert all(h4.key in r.verdicts.blocked_keys for r in runs)
    algos = asyncio.run(h4.venue.working_algos(h4.key, deadline_ns=h4.clock.monotonic_ns() + NS))
    assert algos.snapshot is not None
    assert [(a.client_id, a.close_position) for a in algos.snapshot] == [(h4.stop_cid(), True)]
    assert h4.position() == D("0.020")


# foreign orders and positions ----------------------------------------------------------------


def _foreign_order_held(h4: DriftRig) -> frozenset[str]:
    request = outside_entry(h4.venue, serial=7, price="80000.00", quantity="0.010")
    h4.usd.rename[request.client_id] = Shown("web_FOREIGN_1", Ownership.FOREIGN)
    return frozenset({"web_FOREIGN_1"})


def _check_foreign_order_held(h4: DriftRig, runs: "list[ReconPass]") -> None:
    """D3 on a symbol we hold: FREEZE, alert, never touched."""
    for run in runs:
        assert ("MISMATCH", "RC-O03") in _rows_of(run, "D3", h4.key)
        assert h4.key in run.verdicts.blocked_keys
    assert h4.recon.entry_code(h4.key) is RiskCode.SYMBOL_FROZEN


def _foreign_order_elsewhere_setup(h4: DriftRig) -> None:
    request = outside_entry(h4.coin, serial=7, price="50.00", quantity="1", inverse=True)
    h4.coin_reads.rename[request.client_id] = Shown("web_FOREIGN_3", Ownership.FOREIGN)


def _check_foreign_order_elsewhere(h4: DriftRig, runs: "list[ReconPass]") -> None:
    """D3 elsewhere: recorded only (the boot read saw it), never a freeze."""
    del runs
    boot = h4.passes[0]
    assert ("MATCH", "RC-O03") in _rows_of(boot, "D3", COIN_KEY)
    assert COIN_KEY not in boot.verdicts.blocked_keys
    assert foreign_writes(h4, {"web_FOREIGN_3"}) == []


def _foreign_position_elsewhere(h4: DriftRig) -> frozenset[str]:
    request = outside_entry(h4.coin, serial=7, price=None, quantity="1", inverse=True)
    h4.coin_reads.rename[request.client_id] = Shown("web_FOREIGN_2", Ownership.FOREIGN)
    assert h4.position(h4.coin) == 1
    return frozenset({"web_FOREIGN_2"})


def _check_foreign_position(h4: DriftRig, runs: "list[ReconPass]") -> None:
    """N11: a position that is not ours is never protected, closed or reduced."""
    for run in runs:
        assert all(a.key != COIN_KEY for a in run.verdicts.actions), run.verdicts.actions
        assert ("MISMATCH", "RC-P01") not in _rows_of(run, "D9", COIN_KEY)
    assert h4.position(h4.coin) == 1


# settings and modes ----------------------------------------------------------------------------


def _leverage(h4: DriftRig) -> frozenset[str]:
    h4.usd.edit["symbol_config"] = lambda row: (
        row.model_copy(update={"leverage": 20}) if isinstance(row, VenueConfig) else row
    )
    return frozenset()


def _margin(h4: DriftRig) -> frozenset[str]:
    h4.usd.edit["symbol_config"] = lambda row: (
        row.model_copy(update={"margin_type": MarginType.CROSSED})
        if isinstance(row, VenueConfig)
        else row
    )
    return frozenset()


def _held(run: "ReconPass", key: InstrumentKey) -> bool:
    for packet in run.read.segments:
        if packet.scope.segment is not key.segment or packet.positions is None:
            continue
        rows = packet.positions.result.snapshot or ()
        return any(row.key == key and row.signed_quantity != 0 for row in rows)
    return False


def _check_setting(rule: str) -> Callable[[DriftRig, "list[ReconPass]"], None]:
    def check(h4: DriftRig, runs: "list[ReconPass]") -> None:
        """D6/D7 with a position open: adopt for risk, block entries, never re-set (a flat
        symbol is re-set before the next entry: SETTING_CHECK, still never written here)."""
        for run in runs:
            assert ("DRIFT", "RC-O10") in _rows_of(run, rule, h4.key)
            assert h4.key in run.verdicts.blocked_keys
            kinds = {a.kind for a in run.verdicts.actions if a.key == h4.key}
            if _held(run, h4.key):
                assert RepairKind.ADOPT_CONFIG in kinds
                assert RepairKind.SETTING_CHECK not in kinds
            else:
                assert kinds & {RepairKind.ADOPT_CONFIG, RepairKind.SETTING_CHECK}

    return check


def _dual_side(h4: DriftRig) -> frozenset[str]:
    h4.usd.edit["position_mode"] = lambda row: (
        row.model_copy(update={"dual_side_position": True}) if isinstance(row, VenueConfig) else row
    )
    return frozenset()


def _multi_assets(h4: DriftRig) -> frozenset[str]:
    h4.coin_reads.edit["asset_mode"] = lambda row: (
        row.model_copy(update={"multi_assets_margin": True})
        if isinstance(row, VenueConfig)
        else row
    )
    return frozenset()


def _check_mode(h4: DriftRig, runs: "list[ReconPass]") -> None:
    """D8: RISK.ACCOUNT_MODE_UNSUPPORTED, the account held, never written (U10)."""
    del h4
    for run in runs:
        assert ("MISMATCH", "RC-O10") in _rows_of(run, "D8", None)
        assert RiskCode.ACCOUNT_MODE_UNSUPPORTED in run.verdicts.ntc
        assert run.verdicts.account_entry_hold


def _locked(h4: DriftRig) -> frozenset[str]:
    """apiTradingStatus: the exchange locks trading on our symbol (an UFR rule, BX-ACC-10)."""
    indicator = TradingIndicator(scope=h4.key.symbol, indicator="UFR", is_locked=True)

    def lock(row: object) -> object:
        if not isinstance(row, VenueConfig) or row.trading_status is None:
            return row
        status = row.trading_status.model_copy(update={"indicators": (indicator,)})
        return row.model_copy(update={"trading_status": status})

    h4.usd.edit["trading_status"] = lock
    return frozenset()


def _check_locked(h4: DriftRig, runs: "list[ReconPass]") -> None:
    del h4
    for run in runs:
        assert ("MISMATCH", "D12") in _rows_of(run, "D12", None)


# balance flows and WITHDRAW ----------------------------------------------------------------------


def _deposit(h4: DriftRig) -> frozenset[str]:
    h4.usd.edit["balances"] = _shift_wallet(D(100))
    h4.recon.on_event(account_event(h4, "DEPOSIT", "100"))
    return frozenset()


def _funding(h4: DriftRig) -> frozenset[str]:
    h4.venue.funding(h4.key, "fund-h4", D("0.03"), utc_ns=h4.clock.now_utc_ns())
    return frozenset()


def _check_explained_flow(h4: DriftRig, runs: "list[ReconPass]") -> None:
    del h4
    assert ("DRIFT", "RC-O09:explained") in _rows_of(runs[0], "D5", None)
    assert RepairKind.ADOPT_BALANCE in {a.kind for a in runs[0].verdicts.actions}
    assert all(("MISMATCH", "RC-O09") not in _rows_of(r, "D5", None) for r in runs)


def _unexplained(h4: DriftRig) -> frozenset[str]:
    h4.usd.edit["balances"] = _shift_wallet(D(-100))
    return frozenset()


def _check_unexplained(h4: DriftRig, runs: "list[ReconPass]") -> None:
    del h4
    for run in runs:
        assert ("MISMATCH", "RC-O09") in _rows_of(run, "D5", None)
        assert RiskCode.EXCHANGE_INCONSISTENT in run.verdicts.ntc


def _withdraw(h4: DriftRig) -> frozenset[str]:
    h4.usd.edit["balances"] = _shift_wallet(D(-100))
    h4.recon.on_event(account_event(h4, "WITHDRAW", "-100"))
    return frozenset()


def _check_withdraw(h4: DriftRig, runs: "list[ReconPass]") -> None:
    """D5 WITHDRAW: HALTED, the LiveAuthorization void handed on once, protection continues."""
    assert runs[0].verdicts.halted
    assert RiskCode.WITHDRAWAL_PERMISSION_DETECTED in runs[0].verdicts.ntc
    assert len(h4.voids.calls) == 1
    assert h4.recon.halted
    assert h4.recon.funds_outflow_detected
    assert asyncio.run(h4.rig.desk.verify(TRADE_ID)) is ProtectionStatus.VERIFIED


def _funds_access(h4: DriftRig) -> frozenset[str]:
    """D13: the key now reads as able to withdraw (a funds FAIL), on every later read."""
    h4.perms.value = permissions(
        venue=VenueId.BINANCE,
        withdraw=True,
        verdict=KeyVerdict.FAIL,
        reasons=(
            finding(KeyReason.WITHDRAW_ENABLED, KeyVerdict.FAIL, FindingScope.FUNDS, "withdraw"),
        ),
    )
    return frozenset()


def _check_funds_access(h4: DriftRig, runs: "list[ReconPass]") -> None:
    """D13 funds access: HALTED on every read, the void handed on once per latched episode."""
    for run in runs:
        assert run.verdicts.halted
        assert run.verdicts.void_live_authorization
        assert ("MISMATCH", "D13:funds-access") in _rows_of(run, "D13", None)
    assert len(h4.voids.calls) == 1
    assert h4.recon.halted
    assert not h4.recon.resolve()  # the condition is not gone
    assert asyncio.run(h4.rig.desk.verify(TRADE_ID)) is ProtectionStatus.VERIFIED


# TradFi closed session ---------------------------------------------------------------------------


def _closed_session(h4: DriftRig) -> None:
    h4.local.contracts = (
        ContractFact(scope=h4.scope, key=h4.key, delivered=False, session_open=False),
    )
    h4.notes["stop"] = h4.stop_cid()


def _silence(h4: DriftRig) -> frozenset[str]:
    """Nothing moves at all: no fill, no event, a frozen mark (the session is closed)."""
    del h4
    return frozenset()


def _check_closed_session(h4: DriftRig, runs: "list[ReconPass]") -> None:
    """D16: silence and a frozen index are not faults; the stop rests while the position does
    (another part of a generated combination may close the position, then the stop goes)."""
    for run in runs:
        assert ("MATCH", "D16:closed-session") in _rows_of(run, "D16", h4.key)
    if h4.position() == 0:
        return
    stop = h4.notes["stop"]
    assert all(row[1] != stop for row in h4.log() if row[0].startswith("cancel"))
    algos = asyncio.run(h4.venue.working_algos(h4.key, deadline_ns=h4.clock.monotonic_ns() + NS))
    assert algos.snapshot is not None
    assert stop in {a.client_id for a in algos.snapshot}


# durability ---------------------------------------------------------------------------------


def _lost_stop_row(h4: DriftRig) -> frozenset[str]:
    """Our stop's journal row was lost before commit (a lying flush): D14 on a protective."""
    h4.local.lost_rows.add(h4.stop_cid())
    return frozenset()


def _check_lost_stop_row(h4: DriftRig, runs: "list[ReconPass]") -> None:
    """D14 protective: adopt (never cancel), DURABILITY_VIOLATION, EXCHANGE_FAULT input, N13."""
    first = runs[0]
    assert first.durability_violation
    assert first.exchange_fault
    assert ("MISMATCH", "RC-O02") in _rows_of(first, "D14", h4.key)
    assert first.n13_queries == expected_n13(h4)
    for run in runs:
        if _held(run, h4.key):
            assert all(a.kind is not RepairKind.CANCEL_BY_ID for a in run.verdicts.actions)
    if h4.position() != 0:
        assert all(row[1] != h4.stop_cid() or row[0] != "cancel_algo" for row in h4.log())


def _orphan_entry(h4: DriftRig) -> frozenset[str]:
    """A backup retry lost its order row while its exact original context survived."""
    dispatch = DispatchKey(h4.rig.binding.intent_id, DispatchPurpose.PRIMARY, 1, 0)
    request = outside_entry(
        h4.venue,
        serial=7,
        price="80000.00",
        quantity="0.010",
        dispatch_key=dispatch,
    )
    h4.local.base.exposure_clients.add(request.client_id)
    assert (
        request.scope,
        request.key,
        h4.rig.binding.trade.family,
        dispatch.intent_id,
    ) in h4.local.base.surviving_intents()
    original = h4.local.local_state()
    assert any(
        exposure.intent_id == dispatch.intent_id
        and exposure.scope == request.scope
        and exposure.key == request.key
        and request.client_id in exposure.client_ids
        for exposure in original.intent_exposures
    )
    assert all(binding.client_id != request.client_id for binding in original.journal_clients)
    h4.notes["orphan"] = request.client_id
    return frozenset()


def _check_orphan_entry(h4: DriftRig, runs: "list[ReconPass]") -> None:
    """D14 entry type: cancelled by its own id, exactly once, after the N13 queries."""
    orphan = h4.notes["orphan"]
    first = runs[0]
    assert first.durability_violation
    assert orphan in first.n13_found
    assert ("MISMATCH", "RC-O02") in _rows_of(first, "D14", h4.key)
    assert [row for row in h4.log() if row[1] == orphan and row[0] == "cancel_order"] == [
        ("cancel_order", orphan, True)
    ]
    cancel_at = next(
        index
        for index, call in enumerate(h4.venue.log)
        if call.operation == "cancel_order" and call.client_id == orphan
    )
    n13 = set(first.n13_queries)
    at = [h4.usd.log_at[i] for i, (_, cid) in enumerate(h4.usd.calls) if cid in n13]
    # The retained parent contributes the unchanged 36 close/stop candidates;
    # its exact original exposure permits the extra PRIMARY lookup, not a guess.
    expected = (*expected_n13(h4), orphan)
    assert first.n13_queries == expected
    assert len(at) == len(n13) == len(expected)
    assert max(at) <= cancel_at  # every N13 query was read before the cancel was written


CATALOGUE: Final = (
    Divergence("missed_fill", "position", _missed_fill, explained=True, check=_check_missed_fill),
    Divergence(
        "stop_hit_in_gap", "position", _stop_hit, explained=True, check=_closed_by("STOP_LOSS_HIT")
    ),
    Divergence(
        "external_close",
        "position",
        _renamed_close("web_close_1", Ownership.FOREIGN),
        explained=False,
        check=_check_external,
    ),
    Divergence(
        "liquidation",
        "position",
        _renamed_close("autoclose-SIM-1", Ownership.EXCHANGE_LIQUIDATION),
        explained=False,
        check=_check_liquidation,
    ),
    Divergence("adl_full", "position", _adl_full, explained=False, check=_closed_by("ADL")),
    Divergence("adl_partial", "position", _adl_partial, explained=False, check=_check_adl_partial),
    Divergence(
        "delivery_settlement",
        "position",
        _renamed_close("settlement_autoclose-SIM-1", Ownership.EXCHANGE_SETTLEMENT),
        explained=None,
        check=_closed_by("DELIVERY_SETTLEMENT"),
    ),
    Divergence(
        "foreign_order_on_held_symbol",
        "foreign_order",
        _foreign_order_held,
        explained=False,
        check=_check_foreign_order_held,
    ),
    Divergence(
        "foreign_order_elsewhere",
        "foreign_order",
        _silence,
        explained=True,
        check=_check_foreign_order_elsewhere,
        setup=_foreign_order_elsewhere_setup,
        quiet=True,
    ),
    Divergence(
        "foreign_position_elsewhere",
        "foreign_position",
        _foreign_position_elsewhere,
        explained=None,
        check=_check_foreign_position,
    ),
    Divergence(
        "leverage_changed",
        "config",
        _leverage,
        explained=False,
        check=_check_setting("D6"),
        setup=_expect_config,
    ),
    Divergence(
        "margin_type_changed",
        "config",
        _margin,
        explained=False,
        check=_check_setting("D7"),
        setup=_expect_config,
    ),
    Divergence("dual_side_position", "mode", _dual_side, explained=False, check=_check_mode),
    Divergence("multi_assets_margin", "mode", _multi_assets, explained=False, check=_check_mode),
    Divergence("api_trading_locked", "lock", _locked, explained=False, check=_check_locked),
    Divergence(
        "deposit_explained",
        "balance",
        _deposit,
        explained=True,
        check=_check_explained_flow,
        setup=_expect_pool,
    ),
    Divergence(
        "funding_income",
        "balance",
        _funding,
        explained=True,
        check=_check_explained_flow,
        setup=_expect_pool,
    ),
    Divergence(
        "balance_unexplained",
        "balance",
        _unexplained,
        explained=False,
        check=_check_unexplained,
        setup=_expect_pool,
    ),
    Divergence("withdraw", "balance", _withdraw, explained=False, check=_check_withdraw),
    Divergence(
        "funds_access_permission",
        "permissions",
        _funds_access,
        explained=False,
        check=_check_funds_access,
    ),
    Divergence(
        "tradfi_closed_session",
        "session",
        _silence,
        explained=True,
        check=_check_closed_session,
        setup=_closed_session,
        quiet=True,
    ),
    Divergence(
        "durability_lost_stop_row",
        "durability",
        _lost_stop_row,
        explained=True,
        check=_check_lost_stop_row,
    ),
    Divergence(
        "durability_orphan_entry",
        "durability",
        _orphan_entry,
        explained=True,
        check=_check_orphan_entry,
        pairable=False,
    ),
)
BY_NAME: Final = {d.name: d for d in CATALOGUE}


def combine(parts: Iterable[Divergence]) -> Divergence:
    """Several divergences at once: explained only when every part is; every part's own
    verdict must still show."""
    chosen = tuple(parts)

    def apply(h4: DriftRig) -> frozenset[str]:
        found: frozenset[str] = frozenset()
        for part in chosen:
            found |= part.apply(h4)
        return found

    def setup(h4: DriftRig) -> None:
        for part in chosen:
            if part.setup is not None:
                part.setup(h4)

    def check(h4: DriftRig, runs: "list[ReconPass]") -> None:
        for part in chosen:
            if part.check is not None:
                part.check(h4, runs)

    explained: bool | None = True
    if any(part.explained is False for part in chosen):
        explained = False
    elif any(part.explained is None for part in chosen):
        explained = None
    return Divergence(
        "+".join(part.name for part in chosen),
        "+".join(part.group for part in chosen),
        apply,
        explained=explained,
        check=check,
        setup=setup,
        quiet=all(part.quiet for part in chosen),
        fail_closed=any(part.demands_fail_closed() for part in chosen),
    )


GENERATOR_SEED: Final = 4_2026
GENERATED_PAIRS: Final = 14
GENERATED_TRIPLES: Final = 6


def generated() -> tuple[Divergence, ...]:
    """Seeded, deterministic combinations of pairable divergences, one per group."""
    rng = random.Random(GENERATOR_SEED)  # noqa: S311 - a reproducible test generator
    pool = [d for d in CATALOGUE if d.pairable]
    made: dict[str, Divergence] = {}
    for size, count in ((2, GENERATED_PAIRS), (3, GENERATED_TRIPLES)):
        tries = 0
        wanted = len(made) + count
        while len(made) < wanted:
            tries += 1
            assert tries < 1000
            parts = rng.sample(pool, size)
            if len({p.group for p in parts}) != size:
                continue
            parts.sort(key=lambda p: p.name)
            combined = combine(parts)
            made.setdefault(combined.name, combined)
    return tuple(made.values())
