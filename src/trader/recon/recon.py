"""P5 E13 Recon: the reconciliation runtime (loops L-A..L-J over the pure recon_model rules).

Owner documents: .cache/p5-design/PLAN.md section 7 (7.1 authoritative reads, 7.2 loops, 7.3
algorithm, 7.4 evidence and quarantine, 7.5 drift table, 7.8 mapping onto Phase 4), section 6
(N6-N13, the acceptance horizon) and task E13; RECONCILIATION RC-01..RC-Q06.

Recon judges and never submits (E13 "Must not"):

* every read goes through the segment's ``VenueReads`` (E8 ``BinanceReconReads`` through the
  keyless gate.read, or ``SimExchange``); a failed read is an UNKNOWN read, never "missing",
  never "flat" (``CapturedRead.complete`` is False for it and recon_model refuses to use it);
* every decision is ``recon_model.compare`` (Codex's D1..D16 rules): this module only collects
  the read packet, keeps the read history for the stable-read rule, schedules the loops and
  hands the result on;
* every repair is a proposal (``RepairAction``) that the ``RepairExecutor`` turns into system
  writes through the ExecEngine's one write door (``submit_system``) and the E12 protection
  desk; nothing here holds a write port;
* the OMS adopts the exchange (``LocalStateSource.adopt``); Recon owns no order or trade state.

The private streams are hints (7.1): a stream gap makes the segment STALE (L-F, entries blocked)
and the FULL run starts after the stream is OPENED and BUFFERING; the buffered events are
released only after that FULL run (``StreamControl.release(epoch)``, E9). Entries resume after
``recon.stable_reads_required`` agreeing FULL reads and ``recon.net.recover_hold_s``.

Nothing here reads the host wall clock: the read cut is the exchange-corrected time
(``CorrectedTime``), every schedule is on the injected monotonic clock.
"""

import asyncio
from collections import deque
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, replace
from decimal import Decimal
from enum import StrEnum
from typing import TYPE_CHECKING, Final, Protocol, runtime_checkable

from trader.config.keys import (
    PROTECT_VERIFY_DEADLINE_MS,
    RECON_ABSENT_QUARANTINE_S,
    RECON_ABSENT_RECHECK_S,
    RECON_ACCOUNT_MAX_AGE_MS,
    RECON_FLAT_READS,
    RECON_MAX_RESOLVE_S,
    RECON_NET_RECOVER_HOLD_S,
    RECON_PERIODIC_FULL_S,
    RECON_POLL_S_ALGO_ORDERS,
    RECON_POLL_S_API_TRADING_STATUS,
    RECON_POLL_S_BALANCE,
    RECON_POLL_S_COINM_ALGO,
    RECON_POLL_S_MODE_FLAGS,
    RECON_POLL_S_POSITIONS,
    RECON_POLL_S_SYMBOL_CONFIG,
    RECON_POLL_S_WORKING_ORDERS,
    RECON_STABLE_READS_REQUIRED,
    RECON_TOL_BALANCE_FRACTION,
    RECON_TOL_BALANCE_MIN_UNITS,
    RECON_TOL_LIQ_PRICE_FRACTION,
    RECON_TOL_PRICE_TICKS,
    RECON_TOL_QTY_STEPS,
    RECON_UNFILTERED_READS_ABOVE_SYMBOLS,
)
from trader_domain.canonical_json import CONTENT_ID_CHARS, canonical_sha256, crockford_base32
from trader_domain.clock import NS_PER_MS, Clock
from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.exchange_models import AlgoStatus
from trader_domain.exec_ids import (
    BookLetter,
    ClientIdRole,
    DispatchKey,
    DispatchPurpose,
    Ownership,
    classify_client_id,
    client_id,
)
from trader_domain.exec_machine import (
    TERMINAL,
    AlgoRecord,
    AlgoState,
    ExitReason,
    ReadObservation,
    TradeRecord,
    TradeState,
)
from trader_domain.outcomes import ClassifiedOutcome, OutcomeClass
from trader_domain.recon_model import (
    AccountProjection,
    CapturedRead,
    ClientBinding,
    DriftRule,
    Quarantine,
    QuarantineEffect,
    QuarantineState,
    ReadSet,
    ReconKind,
    ReconLocalState,
    ReconPolicy,
    ReconVerdicts,
    ReportIdentity,
    SegmentReads,
    StopFact,
    build_account_state,
    compare,
    quarantine_step,
    restart_quarantine,
)
from trader_domain.recovered_primary import RecoveredPrimary
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_inputs import (
    AccountModes,
    AccountState,
    BracketSource,
    BracketTable,
    ReconciliationStatus,
    VenueOperatingFacts,
)
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_money import cum_continuity_report
from trader_domain.user_events import (
    AccountEvent,
    AlgoEvent,
    ConfigEvent,
    MarginCallEvent,
    OrderEvent,
    StreamState,
    TradeLiteHint,
)
from trader_domain.venue_models import (
    CompletedPositionReadCancelled,
    VenueAlgo,
    VenueBalance,
    VenueConfig,
    VenueFill,
    VenueIncome,
    VenueOrder,
    VenuePosition,
    VenueResult,
    VenueScope,
)
from trader_domain.venues import SEGMENTS_OF, InstrumentKey, VenueId

if TYPE_CHECKING:
    from trader.config import Settings
    from trader.recon.account import ReconAccountReader
    from trader.recon.repairs import RepairExecutor, RepairOutcome
    from trader_domain.recon_model import AccountProjectionFacts
    from trader_domain.venue_keys import KeyPermissions
    from trader_domain.venue_ports import VenueReads

NS_PER_SECOND: Final = 1_000_000_000
DAY_MS: Final = 86_400_000
HISTORY_WINDOW_MS: Final = 7 * DAY_MS - 1
"""The widest history window one read may ask for (allOrders, userTrades: seven days)."""
CURSOR_OVERLAP_MS: Final = 60_000
"""The least history a FULL run re-reads: the REST query lag after an accept has no documented
bound (section 6), and a fill seen twice is one fill (D10, UNIQUE trade id). The overlap actually
kept is the longer of this and ``recon.max_resolve_s`` (``Recon._lag_horizon_ms``): a row that
lags less than the resolve horizon is always inside the next window."""
PROBE_BACKOFF_MAX_S: Final = 30
"""Internet loss (M66): probes back off 1, 2, 4 ... 30 s, with jitter, never a storm."""
READ_DEADLINE_MS: Final = 5000
NO_READ_NEEDED: Final = "recon:no-instrument-to-read"
"""A per-instrument read with no instrument to read: a complete empty answer, never evidence
that the link works (an outage is still an outage)."""
_BOOKS: Final = {
    RiskBook.LIVE: BookLetter.LIVE,
    RiskBook.PAPER: BookLetter.PAPER,
    RiskBook.SIMULATION: BookLetter.SIMULATION,
    RiskBook.BACKTEST: BookLetter.BACKTEST,
}
_ACCOUNT_REASONS: Final = frozenset(
    {
        "WITHDRAW",
        "ADMIN_WITHDRAW",
        "MARGIN_TYPE_CHANGE",
        "ASSET_TRANSFER",
        "DEPOSIT",
        "AUTO_EXCHANGE",
        "INSURANCE_CLEAR",
        "ADJUSTMENT",
    }
)
"""L-H: an ACCOUNT_UPDATE with one of these reasons wakes a QUICK, then a FULL if unexplained."""
_GUARD_ROLES: Final = frozenset({ClientIdRole.GPS, ClientIdRole.GFL, ClientIdRole.GFD})
_ALGO_DONE: Final = frozenset(
    {AlgoState.FILLED, AlgoState.CANCELED, AlgoState.EXPIRED, AlgoState.REJECTED}
)
_ALGO_WORKING: Final = frozenset({AlgoStatus.NEW, AlgoStatus.UNKNOWN})
"""An algo row in one of these states is not evidence that a stop left the open store."""
_REDUCE_ONLY_CANDIDATES: Final = (
    (DispatchPurpose.EMERGENCY, ClientIdRole.EMG, 0),
    (DispatchPurpose.EMERGENCY, ClientIdRole.BKP, 1),
    (DispatchPurpose.EMERGENCY, ClientIdRole.BRC, 2),
    (DispatchPurpose.LIQ_REDUCE, ClientIdRole.LQR, 0),
    (DispatchPurpose.KILL_FLATTEN, ClientIdRole.KFL, 0),
    (DispatchPurpose.EXCESS_CLOSE, ClientIdRole.XSC, 0),
    (DispatchPurpose.EXCESS_CLOSE, ClientIdRole.LGU, 3),
    (DispatchPurpose.EMERGENCY, ClientIdRole.LGU, 3),
)
"""N13: the order-store client ids a surviving intent may have used (its reduce-only and
closing roles), recomputed for attempts 0..exec.retry.reduce_only_attempts."""


class ReconError(ValueError):
    """A composition or input refusal of the reconciliation runtime."""


@dataclass(frozen=True, slots=True, kw_only=True)
class ReconKeys:
    """The class H keys of P5 E13 (AI reach NEVER; section 13 and E13 "Keys")."""

    max_resolve_s: int = 120
    stable_reads_required: int = 2
    flat_reads: int = 2
    absent_quarantine_s: int = 60
    absent_recheck_s: int = 10
    periodic_full_s: int = 900
    poll_positions_s: int = 30
    poll_working_orders_s: int = 30
    poll_algo_orders_s: int = 30
    poll_balance_s: int = 60
    poll_symbol_config_s: int = 600
    poll_mode_flags_s: int = 900
    poll_api_trading_status_s: int = 300
    poll_coinm_algo_s: int = 10
    net_recover_hold_s: int = 30
    tol_qty_steps: int = 0
    tol_price_ticks: int = 1
    tol_balance_fraction: Decimal = Decimal("0.0005")
    tol_balance_min_units: Decimal = Decimal("0.01")
    tol_liq_price_fraction: Decimal = Decimal("0.005")
    account_max_age_ms: int = 10_000
    unfiltered_reads_above_symbols: int = 8
    indeterminate_recheck_ms: int = 1000
    reduce_only_attempts: int = 3
    settle_window_ms: int = 5000
    protection_deadline_ms: int = 5000

    def __post_init__(self) -> None:
        positive = (
            self.max_resolve_s,
            self.stable_reads_required,
            self.flat_reads,
            self.absent_quarantine_s,
            self.absent_recheck_s,
            self.periodic_full_s,
            self.poll_positions_s,
            self.poll_working_orders_s,
            self.poll_algo_orders_s,
            self.poll_balance_s,
            self.poll_symbol_config_s,
            self.poll_mode_flags_s,
            self.poll_api_trading_status_s,
            self.poll_coinm_algo_s,
            self.net_recover_hold_s,
            self.account_max_age_ms,
            self.unfiltered_reads_above_symbols,
            self.indeterminate_recheck_ms,
            self.settle_window_ms,
            self.protection_deadline_ms,
        )
        if any(type(value) is not int or value <= 0 for value in positive):
            raise ReconError("RECON_KEYS_REFUSED")
        counts = (self.tol_qty_steps, self.tol_price_ticks, self.reduce_only_attempts)
        if any(type(value) is not int or value < 0 for value in counts):
            raise ReconError("RECON_KEYS_REFUSED")
        for fraction in (
            self.tol_balance_fraction,
            self.tol_balance_min_units,
            self.tol_liq_price_fraction,
        ):
            if type(fraction) is not Decimal or not fraction.is_finite() or fraction < 0:
                raise ReconError("RECON_KEYS_REFUSED")
        if self.max_resolve_s < self.absent_quarantine_s:
            raise ReconError("RECON_KEYS_REFUSED")
        if self.tol_qty_steps != 0:
            # recon_model compares quantities exactly (D1, D2: 0 steps) and has no step
            # tolerance to hand a looser value to: refused, never silently ignored. Trigger
            # prices are compared exactly too, which is stricter than recon.tol.price_ticks.
            raise ReconError("RECON_KEYS_REFUSED")

    @classmethod
    def from_settings(
        cls,
        settings: "Settings",
        *,
        settle_window_ms: int,
        indeterminate_recheck_ms: int,
        reduce_only_attempts: int,
    ) -> "ReconKeys":
        """The registered E13 keys (PHASE_5_RECON_KEYS) of one settings snapshot, with the
        Phase 4 account age, the E12 COIN-M algo poll and protection deadline; the three
        still-deferred exec.* values are handed in."""
        try:
            return cls(
                max_resolve_s=settings.get(RECON_MAX_RESOLVE_S),
                stable_reads_required=settings.get(RECON_STABLE_READS_REQUIRED),
                flat_reads=settings.get(RECON_FLAT_READS),
                absent_quarantine_s=settings.get(RECON_ABSENT_QUARANTINE_S),
                absent_recheck_s=settings.get(RECON_ABSENT_RECHECK_S),
                periodic_full_s=settings.get(RECON_PERIODIC_FULL_S),
                poll_positions_s=settings.get(RECON_POLL_S_POSITIONS),
                poll_working_orders_s=settings.get(RECON_POLL_S_WORKING_ORDERS),
                poll_algo_orders_s=settings.get(RECON_POLL_S_ALGO_ORDERS),
                poll_balance_s=settings.get(RECON_POLL_S_BALANCE),
                poll_symbol_config_s=settings.get(RECON_POLL_S_SYMBOL_CONFIG),
                poll_mode_flags_s=settings.get(RECON_POLL_S_MODE_FLAGS),
                poll_api_trading_status_s=settings.get(RECON_POLL_S_API_TRADING_STATUS),
                poll_coinm_algo_s=settings.get(RECON_POLL_S_COINM_ALGO),
                net_recover_hold_s=settings.get(RECON_NET_RECOVER_HOLD_S),
                tol_qty_steps=settings.get(RECON_TOL_QTY_STEPS),
                tol_price_ticks=settings.get(RECON_TOL_PRICE_TICKS),
                tol_balance_fraction=settings.get(RECON_TOL_BALANCE_FRACTION),
                tol_balance_min_units=settings.get(RECON_TOL_BALANCE_MIN_UNITS),
                tol_liq_price_fraction=settings.get(RECON_TOL_LIQ_PRICE_FRACTION),
                account_max_age_ms=settings.get(RECON_ACCOUNT_MAX_AGE_MS),
                unfiltered_reads_above_symbols=settings.get(RECON_UNFILTERED_READS_ABOVE_SYMBOLS),
                indeterminate_recheck_ms=indeterminate_recheck_ms,
                reduce_only_attempts=reduce_only_attempts,
                settle_window_ms=settle_window_ms,
                protection_deadline_ms=settings.get(PROTECT_VERIFY_DEADLINE_MS),
            )
        except (ValueError, TypeError) as error:
            raise ReconError("RECON_KEYS_REFUSED") from error

    def policy(self) -> ReconPolicy:
        """The recon_model policy of these keys (durations in monotonic nanoseconds)."""
        return ReconPolicy(
            settle_ns=self.settle_window_ms * NS_PER_MS,
            quarantine_ns=self.absent_quarantine_s * NS_PER_SECOND,
            max_resolve_ns=self.max_resolve_s * NS_PER_SECOND,
            stable_reads_required=self.stable_reads_required,
            flat_reads_required=self.flat_reads,
            protection_deadline_ns=self.protection_deadline_ms * NS_PER_MS,
            balance_fraction=self.tol_balance_fraction,
            balance_min_units=self.tol_balance_min_units,
            liquidation_fraction=self.tol_liq_price_fraction,
        )


class Loop(StrEnum):
    """The loops of PLAN 7.2."""

    AFTER_ACTION = "L-A"
    INDETERMINATE = "L-B"
    START = "L-C"
    LIGHT_POLL = "L-D"
    PERIODIC_FULL = "L-E"
    STREAM_GAP = "L-F"
    KEY_RENEWAL = "L-G"
    ACCOUNT_EVENT = "L-H"
    QUARANTINE = "L-I"
    SENTINEL = "L-J"


class PassKind(StrEnum):
    FULL = "FULL"
    QUICK = "QUICK"


class LinkState(StrEnum):
    """Where the venue link stands for this book (7.2 L-F, M66, 7.8)."""

    RUNNING = "RUNNING"
    STALE = "STALE"
    NETWORK_DOWN = "NETWORK_DOWN"
    BANNED = "BANNED"
    HALTED = "HALTED"


class LocalStateSource(Protocol):
    """The OMS/journal side: what core believes, and where the exchange truth is adopted."""

    def local_state(self) -> ReconLocalState:
        """What core believes now. ``orders`` holds every order whose outcome is not yet
        reconciled (not terminal, or terminal and not yet matched by a read): a terminal order
        a read has matched is archived by the OMS and leaves the set (its history window
        closes, and a missing old row would otherwise stay UNKNOWN for ever)."""
        ...

    def adopt(self, verdicts: ReconVerdicts, read: ReadSet) -> None:
        """The OMS adopts the exchange: the verdicts' order and algo updates, and the read's
        positions where an ADOPT_TRADE was proposed (D2 explained by userTrades)."""
        ...

    def update_quarantines(self, quarantines: tuple[Quarantine, ...]) -> None:
        """Persist the quarantines Recon stepped (Q03/Q04/Q06; the store owner's act)."""
        ...

    def surviving_intents(
        self,
    ) -> tuple[tuple[VenueScope, InstrumentKey, ContractFamily, str], ...]:
        """Every intent with a durable row (N13): scope, instrument, family, intent id."""
        ...

    def adopt_algos(self, rows: tuple[VenueAlgo, ...]) -> None:
        """S6/L-E: native rows of our own algos that left the open algo store (read by client
        id, or in the allAlgoOrders window: a stop that triggered or was cancelled while core
        was down). The OMS applies them to its AlgoRecord (exec_machine) and archives the
        record once terminal, so the stop is no longer UNKNOWN (RC-D06) in later reads."""
        ...


class ReportSink(Protocol):
    """The recon.report writer (store.repos.reconciliation.ReconciliationRepository.record)."""

    def record(
        self,
        identity: ReportIdentity,
        local: ReconLocalState,
        read: ReadSet,
        verdicts: ReconVerdicts,
    ) -> object: ...


class AsyncLocalObservation(LocalStateSource, Protocol):
    """Off-loop native observation only; it grants no adoption or restoration."""

    async def read_local_state(self) -> ReconLocalState: ...

    async def read_surviving_intents(
        self,
    ) -> tuple[tuple[VenueScope, InstrumentKey, ContractFamily, str], ...]: ...


@runtime_checkable
class AsyncNativeAdoption(Protocol):
    """The actual native captured-pass/FULL consumer, never a readiness grant."""

    async def adopt_native(
        self, local: ReconLocalState, verdicts: ReconVerdicts, read: ReadSet
    ) -> None: ...


@runtime_checkable
class NativePrimaryObservation(Protocol):
    async def adopt_native(
        self,
        local: ReconLocalState,
        verdicts: ReconVerdicts,
        read: ReadSet,
        *,
        deadline_ns: int,
    ) -> None: ...

    async def observe_recovered_primary(
        self, local: ReconLocalState, read: ReadSet
    ) -> tuple[tuple[RecoveredPrimary, ...], int]: ...


class GuardSentStatus(Protocol):
    """sbox's write.status of one guard-minted client id (E13 hand-off of AMENDMENT 5):
    True SENT, False NEVER_SENT, None UNKNOWN."""

    async def sent(self, binding: ClientBinding) -> bool | None: ...


class StreamControl(Protocol):
    """The release half of a VenueEvents stream (E9 ``BinanceUserStream``)."""

    @property
    def epoch(self) -> int: ...

    def release(self, epoch: int) -> bool: ...


class PermissionSource(Protocol):
    """The key's permissions on this venue (D13), or None when they cannot be read."""

    async def permissions(self) -> "KeyPermissions | None": ...


class LiveAuthorizationVoid(Protocol):
    """The authority module's durable void of the LiveAuthorization (PLAN 7.5 D5 WITHDRAW and
    D13 funds access; AMENDMENT 3: the lva_ is durable). The authority journals the void before
    it takes effect; Recon hands the trigger on once per latched episode and never clears it."""

    def void(self, *, venue_id: VenueId, report_id: str, reason: str) -> None: ...


class TermsSink(Protocol):
    """H5-09: the signed bracket and commission reloads, handed to the risk inputs owner. A
    table whose ``cum`` does not continue across a floor is still handed on (a WARNING only,
    R4) with ``continuous`` False."""

    def brackets(self, table: BracketTable, *, continuous: bool) -> None: ...

    def commission(self, key: InstrumentKey, config: VenueConfig) -> None: ...


class CorrectedTime(Protocol):
    """The exchange-corrected UTC time now, or None when no usable offset exists (K3)."""

    def corrected_utc_ns(self) -> int | None: ...


class RateState(Protocol):
    """The request governor's state: a 418 ban sends nothing; after a 429 only the protective
    lane sends (non-essential reads stop)."""

    def banned(self) -> bool: ...

    def throttled(self) -> bool: ...


class ProjectionFacts(Protocol):
    """The AccountReader's supplemental facts of one read (H5-04), or None when unknown."""

    def facts(self, read: ReadSet) -> "AccountProjectionFacts | None": ...


@runtime_checkable
class FillReceptionCapture(Protocol):
    """Optional original-response observation, never a financial adoption port."""

    def capture_fills(
        self, reader: "VenueReads", result: VenueResult[tuple[VenueFill, ...]]
    ) -> object: ...


@runtime_checkable
class PositionFactsCapture(Protocol):
    """Optional observation hook; opaque receipts never grant account/adoption authority."""

    def capture_positions(
        self, reader: "VenueReads", result: VenueResult[tuple[VenuePosition, ...]]
    ) -> object: ...


@runtime_checkable
class NativeAccountPositionObservation(Protocol):
    """Native owner for a position/mode pair captured before history reads."""

    async def observe_account_positions(
        self,
        reader: "VenueReads",
        positions: CapturedRead[tuple[VenuePosition, ...]],
        mode: CapturedRead[tuple[VenueConfig, ...]] | None,
        algos: CapturedRead[tuple[VenueAlgo, ...]],
        local: ReconLocalState,
        *,
        deadline_ns: int,
    ) -> None: ...


@dataclass(frozen=True, slots=True)
class ReconPass:
    """One reconciliation run: its read packet, the pure verdicts and what was done with them."""

    kind: PassKind
    trigger: str
    report_id: str
    read: ReadSet
    verdicts: ReconVerdicts
    repairs: tuple["RepairOutcome", ...] = ()
    n13_queries: tuple[str, ...] = ()
    closures: tuple[tuple[str, str], ...] = ()
    """(trade id, exit reason) of every own trade found flat in this read (O06)."""
    changes: tuple[str, ...] = ()
    """The report's change codes: BELIEF_CORRECTED when the exchange truth replaced a belief."""
    quarantine_effects: tuple[tuple[str, str], ...] = ()
    """(client id, Q effect) of every quarantine this read stepped (L-I, RC-Q03/Q04)."""
    n13_found: tuple[str, ...] = ()
    """N13: the candidate client ids found on the exchange (a lost-commit close or stop); the
    orders among them are in the read's ``by_id`` and judged with it."""

    @property
    def exchange_fault(self) -> bool:
        """PLAN 7.8 trip input: the verdicts' own, or a LIQUIDATION of our position (U7)."""
        return self.verdicts.exchange_fault or any(
            reason == ExitReason.LIQUIDATION.value for _, reason in self.closures
        )

    @property
    def consistent(self) -> bool:
        return self.verdicts.consistent

    @property
    def durability_violation(self) -> bool:
        return any(
            v.rule is DriftRule.D14 and v.kind is not ReconKind.MATCH
            for v in self.verdicts.verdicts
        )


_PROTECTIVE_EXITS: Final = {
    ClientIdRole.STP: ExitReason.STOP_LOSS_HIT,
    ClientIdRole.TKP: ExitReason.TAKE_PROFIT_HIT,
    ClientIdRole.TRL: ExitReason.TRAILING_STOP_HIT,
    ClientIdRole.BRC: ExitReason.ACCOUNT_BREACH,
}
DELIVERY_SETTLEMENT: Final = "DELIVERY_SETTLEMENT"


def classify_closure(trade: TradeRecord, fills: tuple[VenueFill, ...]) -> str:
    """O06 (RC-FT19 e1): why an own trade's position closed, from the reducing fills of its
    instrument. autoclose- is a LIQUIDATION, adl_autoclose an ADL, settlement_autoclose- a
    delivery or delist settlement (D15, no alarm); our stop, take-profit or trailing fill is
    that hit; any other own closing role is our close; anything else is EXTERNAL_CLOSE."""
    reducing = [
        f
        for f in fills
        if f.key == trade.key and f.scope == trade.scope and f.side is not trade.entry_side
    ]
    owners = {f.ownership for f in reducing}
    cids = [f.client_id or "" for f in reducing]
    if Ownership.EXCHANGE_LIQUIDATION in owners or any(c.startswith("autoclose-") for c in cids):
        return ExitReason.LIQUIDATION.value
    if Ownership.EXCHANGE_ADL in owners or any(c.startswith("adl_autoclose") for c in cids):
        return ExitReason.ADL.value
    if Ownership.EXCHANGE_SETTLEMENT in owners or any(
        c.startswith("settlement_autoclose-") for c in cids
    ):
        return DELIVERY_SETTLEMENT
    own_roles = [ClientIdRole(c[:3]) for c in cids if c and classify_client_id(c) is Ownership.OWN]
    for role in own_roles:
        reason = _PROTECTIVE_EXITS.get(role)
        if reason is not None:
            return reason.value
    if own_roles:
        return f"OWN_CLOSE:{own_roles[-1].value}"
    return ExitReason.EXTERNAL_CLOSE.value


def stop_facts(algos: tuple[AlgoRecord, ...]) -> tuple[StopFact, ...]:
    """The protective fields of our own acknowledged stops that a store read does not carry
    (priceProtect, the requested trigger and working type): the journal's StopFact rows the
    RC-P join needs (an algo without its native id has no row yet)."""
    facts = []
    for algo in algos:
        request = algo.request
        if algo.algo_id is None:
            continue
        facts.append(
            StopFact(
                scope=request.scope,
                key=request.key,
                identifier=algo.algo_id,
                trigger_price=request.trigger_price,
                working_type=request.working_type.value,
                price_protect=request.price_protect,
                reduce_only=request.reduce_only,
                close_position=request.close_position,
            )
        )
    return tuple(facts)


def repair_intent_id(trigger_ref: str) -> str:
    """The deterministic ti_ id of a reconciliation repair (EX-14: a restart re-derives the same
    id from the same trigger, so the same repair is a DUPLICATE, never a second write)."""
    if type(trigger_ref) is not str or not trigger_ref:
        raise ReconError("RECON_REPAIR_TRIGGER")
    digest = canonical_sha256({"v": 1, "kind": "RECON_REPAIR", "ref": trigger_ref})
    return "ti_" + crockford_base32(bytes.fromhex(digest))[:CONTENT_ID_CHARS]


def jitter_ns(seed: str, attempt: int, base_ns: int) -> int:
    """A deterministic jitter in [0, base/4] (no entropy source in execution code)."""
    digest = canonical_sha256({"v": 1, "seed": seed, "attempt": attempt})
    return int(digest[:8], 16) % (base_ns // 4 + 1)


def _failed(outcome: ClassifiedOutcome) -> VenueResult[tuple[object, ...]]:
    return VenueResult(outcome, None)


def _accepted() -> ClassifiedOutcome:
    return ClassifiedOutcome(OutcomeClass.ACCEPTED, "recon:combined-read")


_IDENTITY: Final = (
    (VenueFill, "trade_id"),
    (VenueOrder, "order_id"),
    (VenueAlgo, "algo_id"),
    (VenueBalance, "asset"),
    (VenuePosition, "key"),
)


def _identity(row: object) -> tuple[object, ...] | None:
    for kind, name in _IDENTITY:
        if isinstance(row, kind):
            return (getattr(row, "key", None), getattr(row, name))
    return None


def _dedupe[T](result: VenueResult[tuple[T, ...]]) -> VenueResult[tuple[T, ...]]:
    """D10 / RC-FT12: a row delivered twice (a rotation overlap, a repeated page) is one row;
    two different rows under one native id are not a read anyone can trust (UNKNOWN)."""
    rows = result.snapshot
    if rows is None or not result.outcome.data_trustworthy:
        return result
    kept: dict[tuple[object, ...], T] = {}
    unique: list[T] = []
    for row in rows:
        identity = _identity(row)
        if identity is None:
            unique.append(row)
            continue
        seen = kept.get(identity)
        if seen is None:
            kept[identity] = row
            unique.append(row)
        elif seen != row:
            return VenueResult(
                ClassifiedOutcome(OutcomeClass.INDETERMINATE, "recon:conflicting-duplicate"),
                None,
                clock_receipts=result.clock_receipts,
            )
    if len(unique) == len(rows):
        return result
    return VenueResult(result.outcome, tuple(unique), clock_receipts=result.clock_receipts)


def _transport(outcome: ClassifiedOutcome) -> bool:
    return outcome.outcome_class in {
        OutcomeClass.NOT_SENT,
        OutcomeClass.RETRYABLE_FAILURE,
        OutcomeClass.INDETERMINATE,
    }


def _stream_read_complete[T](read: CapturedRead[T] | None) -> bool:
    return (
        read is not None
        and read.complete
        and read.result.outcome.data_trustworthy
        and read.result.snapshot is not None
    )


def _stream_full_segments(read: ReadSet) -> frozenset[ContractVenue]:
    """Segments whose required and attempted history reads can cover buffered events."""
    covered = set()
    for packet in read.segments:
        required = (packet.orders, packet.algos, packet.positions)
        history = (packet.all_orders, packet.all_algos, packet.force_orders, packet.income)
        if all(_stream_read_complete(item) for item in required) and all(
            item is None or _stream_read_complete(item) for item in history
        ):
            covered.add(packet.scope.segment)
    return frozenset(covered)


@dataclass(slots=True)
class _Collected:
    """What one pass read, with the facts the runtime itself needs afterwards."""

    position_results: list[tuple["VenueReads", VenueResult[tuple[VenuePosition, ...]], object]] = (
        field(default_factory=list)
    )
    """Exact adapter-minted responses, retained before snapshot/model copying."""
    fill_results: list[tuple["VenueReads", VenueResult[tuple[VenueFill, ...]], object]] = field(
        default_factory=list
    )
    accepted: int = 0
    transport: int = 0
    banned: bool = False
    positions: dict[InstrumentKey, VenuePosition] = field(default_factory=dict)
    position_modes: dict[VenueScope, CapturedRead[tuple[VenueConfig, ...]]] = field(
        default_factory=dict
    )
    cursors: dict[InstrumentKey, int] = field(default_factory=dict)
    """The history cursors this read proposes; applied only once it is judged and adopted."""
    income_since: dict[ContractVenue, int] = field(default_factory=dict)
    """The income cursor each listing segment proposes (H4-D2: one per segment, and only from
    its complete income read)."""
    algo_rows: list[VenueAlgo] = field(default_factory=list)
    """Own algos found out of the open store (by id or in the allAlgoOrders window)."""
    liquidations: dict[ContractVenue, tuple[VenueFill, ...]] = field(default_factory=dict)
    """The forceOrders window of each segment (a LIQUIDATION closure's evidence, U7)."""


class Recon:
    """The reconciliation runtime of one book on one venue (every listing segment)."""

    def __init__(  # noqa: PLR0913, PLR0915 - every port is a separate injected capability
        self,
        *,
        book: RiskBook,
        venue_id: VenueId,
        reads: Mapping[ContractVenue, "VenueReads"],
        clock: Clock,
        corrected: CorrectedTime,
        local: LocalStateSource,
        keys: ReconKeys,
        boot_id: str,
        repairs: "RepairExecutor | None" = None,
        reports: ReportSink | None = None,
        sent_status: GuardSentStatus | None = None,
        permissions: PermissionSource | None = None,
        streams: Mapping[ContractVenue, StreamControl] | None = None,
        rate: RateState | None = None,
        projection: ProjectionFacts | None = None,
        account: "ReconAccountReader | None" = None,
        history_start_ms: int | None = None,
        live_void: LiveAuthorizationVoid | None = None,
        terms: TermsSink | None = None,
        async_local: AsyncLocalObservation | None = None,
        attribution_recheck: Callable[[InstrumentKey | None], bool] | None = None,
    ) -> None:
        if type(book) is not RiskBook or type(venue_id) is not VenueId:
            raise ReconError("RECON_SCOPE_REFUSED")
        if type(keys) is not ReconKeys or type(boot_id) is not str or not boot_id:
            raise ReconError("RECON_COMPOSITION_REFUSED")
        segments = SEGMENTS_OF[venue_id]
        if any(segment not in segments for segment in reads):
            raise ReconError("RECON_SEGMENT_REFUSED")
        for segment, reader in reads.items():
            scope = reader.scope
            if (scope.book, scope.venue_id, scope.segment) != (book, venue_id, segment):
                raise ReconError("RECON_READER_SCOPE_REFUSED")
        self._book = book
        self._venue = venue_id
        self._reads = dict(reads)
        self._clock = clock
        self._corrected = corrected
        if async_local is not None and async_local is not local:
            raise ReconError("RECON_ASYNC_LOCAL_OWNER_REFUSED")
        self._local = local
        self._async_local = async_local
        self._pass_task: asyncio.Task[object] | None = None
        self._position_receipt_read: ReadSet | None = None
        self._fill_receipt_read: ReadSet | None = None
        self._fill_receipts: tuple[
            tuple[VenueReads, VenueResult[tuple[VenueFill, ...]], object], ...
        ] = ()
        self._position_receipts: tuple[
            tuple[VenueReads, VenueResult[tuple[VenuePosition, ...]], object], ...
        ] = ()
        self._keys = keys
        self._policy = keys.policy()
        self._boot = boot_id
        self._repairs = repairs
        self._reports = reports
        self._sent_status = sent_status
        self._permissions = permissions
        self._streams = dict(streams or {})
        self._completed_full_streams: dict[ContractVenue, tuple[StreamControl, int]] = {}
        self._attribution_recheck = attribution_recheck
        self._rate = rate
        self._projection = projection
        self._account = account
        self._history: dict[tuple[str, ...], deque[ReadSet]] = {}
        self._sequence = 0
        self._stale: set[ContractVenue] = set()
        self._gap_epochs: dict[ContractVenue, int] = {}
        self._network_down = False
        self._probe_attempt = 0
        self._probe_due_ns = 0
        self._hold_until_ns: int | None = None
        self._stable_since: int | None = None
        self._unresolved_since: int | None = None
        self._modes: AccountModes | None = None
        self._modes_due_ns = 0
        self._permission_value: KeyPermissions | None = None
        self._permission_due_ns = 0
        self._cursor_ms: dict[InstrumentKey, int] = {}
        self._income_since_ms: dict[ContractVenue, int] = {}
        """The income window of each listing segment (H4-D2: one segment's complete read never
        moves another segment's window past its failed read)."""
        self._history_start_ms = history_start_ms
        self._due: dict[Loop, int] = {}
        self._quick_keys: set[InstrumentKey] = set()
        self._full_owed: str | None = None
        self._n13_done: set[tuple[VenueScope, InstrumentKey, ContractFamily, str]] = set()
        self._n13_pending: set[InstrumentKey] = set()
        self._n13_orphans: set[ClientBinding] = set()
        self._n13_resolved: set[ClientBinding] = set()
        self._last: ReconPass | None = None
        self._consecutive_consistent = 0
        self._quarantined: frozenset[InstrumentKey] = frozenset()
        self._quarantine_halt = False
        self._account_events: dict[ContractVenue, list[AccountEvent]] = {}
        self._frozen: dict[InstrumentKey, int] = {}
        """Every instrument a pass of any kind left blocked, with the monotonic moment it was
        first seen blocked (N6, L-B); a later read of that instrument clears it."""
        self._halt_latched = False
        self._withdrawal_latched = False
        self._latched_ns: int | None = None
        """The monotonic moment of the latest read that latched HALTED or WITHDRAWAL; only a
        FULL read started after it can show the condition is gone."""
        self._void_handed = False
        self._live_void = live_void
        self._terms = terms
        self._terms_keys: set[InstrumentKey] = set()
        self._light_due: dict[str, int] = {}
        self._full_balances: dict[tuple[ContractVenue, str], Decimal] = {}
        self._full_configs: dict[tuple[InstrumentKey, str], tuple[object, object]] = {}
        self.incidents: list[str] = []
        self.passes: list[ReconPass] = []

    # --- views ------------------------------------------------------------------------------

    @property
    def book(self) -> RiskBook:
        return self._book

    @property
    def venue_id(self) -> VenueId:
        return self._venue

    @property
    def keys(self) -> ReconKeys:
        return self._keys

    @property
    def last(self) -> ReconPass | None:
        return self._last

    @property
    def stale_segments(self) -> frozenset[ContractVenue]:
        return frozenset(self._stale)

    @property
    def network_down(self) -> bool:
        return self._network_down

    @property
    def halted(self) -> bool:
        """HALTED is latched from a pass of any kind (a FULL, a QUICK of L-B at
        recon.max_resolve_s, a quarantine) and from a D5 WITHDRAW or D13 funds access; only
        ``resolve`` (the HUMAN recon.resolve verb) clears it, after the condition is gone."""
        return self._quarantine_halt or self._halt_latched

    @property
    def funds_outflow_detected(self) -> bool:
        """NTC.WITHDRAWAL_PERMISSION_DETECTED, latched like HALTED (PLAN 7.5 D5, D13)."""
        return self._withdrawal_latched

    @property
    def quarantined_keys(self) -> frozenset[InstrumentKey]:
        return self._quarantined

    @property
    def frozen_keys(self) -> frozenset[InstrumentKey]:
        """The instruments any pass left blocked and no later read of them has cleared."""
        return frozenset(self._frozen)

    @property
    def n13_pending(self) -> frozenset[InstrumentKey]:
        """N13: instruments whose candidate client ids are being queried now; no dispatch on
        them (entry, close or protection) may leave until this is empty for them."""
        return frozenset(self._n13_pending)

    def resolve(self) -> bool:
        """recon.resolve (an authority verb: HUMAN, typed reason; section 6): clears a latched
        HALTED or WITHDRAWAL only after the condition is gone, that is the latest FULL read
        started after the latch, is consistent, neither halted nor carrying the WITHDRAWAL code,
        and no quarantine is still HALTED (a FULL older than a QUICK's latch proves nothing).
        Returns whether it cleared. The LiveAuthorization void is never undone here: only GO
        LIVE makes a new one (AMENDMENT 3)."""
        last = self._last
        if (
            last is None
            or (self._latched_ns is not None and last.read.started_mono_ns <= self._latched_ns)
            or not last.consistent
            or last.verdicts.halted
            or RiskCode.WITHDRAWAL_PERMISSION_DETECTED in last.verdicts.ntc
        ):
            return False
        local = self._local.local_state()
        if any(q.state is QuarantineState.HALTED for q in local.quarantines):
            return False
        self._halt_latched = False
        self._withdrawal_latched = False
        self._latched_ns = None
        self._quarantine_halt = False
        self._void_handed = False
        return True

    def state(self) -> LinkState:
        if self.halted:
            return LinkState.HALTED
        if self._rate is not None and self._rate.banned():
            return LinkState.BANNED
        if self._network_down:
            return LinkState.NETWORK_DOWN
        if self._stale:
            return LinkState.STALE
        return LinkState.RUNNING

    def _now(self) -> int:
        value = self._clock.monotonic_ns()
        if type(value) is not int or value < 0:
            raise ReconError("RECON_CLOCK_REFUSED")
        return value

    def stable(self) -> bool:
        """``recon.stable_reads_required`` agreeing consistent FULL reads in a row."""
        return self._consecutive_consistent >= self._keys.stable_reads_required

    def entries_allowed(self, key: InstrumentKey | None = None) -> bool:
        """Risk-increasing intents on this venue (or this instrument) may pass recon's gates:
        no STALE stream, no outage or ban, the stable consistent reads, and the recover hold
        after any gap. Reductions, cancels and protection never wait for this."""
        last = self._last
        if self._attribution_recheck is not None and not self._attribution_recheck(key):
            return False
        if last is None or self.state() is not LinkState.RUNNING or not self.stable():
            return False
        if key is None and self._n13_pending:
            return False
        if key is not None and (
            key in self._frozen or key in self._quarantined or key in self._n13_pending
        ):
            return False
        if self._hold_until_ns is not None and self._now() < self._hold_until_ns:
            return False
        return last.consistent

    def entry_code(self, key: InstrumentKey | None = None) -> RiskCode | None:
        """The auto-clearing no-trade code recon gives a risk-increasing intent now (7.8), or
        None. It blocks risk-increasing intents only."""
        state = self.state()
        if state is LinkState.HALTED:
            return RiskCode.RECONCILIATION_FAILED
        if state is LinkState.NETWORK_DOWN:
            return RiskCode.NETWORK_DOWN
        if state is LinkState.BANNED:
            return RiskCode.EXCHANGE_DEGRADED
        if key is not None and (
            key in self._quarantined or key in self._frozen or key in self._n13_pending
        ):
            return RiskCode.SYMBOL_FROZEN
        if not self.entries_allowed(key):
            return RiskCode.RECONCILIATION_PENDING
        return None

    def venue_facts(
        self, *, as_of_utc_ns: int, clock_usable: bool | None, live_lock_passed: bool | None
    ) -> VenueOperatingFacts:
        """PLAN 7.8: recon's part of the venue's OperatingFacts (auto-clearing gates only)."""
        last = self._last
        if last is None:
            status = ReconciliationStatus.PENDING
            unknown: tuple[str, ...] = ()
            inconsistent = None
            withdrawal = None
            degraded = None
        else:
            verdicts = last.verdicts
            ntc = set(verdicts.ntc)
            status = (
                ReconciliationStatus.FAILED
                if self.halted or verdicts.halted or RiskCode.RECONCILIATION_FAILED in ntc
                else ReconciliationStatus.CLEAN
                if self.entries_allowed()
                else ReconciliationStatus.PENDING
            )
            unknown = tuple(
                sorted(
                    {
                        v.key.symbol
                        for v in verdicts.verdicts
                        if v.rule is DriftRule.D2
                        and v.key is not None
                        and v.kind is not ReconKind.MATCH
                    }
                )
            )
            inconsistent = RiskCode.EXCHANGE_INCONSISTENT in ntc
            withdrawal = self._withdrawal_latched or RiskCode.WITHDRAWAL_PERMISSION_DETECTED in ntc
            degraded = bool(
                ntc & {RiskCode.EXCHANGE_DEGRADED, RiskCode.SYMBOL_REDUCE_ONLY}
            ) or bool(self._stale)
        return VenueOperatingFacts(
            as_of_utc_ns=as_of_utc_ns,
            venue_id=self._venue,
            network_down=self._network_down,
            exchange_degraded=degraded,
            exchange_inconsistent=inconsistent,
            reconciliation=status,
            unknown_position_symbols=unknown,
            clock_usable=clock_usable,
            withdrawal_permission_detected=withdrawal,
            live_lock_passed=live_lock_passed,
        )

    # --- events (hints; 7.1) ----------------------------------------------------------------

    def on_event(self, event: object) -> None:
        """A pushed event is a hint: it schedules a read, it never changes a verdict."""
        now = self._now()
        if isinstance(event, StreamState):
            segment = event.stamp.scope.segment
            if event.stamp.scope.book is not self._book or segment not in SEGMENTS_OF[self._venue]:
                return
            if not event.connected:
                # L-F: the venue goes STALE (entries blocked) until a FULL run after the reopen.
                self._stale.add(segment)
                self._consecutive_consistent = 0
            else:
                # OPENED: buffering has started, so the FULL run may begin (BX-STR-04).
                stream = self._streams.get(segment)
                if stream is not None:
                    self._gap_epochs[segment] = stream.epoch
                if segment in self._stale:
                    self._full_owed = Loop.STREAM_GAP.value
            return
        if isinstance(event, OrderEvent | AlgoEvent | TradeLiteHint):
            self._quick_keys.add(event.key)
            self._due.setdefault(Loop.AFTER_ACTION, now)
            return
        if isinstance(event, AccountEvent):
            scope = event.stamp.scope
            if scope.book is self._book and scope.segment in SEGMENTS_OF[self._venue]:
                # D5: the deltas of the read window travel with the next FULL packet.
                self._account_events.setdefault(scope.segment, []).append(event)
            reason = event.reason_raw or ""
            if reason in _ACCOUNT_REASONS:
                self._due[Loop.ACCOUNT_EVENT] = now
                for update in event.positions or ():
                    self._quick_keys.add(update.key)
            return
        if isinstance(event, ConfigEvent | MarginCallEvent):
            self._due[Loop.ACCOUNT_EVENT] = now

    def after_action(self, key: InstrumentKey) -> None:
        """L-A: a QUICK of this instrument after a state-changing action."""
        self._quick_keys.add(key)
        self._due[Loop.AFTER_ACTION] = self._now()

    def on_contract_info(self, key: InstrumentKey) -> None:
        """H5-09: a !contractInfo push with brackets (bks) is a hint: the instrument's signed
        brackets and commission are read again on the next tick."""
        self._terms_keys.add(key)
        self._light_due["terms"] = self._now()

    def network_lost(self) -> None:
        """M66: NTC.NETWORK_DOWN; in-flight writes are INDETERMINATE (the engine's)."""
        if not self._network_down:
            self._network_down = True
            self._probe_attempt = 0
            self._probe_due_ns = self._now()
            self._consecutive_consistent = 0

    def release_streams(self) -> tuple[ContractVenue, ...]:
        """S10: the start FULL run is complete, so every stream's buffered events may flow (in
        order, before any later event). Returns the segments released."""
        released = []
        for segment, stream in sorted(self._streams.items(), key=lambda item: item[0].value):
            captured = self._completed_full_streams.get(segment)
            if (
                captured is not None
                and captured[0] is stream
                and captured[1] == stream.epoch
                and stream.release(captured[1])
            ):
                released.append(segment)
                self._stale.discard(segment)
                self._gap_epochs.pop(segment, None)
        return tuple(released)

    # --- the loops ----------------------------------------------------------------------------

    def _relevant_keys(self, local: ReconLocalState) -> frozenset[InstrumentKey]:
        keys = set(local.tracked_keys) | set(local.held_keys)
        keys.update(order.key for order in local.orders)
        keys.update(algo.request.key for algo in local.algos)
        keys.update(trade.key for trade in local.trades)
        keys.update(position.key for position in local.positions)
        keys.update(exposure.key for exposure in local.intent_exposures)
        keys.update(q.binding.key for q in local.quarantines)
        return frozenset(keys)

    def _due_now(self, loop: Loop, now: int) -> bool:
        due = self._due.get(loop)
        return due is not None and due <= now

    def _schedule(self, loop: Loop, after_s: int, now: int) -> None:
        self._due[loop] = now + after_s * NS_PER_SECOND

    async def tick(self) -> tuple[ReconPass, ...]:  # noqa: C901, PLR0911, PLR0912, PLR0915 - loops
        """Run every due loop once (most protective first) and return the passes made."""
        if self._attribution_recheck is not None:
            self._attribution_recheck(None)
        now = self._now()
        if self._rate is not None and self._rate.banned():
            return ()  # RC-FT14: during a 418 ban zero requests leave, not even a probe
        passes: list[ReconPass] = []
        if self._network_down:
            if now < self._probe_due_ns:
                return ()
            probe = await self.full(Loop.START.value if self._last is None else "NETWORK_PROBE")
            if probe is not None:
                passes.append(probe)
            return tuple(passes)
        if self._full_owed is not None:
            trigger = self._full_owed
            self._full_owed = None
            result = await self.full(trigger)
            if result is not None:
                passes.append(result)
            return tuple(passes)
        throttled = self._rate is not None and self._rate.throttled()
        if (self._last is None or self._due_now(Loop.PERIODIC_FULL, now)) and (
            not throttled or self._last is None
        ):
            result = await self.full(Loop.PERIODIC_FULL.value)
            if result is not None:
                passes.append(result)
            return tuple(passes)
        quick: set[InstrumentKey] = set()
        trigger = ""
        if self._due_now(Loop.AFTER_ACTION, now) and self._quick_keys:
            quick |= self._quick_keys
            trigger = Loop.AFTER_ACTION.value
        local = (
            self._local.local_state()
            if self._async_local is None
            else await self._async_local.read_local_state()
        )
        if self._due_now(Loop.INDETERMINATE, now):
            # L-B: every instrument a read left UNKNOWN or frozen, and every unresolved order.
            unresolved = {order.key for order in local.orders if order.state not in TERMINAL}
            quick |= unresolved | set(self._frozen)
            trigger = trigger or Loop.INDETERMINATE.value
            # recheck_ms from now, whatever the pass finds (a past due time never storms).
            self._due[Loop.INDETERMINATE] = now + self._keys.indeterminate_recheck_ms * NS_PER_MS
        if self._due_now(Loop.QUARANTINE, now) and local.quarantines:
            quick |= {q.binding.key for q in local.quarantines}
            trigger = trigger or Loop.QUARANTINE.value
        if self._due_now(Loop.ACCOUNT_EVENT, now):
            self._due.pop(Loop.ACCOUNT_EVENT, None)
            result = await self.full(Loop.ACCOUNT_EVENT.value)
            if result is not None:
                passes.append(result)
            return tuple(passes)
        if not throttled and self._due_now(Loop.LIGHT_POLL, now):
            quick |= self._relevant_keys(local)
            trigger = trigger or Loop.LIGHT_POLL.value
            self._schedule(Loop.LIGHT_POLL, self._light_interval_s(), now)
        if quick:
            self._quick_keys.clear()
            self._due.pop(Loop.AFTER_ACTION, None)
            result = await self.quick(frozenset(quick), trigger)
            if result is not None:
                passes.append(result)
        if not throttled and not self.network_down:
            await self._light_polls(local, now)
        return tuple(passes)

    def _light_due_now(self, name: str, now: int) -> bool:
        due = self._light_due.get(name)
        return due is not None and due <= now

    def _light_interval_s(self) -> int:
        """L-D: the shortest of the positions, working-orders and algo-orders polls. COIN-M
        protection is polled by the Guard every recon.poll_s.coinm_algo (E12 ``Guard.poll``,
        BX-CFG-11: by the venue's ``algo_push`` capability, never a branch over segments)."""
        return min(
            self._keys.poll_positions_s,
            self._keys.poll_working_orders_s,
            self._keys.poll_algo_orders_s,
        )

    async def _light_polls(self, local: ReconLocalState, now: int) -> None:  # noqa: C901, PLR0912
        """L-D light polls between FULL runs: balance (recon.poll_s.balance), symbolConfig
        (recon.poll_s.symbol_config, with the H5-09 bracket and commission reloads) and
        apiTradingStatus (recon.poll_s.api_trading_status). They are hints: a change against
        the last FULL read owes a FULL run, which judges it; a failed poll proves nothing."""
        keys = self._relevant_keys(local)
        if self._light_due_now("balance", now):
            self._light_due["balance"] = now + self._keys.poll_balance_s * NS_PER_SECOND
            for segment, reader in sorted(self._reads.items(), key=lambda i: i[0].value):
                result = await reader.balances(deadline_ns=self._deadline())
                if not result.outcome.data_trustworthy or result.snapshot is None:
                    continue
                for row in result.snapshot:
                    seen = self._full_balances.get((segment, row.asset))
                    if (
                        seen is None
                        or abs(row.wallet_balance - seen) > self._keys.tol_balance_min_units
                    ):
                        self._full_owed = self._full_owed or "L-D:balance"
        if self._light_due_now("config", now):
            self._light_due["config"] = now + self._keys.poll_symbol_config_s * NS_PER_SECOND
            for key in sorted(keys, key=lambda k: (k.segment.value, k.symbol)):
                config_reader = self._reads.get(key.segment)
                if config_reader is None:
                    continue
                single = await config_reader.symbol_config(key, deadline_ns=self._deadline())
                config = single.snapshot
                if not single.outcome.data_trustworthy or config is None:
                    continue
                seen_config = self._full_configs.get((key, config.kind.value))
                if seen_config is not None and seen_config != (config.leverage, config.margin_type):
                    self._full_owed = self._full_owed or "L-D:symbol-config"
            self._terms_keys |= keys
            self._light_due.setdefault("terms", now)
        if self._light_due_now("status", now):
            self._light_due["status"] = now + self._keys.poll_api_trading_status_s * NS_PER_SECOND
            locked: bool | None = False
            for reader in self._reads.values():
                status = await reader.trading_status(None, deadline_ns=self._deadline())
                trading = None if status.snapshot is None else status.snapshot.trading_status
                blocked = None if trading is None else bool(trading.blocking())
                locked = None if blocked is None or locked is None else locked or blocked
            modes = self._modes
            if modes is not None and locked is not None and locked != modes.trading_locked:
                # D12 is judged on the next read with the new flag; the change owes a FULL run.
                self._modes = modes.model_copy(update={"trading_locked": locked})
                self._full_owed = self._full_owed or "L-D:api-trading-status"
        if self._light_due_now("terms", now):
            self._light_due["terms"] = now + self._keys.poll_symbol_config_s * NS_PER_SECOND
            await self._reload_terms()

    async def _reload_terms(self) -> None:
        """H5-09: the signed brackets and commission of every instrument named (a !contractInfo
        push, or the symbolConfig timer), handed to the risk inputs owner with a cum-continuity
        WARN. A SYNTHETIC table is never handed on for the LIVE book (the P4 bracket rule then
        answers CALC_FAILURE there); a failed read hands nothing on (the old table ages out)."""
        keys = sorted(self._terms_keys, key=lambda k: (k.segment.value, k.symbol))
        self._terms_keys.clear()
        if self._terms is None:
            return
        for key in keys:
            reader = self._reads.get(key.segment)
            if reader is None:
                continue
            table = await reader.brackets(key, deadline_ns=self._deadline())
            snapshot = table.snapshot
            if table.outcome.data_trustworthy and snapshot is not None:
                if self._book is RiskBook.LIVE and snapshot.source is BracketSource.SYNTHETIC_PAPER:
                    self.incidents.append(f"RECON_SYNTHETIC_BRACKET_REFUSED:{key.symbol}")
                else:
                    continuous = cum_continuity_report(snapshot).continuous
                    if not continuous:
                        self.incidents.append(f"RECON_BRACKET_CUM_GAP:{key.symbol}")
                    self._terms.brackets(snapshot, continuous=continuous)
            fee = await reader.commission(key, deadline_ns=self._deadline())
            if fee.outcome.data_trustworthy and fee.snapshot is not None:
                self._terms.commission(key, fee.snapshot)

    async def account_for_entry(self) -> AccountState | None:
        """H5-04 on demand: the reconciled account a risk-increasing evaluation may use. The
        held projection serves while younger than recon.account_max_age_ms; otherwise one FULL
        run is made now (never during a ban, a 429 or an outage) and its projection served.
        None is a failed input (CALC_FAILURE upstream), never an old account. Called from the
        same task as ``tick`` (Recon is single-writer)."""
        if self._account is None:
            return None
        held = self._account.account(self._book, self._venue)
        if held is not None:
            return held
        if self._network_down or (
            self._rate is not None and (self._rate.banned() or self._rate.throttled())
        ):
            return None
        await self.full("ACCOUNT_ON_DEMAND")
        return self._account.account(self._book, self._venue)

    # --- the runs -----------------------------------------------------------------------------

    async def full(
        self, trigger: str, *, boot: bool = False, execute: bool = True
    ) -> ReconPass | None:
        """A FULL run over every segment (L-C, L-E, L-F, L-G, L-H, L-J); None when nothing may
        be read now (a ban, or no usable exchange-corrected time)."""
        return await self._run(PassKind.FULL, None, trigger, boot=boot, execute=execute)

    async def quick(
        self, keys: frozenset[InstrumentKey], trigger: str, *, execute: bool = True
    ) -> ReconPass | None:
        """A QUICK run (L-A, L-B, L-D, L-I): the instruments' three-way join and their orders by
        client id. A QUICK never proves the account (``full`` is False: account entries stay
        held until a FULL run)."""
        if not keys:
            raise ReconError("RECON_QUICK_NEEDS_KEYS")
        return await self._run(PassKind.QUICK, keys, trigger, boot=False, execute=execute)

    async def _run(
        self,
        kind: PassKind,
        keys: frozenset[InstrumentKey] | None,
        trigger: str,
        *,
        boot: bool,
        execute: bool,
    ) -> ReconPass | None:
        """H4-D6 (PLAN 7.3 UNKNOWN, M66): a pass that raises (a read port, sbox's write.status,
        anything before it is judged and settled) proved nothing, so the last consistent pass
        no longer speaks for the venue: the agreeing-read count restarts and risk-increasing
        entries are refused (RECONCILIATION_PENDING) until recon.stable_reads_required
        agreeing FULL reads. The error reaches the caller unchanged (never caught here). It owes
        a FULL run, which the next tick makes at once (a raised QUICK of L-A, L-B or a light
        poll would otherwise leave the entries refused until two periodic FULL runs; a raised
        FULL is retried on each tick as before, including an owed or account-event FULL)."""
        if self._pass_task is not None:
            raise ReconError("RECON_PASS_ALREADY_OWNED")
        self._pass_task = asyncio.current_task()
        full_streams = (
            {segment: (stream, stream.epoch) for segment, stream in self._streams.items()}
            if kind is PassKind.FULL
            else {}
        )
        if kind is PassKind.FULL:
            self._completed_full_streams = {}
        finished = False
        try:
            result = await self._run_pass(
                kind, keys, trigger, boot=boot, execute=execute, full_streams=full_streams
            )
            if kind is PassKind.FULL and result is not None:
                read_segments = _stream_full_segments(result.read)
                self._completed_full_streams = {
                    segment: captured
                    for segment, captured in full_streams.items()
                    if segment in read_segments
                }
            finished = True
        finally:
            self._position_receipt_read = None
            self._position_receipts = ()
            self._fill_receipt_read = None
            self._fill_receipts = ()
            self._pass_task = None
            if not finished:
                self._consecutive_consistent = 0
                self._full_owed = self._full_owed or "RECON_PASS_RAISED"
                self.incidents.append(f"RECON_PASS_RAISED:{kind.value}")
        return result

    async def _run_pass(  # noqa: PLR0912, PLR0915, C901 - the pass is one ordered sequence
        self,
        kind: PassKind,
        keys: frozenset[InstrumentKey] | None,
        trigger: str,
        *,
        boot: bool,
        execute: bool,
        full_streams: Mapping[ContractVenue, tuple[StreamControl, int]],
    ) -> ReconPass | None:
        if self._rate is not None and self._rate.banned():
            return None
        local = (
            self._local.local_state()
            if self._async_local is None
            else await self._async_local.read_local_state()
        )
        if (local.book, local.venue_id) != (self._book, self._venue):
            raise ReconError("RECON_LOCAL_SCOPE_REFUSED")
        started = self._now()
        full = kind is PassKind.FULL
        targets = self._relevant_keys(local) if keys is None else frozenset(keys)
        # A QUICK judges only what it read: its instruments, never the others as flat (E13
        # "never treat a failed read as empty"; an instrument not read is not covered).
        judged = local if full else _scoped_local(local, targets)
        collected = _Collected()
        early_positions = full and isinstance(self._async_local, NativeAccountPositionObservation)
        if early_positions:
            first_mode_deadline: int | None = None
            begin_domain = getattr(self._async_local, "begin_account_observation", None)
            sample_domain = getattr(self._async_local, "sample_account_observation_identity", None)
            if self._reads and callable(begin_domain):
                identity = begin_domain()
                if identity is not None and callable(sample_domain):
                    first_mode_deadline = self._deadline()
                    await sample_domain(identity, deadline_ns=first_mode_deadline)
            self._modes = await self._read_modes(
                collected, first_position_deadline=first_mode_deadline
            )
            self._modes_due_ns = started + self._keys.poll_mode_flags_s * NS_PER_SECOND
        segments: list[SegmentReads] = []
        for segment in SEGMENTS_OF[self._venue]:
            reader = self._reads.get(segment)
            if reader is None:
                continue
            segment_keys = frozenset(k for k in targets if k.segment is segment)
            if not full and not segment_keys:
                continue  # a QUICK leaves a segment it has no instrument on out of the packet
            packet = await self._segment(
                reader, judged, segment_keys, kind=kind, boot=boot, collected=collected
            )
            segments.append(packet)
        if full or self._modes is None or started >= self._modes_due_ns:
            if not early_positions:
                self._modes = await self._read_modes(collected)
                self._modes_due_ns = started + self._keys.poll_mode_flags_s * NS_PER_SECOND
            segments = [
                replace(packet, position_mode=collected.position_modes.get(packet.scope))
                for packet in segments
            ]
        if self._permissions is not None and (full or started >= self._permission_due_ns):
            self._permission_value = await self._permissions.permissions()
            self._permission_due_ns = started + self._keys.poll_mode_flags_s * NS_PER_SECOND
        observed = self._now()
        as_of = self._corrected.corrected_utc_ns()
        if as_of is None:
            self.incidents.append("RECON_CLOCK_UNUSABLE")
            return None
        if collected.banned:
            return None
        if collected.accepted == 0 and collected.transport > 0:
            self.network_lost()
            self._probe_attempt += 1
            backoff = min(PROBE_BACKOFF_MAX_S, 2 ** (self._probe_attempt - 1)) * NS_PER_SECOND
            self._probe_due_ns = (
                observed + backoff + jitter_ns(self._boot, self._probe_attempt, backoff)
            )
            return None
        recovered = self._network_down
        if recovered:
            self._network_down = False
            self._probe_attempt = 0
            if kind is PassKind.QUICK:
                self._full_owed = "NETWORK_RECOVERED"
        sent = await self._sent_bindings(judged, segments)
        coverage = (
            ("FULL",) if full else tuple(sorted(f"{k.segment.value}:{k.symbol}" for k in targets))
        )
        history = self._ordered_history(coverage, started)
        read = ReadSet(
            book=self._book,
            venue_id=self._venue,
            boot_id=self._boot,
            started_mono_ns=started,
            observed_mono_ns=observed,
            as_of_utc_ns=as_of,
            full=full,
            segments=tuple(segments),
            sbox_sent_cids=sent,
            modes=self._modes,
            permissions=self._permission_value,
        )
        base = replace(judged, previous_reads=history)
        original_source: object = self._async_local
        discoveries: tuple[RecoveredPrimary, ...] = ()
        recovery_deadline: int | None = None
        if full and isinstance(original_source, NativePrimaryObservation):
            self._fill_receipt_read = read
            self._fill_receipts = tuple(collected.fill_results)
            discoveries, recovery_deadline = await original_source.observe_recovered_primary(
                base, read
            )
            if type(recovery_deadline) is not int:
                raise ReconError("RECON_RECOVERY_DEADLINE_REFUSED")
            if discoveries:
                retained = {
                    (item.order.scope, item.order.key, item.order.order_id): item
                    for item in base.recovered
                }
                retained.update(
                    ((item.order.scope, item.order.key, item.order.order_id), item)
                    for item in discoveries
                )
                base = replace(base, recovered=tuple(retained.values()))
        state, verdicts = self._judge(base, read, full=full)
        # N13 before anything is adopted or dispatched: the candidate ids of every surviving
        # intent on an instrument D14 flags are read by id, and what they find is judged.
        orphans = _durability_bindings(verdicts)
        flagged = frozenset(binding.key for binding in orphans)
        self._n13_orphans |= orphans
        todo = frozenset(flagged | self._n13_pending)
        n13: tuple[str, ...] = ()
        found: tuple[str, ...] = ()
        if todo:
            self._n13_pending |= todo
            unresolved = frozenset(self._n13_orphans - self._n13_resolved)
            n13, observations, found, related = await self._n13(todo, unresolved, base, collected)
            # A different historical intent on the symbol is not the missing
            # parent. Keep its exact scoped orphan even after a cancel removes it.
            self._n13_resolved |= related
            self._n13_pending = {binding.key for binding in self._n13_orphans - self._n13_resolved}
            if observations:
                read = _with_lookups(read, observations, self._now())
                state, verdicts = self._judge(base, read, full=full)
        covered = targets if not full else self._relevant_keys(local) | flagged
        ended = {key for key in covered if key not in flagged and key not in self._n13_pending}
        self._n13_done = {context for context in self._n13_done if context[1] not in ended}
        self._n13_orphans = {binding for binding in self._n13_orphans if binding.key not in ended}
        self._n13_resolved = {binding for binding in self._n13_resolved if binding.key not in ended}
        self._remember(coverage, read)
        self._sequence += 1
        report_id = f"recon-{self._book.value}-{self._venue.value}-{self._boot}-{self._sequence}"
        if self._reports is not None:
            self._reports.record(
                ReportIdentity(report_id, trigger, kind.value), state, read, verdicts
            )
        self._position_receipt_read = read
        self._position_receipts = tuple(collected.position_results)
        self._fill_receipt_read = read
        self._fill_receipts = tuple(collected.fill_results)
        self._hand_void(verdicts, report_id)
        adoption_source: object = self._async_local
        if isinstance(adoption_source, AsyncNativeAdoption):
            if recovery_deadline is None:
                await adoption_source.adopt_native(state, verdicts, read)
            else:
                primary_source: object = self._async_local
                if not isinstance(primary_source, NativePrimaryObservation):
                    raise ReconError("RECON_ASYNC_LOCAL_OWNER_REFUSED")
                await primary_source.adopt_native(
                    state, verdicts, read, deadline_ns=recovery_deadline
                )
            for item in discoveries:
                client = item.order.client_id
                if item.origin == "ORIGINAL_PRIMARY" and client is not None:
                    self._n13_resolved.add(ClientBinding(item.order.scope, item.order.key, client))
            if discoveries:
                self._n13_pending = {
                    binding.key for binding in self._n13_orphans - self._n13_resolved
                }
        else:
            self._local.adopt(verdicts, read)
        if collected.algo_rows:
            self._local.adopt_algos(tuple(collected.algo_rows))
        if full:
            # The history cursors move only once the read was judged and adopted (a pass thrown
            # away for a ban, an outage or an unusable clock keeps the old window).
            for key, cursor in collected.cursors.items():
                self._cursor_ms[key] = max(self._cursor_ms.get(key, 0), cursor)
            for segment, cursor in collected.income_since.items():
                self._income_since_ms[segment] = max(self._income_since_ms.get(segment, 0), cursor)
        quarantine_effects = self._step_quarantines(
            local, read, observed, None if full else targets
        )
        repairs: tuple[RepairOutcome, ...] = ()
        if execute and self._repairs is not None:
            repairs = await self._repairs.execute(verdicts, read, trigger=report_id)
            for cid, effect in quarantine_effects:
                if effect != QuarantineEffect.ADOPT_AND_VERIFY.value:
                    continue
                late = next((q for q in local.quarantines if q.binding.client_id == cid), None)
                if late is not None:
                    # Q04: the late order is adopted by its client id and its protection verified.
                    repairs = (
                        *repairs,
                        await self._repairs.adopt_and_verify(late.binding.scope, late.binding.key),
                    )
        closures = self._closures(state, read, collected.liquidations)
        changes = (
            ("BELIEF_CORRECTED",)
            if closures
            or any(
                effect == QuarantineEffect.ADOPT_AND_VERIFY.value
                for _, effect in quarantine_effects
            )
            or any(
                v.kind in {ReconKind.DRIFT, ReconKind.MISMATCH} and v.rule is not DriftRule.D3
                for v in verdicts.verdicts
            )
            else ()
        )
        result = ReconPass(
            kind,
            trigger,
            report_id,
            read,
            verdicts,
            repairs,
            n13,
            closures,
            changes,
            quarantine_effects,
            found,
        )
        self._settle(
            result,
            observed,
            full=full,
            recovered=recovered,
            targets=targets,
            full_streams=full_streams,
        )
        self._project(state, read, verdicts)
        self.passes.append(result)
        return result

    def _judge(
        self, local: ReconLocalState, read: ReadSet, *, full: bool
    ) -> tuple[ReconLocalState, ReconVerdicts]:
        """recon_model.compare of the packet, with the resolve horizon of what it leaves
        unresolved: the earliest moment any instrument it blocks was first seen blocked (by a
        pass of any kind, L-B), and for a FULL run's account hold the first unresolved FULL.
        The horizon is decided from the read itself, so an instrument that resolves is never
        halted for an older episode of another one."""
        state = replace(local, unresolved_since_mono_ns=None)
        verdicts = compare(state, read, self._policy)
        since = [
            self._frozen[key]
            for key in verdicts.blocked_keys
            if key in self._frozen and self._frozen[key] <= read.observed_mono_ns
        ]
        account = self._unresolved_since
        if (
            full
            and verdicts.account_entry_hold
            and account is not None
            and account <= read.observed_mono_ns
        ):
            since.append(account)
        if not since:
            return state, verdicts
        state = replace(local, unresolved_since_mono_ns=min(since))
        return state, compare(state, read, self._policy)

    def _capture_fill_receipt(
        self,
        reader: "VenueReads",
        result: VenueResult[tuple[VenueFill, ...]],
        collected: _Collected,
    ) -> None:
        source: object = self._async_local
        if isinstance(source, FillReceptionCapture):
            receipt = source.capture_fills(reader, result)
            collected.fill_results.append((reader, result, receipt))

    def fill_receipts(
        self, read: ReadSet
    ) -> tuple[tuple["VenueReads", VenueResult[tuple[VenueFill, ...]], object], ...]:
        """Keep exact responses available only inside this same active read/task."""
        if (
            self._pass_task is None
            or asyncio.current_task() is not self._pass_task
            or read is not self._fill_receipt_read
        ):
            raise ReconError("RECON_FILL_RECEIPT_OWNER_REFUSED")
        return self._fill_receipts

    def _capture_position_receipt(
        self,
        reader: "VenueReads",
        result: VenueResult[tuple[VenuePosition, ...]],
        collected: _Collected,
    ) -> None:
        # Synchronous: no further read/await can retire this adapter response
        # before its genuine projection consumes the native supplement.
        projection: object = self._projection
        receipt = (
            projection.capture_positions(reader, result)
            if isinstance(projection, PositionFactsCapture)
            else None
        )
        collected.position_results.append((reader, result, receipt))

    def position_receipts(
        self, read: ReadSet
    ) -> tuple[tuple["VenueReads", VenueResult[tuple[VenuePosition, ...]], object], ...]:
        """Return original responses only inside the same actual pass/task.

        These are observations, not account/adoption authority. An equal cloned
        ReadSet, another task or a completed pass cannot borrow their lineage.
        """
        if (
            self._pass_task is None
            or asyncio.current_task() is not self._pass_task
            or read is not self._position_receipt_read
        ):
            raise ReconError("RECON_POSITION_RECEIPT_OWNER_REFUSED")
        return self._position_receipts

    def _hand_void(self, verdicts: ReconVerdicts, report_id: str) -> None:
        """D5 WITHDRAW / D13 funds access: the durable LiveAuthorization void goes to the
        authority (journalled there before it takes effect), once per latched episode."""
        if not verdicts.void_live_authorization or self._void_handed:
            return
        reason = next(
            (
                v.table_row
                for v in verdicts.verdicts
                if v.rule in {DriftRule.D5, DriftRule.D13} and v.kind is ReconKind.MISMATCH
            ),
            "WITHDRAWAL_PERMISSION_DETECTED",
        )
        if self._live_void is None:
            self.incidents.append(f"RECON_LIVE_VOID_UNWIRED:{reason}")
        else:
            self._live_void.void(venue_id=self._venue, report_id=report_id, reason=reason)
        self._void_handed = True

    def _step_quarantines(
        self,
        local: ReconLocalState,
        read: ReadSet,
        observed: int,
        covered: frozenset[InstrumentKey] | None,
    ) -> tuple[tuple[str, str], ...]:
        """L-I (RC-Q03/Q04/Q06): every quarantine this read covers is stepped by it (a QUICK
        covers only its instruments); a quarantine of an earlier boot restarts its whole window
        at the first FULL read of this boot."""
        effects: list[tuple[str, str]] = []
        updated: list[Quarantine] = []
        for q in local.quarantines:
            if covered is not None and q.binding.key not in covered:
                updated.append(q)
                continue
            if q.boot_id != self._boot:
                updated.append(restart_quarantine(q, read) if read.full else q)
                continue
            if read.started_mono_ns < q.period_started_mono_ns or (
                q.last_observed_mono_ns is not None
                and read.observed_mono_ns <= q.last_observed_mono_ns
            ):
                updated.append(q)
                continue
            stepped, done = quarantine_step(q, read, observed, self._policy)
            updated.append(stepped)
            effects.extend((q.binding.client_id, effect.value) for effect in done)
            if QuarantineEffect.HALT in done:
                self._quarantine_halt = True
                self.incidents.append(f"RECON_QUARANTINE_HALT:{q.binding.client_id}")
            if QuarantineEffect.ADOPT_AND_VERIFY in done:
                self.incidents.append(f"RECON_LATE_ORDER_ADOPTED:{q.binding.client_id}")
        if tuple(updated) != local.quarantines:
            self._local.update_quarantines(tuple(updated))
        self._quarantined = frozenset(q.binding.key for q in updated if q.entry_hold)
        return tuple(effects)

    def _closures(
        self,
        local: ReconLocalState,
        read: ReadSet,
        liquidations: Mapping[ContractVenue, tuple[VenueFill, ...]],
    ) -> tuple[tuple[str, str], ...]:
        """Every open own trade whose instrument this read covered (positions and fills both
        complete) and found flat, classified by its reducing fills and the forceOrders window."""
        found = []
        for trade in local.trades:
            if trade.state is TradeState.CLOSED or trade.scope.book is not self._book:
                continue
            packet = read.segment(trade.scope)
            if packet is None:
                continue
            positions, fills = packet.positions, packet.fills
            if (
                positions is None
                or fills is None
                or not positions.complete
                or not fills.complete
                or positions.result.snapshot is None
                or fills.result.snapshot is None
            ):
                continue
            held = next((p for p in positions.result.snapshot if p.key == trade.key), None)
            if held is not None and held.signed_quantity != 0:
                continue
            rows = list(fills.result.snapshot)
            seen = {(row.key, row.trade_id) for row in rows}
            rows.extend(
                row
                for row in liquidations.get(trade.scope.segment, ())
                if (row.key, row.trade_id) not in seen
            )
            found.append((trade.trade_id, classify_closure(trade, tuple(rows))))
        return tuple(found)

    def _ordered_history(self, coverage: tuple[str, ...], started: int) -> tuple[ReadSet, ...]:
        rows = self._history.get(coverage)
        if not rows:
            return ()
        kept: list[ReadSet] = []
        last = -1
        for row in rows:
            if row.boot_id != self._boot or row.started_mono_ns <= last:
                kept = []
            kept.append(row)
            last = row.observed_mono_ns
        # recon_model refuses a packet that starts before the previous one ended.
        return tuple(row for row in kept if row.observed_mono_ns < started)

    def _remember(self, coverage: tuple[str, ...], read: ReadSet) -> None:
        keep = max(1, self._keys.stable_reads_required - 1)
        self._history.setdefault(coverage, deque(maxlen=keep)).append(read)

    def _settle(  # noqa: C901, PLR0912, PLR0915 - one branch per loop the pass closes
        self,
        result: ReconPass,
        observed: int,
        *,
        full: bool,
        recovered: bool,
        targets: frozenset[InstrumentKey],
        full_streams: Mapping[ContractVenue, tuple[StreamControl, int]],
    ) -> None:
        verdicts = result.verdicts
        # N6 / L-B: a freeze from a pass of any kind holds until a later read of that
        # instrument clears it (a FULL covers every instrument; a QUICK only its own).
        if full:
            self._frozen = {k: self._frozen.get(k, observed) for k in verdicts.blocked_keys}
        else:
            for key in targets - verdicts.blocked_keys:
                self._frozen.pop(key, None)
            for key in verdicts.blocked_keys:
                self._frozen.setdefault(key, observed)
        if verdicts.halted:
            self._halt_latched = True
            self._latched_ns = observed
        if RiskCode.WITHDRAWAL_PERMISSION_DETECTED in verdicts.ntc:
            self._withdrawal_latched = True
            self._halt_latched = True
            self._latched_ns = observed
        if full:
            if verdicts.account_entry_hold:
                if self._unresolved_since is None:
                    self._unresolved_since = observed
            else:
                self._unresolved_since = None
            self._last = result
            if result.consistent:
                self._consecutive_consistent += 1
            else:
                self._consecutive_consistent = 0
            self._schedule(Loop.PERIODIC_FULL, self._keys.periodic_full_s, observed)
            deadline = (
                None
                if self._unresolved_since is None or self._halt_latched
                else self._unresolved_since + self._policy.max_resolve_ns
            )
            if deadline is not None and deadline > observed:
                # An account hold (D5, D8 ...) is judged again at recon.max_resolve_s (HALTED
                # then if still unresolved), not only at the next periodic FULL run.
                self._due[Loop.PERIODIC_FULL] = min(self._due[Loop.PERIODIC_FULL], deadline)
            self._due.setdefault(
                Loop.LIGHT_POLL, observed + self._light_interval_s() * NS_PER_SECOND
            )
            for name, seconds in (
                ("balance", self._keys.poll_balance_s),
                ("config", self._keys.poll_symbol_config_s),
                ("status", self._keys.poll_api_trading_status_s),
            ):
                self._light_due.setdefault(name, observed + seconds * NS_PER_SECOND)
            self._remember_account(result.read)
            gap_closed = False
            read_segments = _stream_full_segments(result.read)
            for segment in tuple(self._stale):
                stream = self._streams.get(segment)
                epoch = self._gap_epochs.get(segment)
                if stream is None:
                    self._stale.discard(segment)
                    gap_closed = True
                elif (
                    epoch is not None
                    and (captured := full_streams.get(segment)) is not None
                    and captured[0] is stream
                    and captured[1] == epoch
                    and segment in read_segments
                    and stream.release(epoch)
                ):
                    # This FULL began in this exact stream epoch; buffered events may flow.
                    self._stale.discard(segment)
                    self._gap_epochs.pop(segment, None)
                    gap_closed = True
            if gap_closed or recovered:
                self._hold_until_ns = observed + self._keys.net_recover_hold_s * NS_PER_SECOND
                self._consecutive_consistent = 1 if result.consistent else 0
        elif self._last is None:
            self._last = result
        if self._frozen:
            due = self._due.get(Loop.INDETERMINATE)
            if due is None or due <= observed:
                self._due[Loop.INDETERMINATE] = (
                    observed + self._keys.indeterminate_recheck_ms * NS_PER_MS
                )
        else:
            self._due.pop(Loop.INDETERMINATE, None)
        local_quarantined = any(
            v.table_row.startswith("RC-Q")
            for v in verdicts.verdicts
            if v.kind is not ReconKind.MATCH
        )
        if local_quarantined:
            self._schedule(Loop.QUARANTINE, self._keys.absent_recheck_s, observed)

    def _remember_account(self, read: ReadSet) -> None:
        """The balances and symbol configs of a FULL read: the L-D light polls' baseline."""
        balances: dict[tuple[ContractVenue, str], Decimal] = {}
        configs: dict[tuple[InstrumentKey, str], tuple[object, object]] = {}
        for packet in read.segments:
            rows = packet.balances
            if rows is not None and rows.complete and rows.result.snapshot is not None:
                for row in rows.result.snapshot:
                    balances[(packet.scope.segment, row.asset)] = row.wallet_balance
            settings = packet.configs
            if settings is not None and settings.complete and settings.result.snapshot is not None:
                for config in settings.result.snapshot:
                    if config.key is not None:
                        configs[(config.key, config.kind.value)] = (
                            config.leverage,
                            config.margin_type,
                        )
        self._full_balances = balances
        self._full_configs = configs

    def _project(self, local: ReconLocalState, read: ReadSet, verdicts: ReconVerdicts) -> None:
        if self._account is None or self._projection is None or not read.full:
            return
        facts = self._projection.facts(read)
        if facts is None:
            self._account.forget(self._book, self._venue)
            return
        try:
            projection: AccountProjection = build_account_state(
                local, read, facts, verdicts, policy=self._policy
            )
        except ValueError as error:
            self.incidents.append(f"RECON_PROJECTION_REFUSED:{error}")
            self._account.forget(self._book, self._venue)
            return
        self._account.update(self._book, self._venue, projection, read.observed_mono_ns)

    # --- one segment's read packet ------------------------------------------------------------

    def _deadline(self) -> int:
        return self._now() + READ_DEADLINE_MS * NS_PER_MS

    def _capture[T](
        self,
        scope: VenueScope,
        result: VenueResult[tuple[T, ...]],
        collected: _Collected,
        *,
        since_ms: int | None = None,
        cursor: str | None = None,
    ) -> CapturedRead[tuple[T, ...]]:
        result = _dedupe(result)
        outcome = result.outcome
        if outcome.rule == NO_READ_NEEDED:
            pass  # nothing to read on this segment: proof of nothing about the link
        elif outcome.data_trustworthy and result.snapshot is not None:
            collected.accepted += 1
        elif outcome.stop_all_requests:
            collected.banned = True
        elif _transport(outcome):
            collected.transport += 1
        complete = outcome.data_trustworthy and result.snapshot is not None
        return CapturedRead(
            scope,
            self._now(),
            result,
            complete=complete,
            since_exchange_ms=since_ms,
            cursor=cursor,
        )

    async def _combined[T](
        self,
        reads: list[VenueResult[tuple[T, ...]]],
    ) -> VenueResult[tuple[T, ...]]:
        if not reads:
            return VenueResult(ClassifiedOutcome(OutcomeClass.ACCEPTED, NO_READ_NEEDED), ())
        rows: list[T] = []
        receipts = tuple(receipt for result in reads for receipt in result.clock_receipts)
        for result in reads:
            if not result.outcome.data_trustworthy or result.snapshot is None:
                return VenueResult(result.outcome, None, clock_receipts=receipts)
            rows.extend(result.snapshot)
        return VenueResult(_accepted(), tuple(rows), clock_receipts=receipts)

    def _lag_horizon_ms(self) -> int:
        """How far back every FULL window re-reads (CURSOR_OVERLAP_MS): at least the resolve
        horizon, so a row lagging less than recon.max_resolve_s is never skipped."""
        return max(CURSOR_OVERLAP_MS, self._keys.max_resolve_s * 1000)

    def _since_ms(self, key: InstrumentKey, now_ms: int, local: ReconLocalState) -> int:
        """The history window of one instrument: from its cursor, and for a quarantined entry
        from the quarantine's own fill cursor at its send (RC-Q03: the window must cover the
        send, so a late order or fill can be seen; a narrower window proves nothing)."""
        floor = now_ms - HISTORY_WINDOW_MS
        start = self._cursor_ms.get(key, self._history_start_ms)
        if start is None:
            start = now_ms - DAY_MS
        for q in local.quarantines:
            if q.binding.key != key or not q.entry_hold:
                continue
            start = min(start, q.sent_exchange_ms)
            if q.pre_fill_cursor.isdigit():
                start = min(start, int(q.pre_fill_cursor))
        return max(floor, start)

    async def _segment(  # noqa: C901, PLR0912, PLR0915 - the read packet is one ordered list
        self,
        reader: "VenueReads",
        local: ReconLocalState,
        keys: frozenset[InstrumentKey],
        *,
        kind: PassKind,
        boot: bool,
        collected: _Collected,
    ) -> SegmentReads:
        scope = reader.scope
        full = kind is PassKind.FULL
        # Startup reads both stores unfiltered (weight 40 each, PLAN 7.6 S5); a FULL run beyond
        # recon.unfiltered_reads_above_symbols held symbols too; otherwise one read per symbol.
        unfiltered = full and (boot or len(keys) > self._keys.unfiltered_reads_above_symbols)
        ordered = sorted(keys, key=lambda k: k.symbol)
        if unfiltered:
            orders_result = await reader.working_orders(None, deadline_ns=self._deadline())
            algos_result = await reader.working_algos(None, deadline_ns=self._deadline())
        else:
            orders_result = await self._combined(
                [await reader.working_orders(k, deadline_ns=self._deadline()) for k in ordered]
            )
            algos_result = await self._combined(
                [await reader.working_algos(k, deadline_ns=self._deadline()) for k in ordered]
            )
        orders = self._capture(scope, orders_result, collected)
        algos = self._capture(scope, algos_result, collected)
        if full:
            position_deadline = self._deadline()
            try:
                positions_result = await reader.positions(None, deadline_ns=position_deadline)
            except CompletedPositionReadCancelled as cancelled:
                positions_result = cancelled.result
                self._capture_position_receipt(reader, positions_result, collected)
                positions = self._capture(scope, positions_result, collected)
                cancelled_source: object = self._async_local
                if (
                    isinstance(cancelled_source, NativeAccountPositionObservation)
                    and self._now() < position_deadline
                ):
                    await cancelled_source.observe_account_positions(
                        reader,
                        positions,
                        collected.position_modes.get(scope),
                        algos,
                        local,
                        deadline_ns=position_deadline,
                    )
                raise
            self._capture_position_receipt(reader, positions_result, collected)
            positions = self._capture(scope, positions_result, collected)
            position_source: object = self._async_local
            if isinstance(position_source, NativeAccountPositionObservation):
                await position_source.observe_account_positions(
                    reader,
                    positions,
                    collected.position_modes.get(scope),
                    algos,
                    local,
                    deadline_ns=position_deadline,
                )
        else:
            original_positions = []
            for key in ordered:
                original_result = await reader.positions(key, deadline_ns=self._deadline())
                self._capture_position_receipt(reader, original_result, collected)
                original_positions.append(original_result)
            positions_result = await self._combined(original_positions)
            positions = self._capture(scope, positions_result, collected)
        if positions_result.snapshot is not None and positions_result.outcome.data_trustworthy:
            for row in positions_result.snapshot:
                collected.positions[row.key] = row
        corrected = self._corrected.corrected_utc_ns()
        now_ms = (corrected if corrected is not None else 0) // NS_PER_MS
        history_keys = (
            ordered
            if not full
            else sorted(
                keys | {k for k in collected.positions if k.segment is scope.segment},
                key=lambda k: k.symbol,
            )
        )
        fills_reads: list[VenueResult[tuple[VenueFill, ...]]] = []
        history_reads: list[VenueResult[tuple[VenueOrder, ...]]] = []
        algo_reads: list[VenueResult[tuple[VenueAlgo, ...]]] = []
        forced_reads: list[VenueResult[tuple[VenueFill, ...]]] = []
        algo_history: list[VenueAlgo] = []
        earliest: int | None = None
        for key in history_keys:
            since = self._since_ms(key, now_ms, local)
            earliest = since if earliest is None else min(earliest, since)
            fills_reads.append(
                await reader.fills_since(key, since, until_ms=None, deadline_ns=self._deadline())
            )
            # Capture the actual return before a history read or another await
            # can turn its later completion time into a renewed first-fill time.
            self._capture_fill_receipt(reader, fills_reads[-1], collected)
            history_reads.append(
                await reader.orders_since(key, since, until_ms=None, deadline_ns=self._deadline())
            )
            if full:
                # L-E / S5: allAlgoOrders and forceOrders over the same window (7.2, 7.6).
                algo_window = await reader.algos_since(
                    key, since, until_ms=None, deadline_ns=self._deadline()
                )
                algo_reads.append(algo_window)
                if algo_window.outcome.data_trustworthy and algo_window.snapshot is not None:
                    algo_history.extend(algo_window.snapshot)
                forced = await reader.liquidations_since(
                    key, since, until_ms=None, deadline_ns=self._deadline()
                )
                forced_reads.append(forced)
                if forced.outcome.data_trustworthy and forced.snapshot is not None:
                    collected.liquidations[scope.segment] = (
                        *collected.liquidations.get(scope.segment, ()),
                        *forced.snapshot,
                    )
        fills = self._capture(
            scope,
            await self._combined(fills_reads),
            collected,
            since_ms=earliest,
            cursor=None if earliest is None else str(earliest),
        )
        all_orders = self._capture(
            scope, await self._combined(history_reads), collected, since_ms=earliest
        )
        all_algos: CapturedRead[tuple[VenueAlgo, ...]] | None = None
        force_orders: CapturedRead[tuple[VenueFill, ...]] | None = None
        balances: CapturedRead[tuple[VenueBalance, ...]] | None = None
        configs: CapturedRead[tuple[VenueConfig, ...]] | None = None
        income: CapturedRead[tuple[VenueIncome, ...]] | None = None
        if full:
            # H4-D1: the allAlgoOrders and forceOrders windows travel with the packet, so a
            # failed one is judged (UNKNOWN) instead of being only counted.
            all_algos = self._capture(
                scope, await self._combined(algo_reads), collected, since_ms=earliest
            )
            force_orders = self._capture(
                scope, await self._combined(forced_reads), collected, since_ms=earliest
            )
            balances = self._capture(
                scope, await reader.balances(deadline_ns=self._deadline()), collected
            )
            config_reads: list[VenueResult[tuple[VenueConfig, ...]]] = []
            for key in history_keys:
                single = await reader.symbol_config(key, deadline_ns=self._deadline())
                config_reads.append(
                    VenueResult(
                        single.outcome, None if single.snapshot is None else (single.snapshot,)
                    )
                )
            configs = self._capture(scope, await self._combined(config_reads), collected)
            start = self._income_since_ms.get(scope.segment, self._history_start_ms)
            income_since = max(
                now_ms - DAY_MS if start is None else start, now_ms - HISTORY_WINDOW_MS
            )
            income = self._capture(
                scope,
                await reader.income_window(income_since, now_ms, deadline_ns=self._deadline()),
                collected,
                since_ms=income_since,
            )
        by_id = await self._by_id(reader, local, keys if not full else None, collected)
        await self._algo_lookups(
            reader, local, keys if not full else None, algos, algo_history, collected
        )
        if full:
            # Proposed only: ``_run`` moves the cursors after the read is judged and adopted.
            # H4-D2: each cursor moves only past its own complete reads: the instruments' over
            # userTrades, allOrders, allAlgoOrders and forceOrders, this segment's income over
            # its own income read (never over another segment's).
            cursor = max(0, now_ms - self._lag_horizon_ms())
            window = (fills, all_orders, all_algos, force_orders)
            if all(row is not None and row.complete for row in window):
                for key in history_keys:
                    collected.cursors[key] = cursor
            if income is not None and income.complete:
                collected.income_since[scope.segment] = cursor
        events: tuple[AccountEvent, ...] = ()
        if full:
            events = tuple(self._account_events.pop(scope.segment, ()))
        return SegmentReads(
            scope=scope,
            account_events=events,
            orders=orders,
            algos=algos,
            positions=positions,
            fills=fills,
            all_orders=all_orders,
            balances=balances,
            configs=configs,
            income=income,
            all_algos=all_algos,
            force_orders=force_orders,
            by_id=by_id,
        )

    async def _algo_lookups(
        self,
        reader: "VenueReads",
        local: ReconLocalState,
        keys: frozenset[InstrumentKey] | None,
        algos: CapturedRead[tuple[VenueAlgo, ...]],
        history: list[VenueAlgo],
        collected: _Collected,
    ) -> None:
        """S6 "resolve every UNKNOWN by id" for stops: every own algo that is not terminal in
        the journal and is missing from a complete open algo read is read by its client id (and
        looked for in the allAlgoOrders window). A row that left the open store (triggered,
        finished, cancelled, expired) is handed to the OMS (``adopt_algos``); a failed lookup
        hands nothing on and the stop stays UNKNOWN."""
        scope = reader.scope
        working = (
            None
            if not algos.complete or algos.result.snapshot is None
            else {(row.key, row.client_id) for row in algos.result.snapshot}
        )
        if working is None:
            return
        windows = {(row.key, row.client_id): row for row in history}
        for algo in local.algos:
            request = algo.request
            if request.scope != scope or algo.state in _ALGO_DONE:
                continue
            if keys is not None and request.key not in keys:
                continue
            identity = (request.key, request.client_id)
            if identity in working:
                continue
            result = await reader.algo_by_client_id(
                request.key, request.client_id, deadline_ns=self._deadline()
            )
            self._count(result, collected)
            row = (
                result.snapshot
                if result.outcome.data_trustworthy and result.snapshot is not None
                else windows.get(identity)
            )
            if row is not None and row.status not in _ALGO_WORKING:
                collected.algo_rows.append(row)

    def _count(self, result: VenueResult[object], collected: _Collected) -> None:
        outcome = result.outcome
        if outcome.data_trustworthy and result.snapshot is not None:
            collected.accepted += 1
        elif outcome.stop_all_requests:
            collected.banned = True
        elif _transport(outcome):
            collected.transport += 1

    async def _by_id(
        self,
        reader: "VenueReads",
        local: ReconLocalState,
        keys: frozenset[InstrumentKey] | None,
        collected: _Collected,
    ) -> tuple[ReadObservation[VenueOrder], ...]:
        """Every order of ours that is not terminal, read by its own client id (RC-Q, S6: an
        UNKNOWN is resolved by id, together with the fills and the history of its symbol, so
        ABSENT is decided by every read, never by one "not found")."""
        scope = reader.scope
        rows: list[ReadObservation[VenueOrder]] = []
        seen: set[tuple[InstrumentKey, str]] = set()
        for order in local.orders:
            if order.scope != scope or order.state in TERMINAL:
                continue
            if keys is not None and order.key not in keys:
                continue
            identity = (order.key, order.client_id)
            if identity in seen:
                continue
            try:
                ClientBinding(scope, order.key, order.client_id)
            except ValueError:
                continue
            seen.add(identity)
            result = await reader.order_by_client_id(
                order.key, order.client_id, deadline_ns=self._deadline()
            )
            if result.outcome.data_trustworthy:
                collected.accepted += 1
            rows.append(
                ReadObservation(
                    scope, order.key, order.family, order.client_id, self._now(), result
                )
            )
        for q in local.quarantines:
            # RC-Q03: a quarantined entry is looked up by its own id on every read of it.
            binding = q.binding
            identity = (binding.key, binding.client_id)
            if binding.scope != scope or not q.entry_hold or identity in seen:
                continue
            if keys is not None and binding.key not in keys:
                continue
            seen.add(identity)
            result = await reader.order_by_client_id(
                binding.key, binding.client_id, deadline_ns=self._deadline()
            )
            rows.append(
                ReadObservation(
                    scope, binding.key, q.family, binding.client_id, self._now(), result
                )
            )
        return tuple(rows)

    async def _read_modes(
        self, collected: _Collected, *, first_position_deadline: int | None = None
    ) -> AccountModes | None:
        """dualSidePosition, multiAssetsMargin and the API trading lock of every segment; one
        unknown flag leaves that mode unknown (D8, D12: never assumed)."""
        one_way: bool | None = True
        single: bool | None = True
        locked: bool | None = False
        if not self._reads:
            return None
        for reader in self._reads.values():
            deadline = (
                self._deadline() if first_position_deadline is None else first_position_deadline
            )
            first_position_deadline = None
            position = await reader.position_mode(deadline_ns=deadline)
            mode_rows = () if position.snapshot is None else (position.snapshot,)
            collected.position_modes[reader.scope] = CapturedRead(
                reader.scope,
                self._now(),
                VenueResult(
                    position.outcome, mode_rows or None, clock_receipts=position.clock_receipts
                ),
                complete=position.outcome.data_trustworthy and position.snapshot is not None,
            )
            asset = await reader.asset_mode(deadline_ns=self._deadline())
            status = await reader.trading_status(None, deadline_ns=self._deadline())
            for result in (position, asset, status):
                if result.outcome.data_trustworthy:
                    collected.accepted += 1
            dual = None if position.snapshot is None else position.snapshot.dual_side_position
            multi = None if asset.snapshot is None else asset.snapshot.multi_assets_margin
            trading = None if status.snapshot is None else status.snapshot.trading_status
            one_way = None if dual is None or one_way is None else one_way and not dual
            single = None if multi is None or single is None else single and not multi
            blocked = None if trading is None else bool(trading.blocking())
            locked = None if blocked is None or locked is None else locked or blocked
        return AccountModes(one_way=one_way, single_asset_ok=single, trading_locked=locked)

    async def _sent_bindings(
        self, local: ReconLocalState, segments: list[SegmentReads]
    ) -> frozenset[ClientBinding]:
        """E13/AMENDMENT 5: before D14 is decided, every guard-minted (gps, gfl, gfd) client id
        with no journal row is asked of sbox's write.status; only a SENT answer binds it.

        H4-D3: the ids are taken from every complete read of the packet, not only the open
        stores: a gfl or gfd reduce-only close fills at once and is seen only in userTrades and
        allOrders (allAlgoOrders for a guard algo), and its fills explain D2 only once sbox has
        said SENT (AMENDMENT 5 section 5 E3). Each binding is asked once per pass."""
        if self._sent_status is None:
            return frozenset()
        journal = {(b.scope, b.key, b.client_id) for b in local.journal_clients}
        found: set[ClientBinding] = set()
        asked: set[ClientBinding] = set()
        for packet in segments:
            rows: list[VenueOrder | VenueAlgo | VenueFill] = []
            for read in (
                packet.orders,
                packet.algos,
                packet.all_orders,
                packet.all_algos,
                packet.fills,
            ):
                snapshot = None if read is None else read.result.snapshot
                if read is not None and read.complete and snapshot is not None:
                    rows.extend(snapshot)
            for row in rows:
                cid = row.client_id
                if cid is None or classify_client_id(cid) is not Ownership.OWN:
                    continue
                if ClientIdRole(cid[:3]) not in _GUARD_ROLES:
                    continue
                if (packet.scope, row.key, cid) in journal:
                    continue
                try:
                    binding = ClientBinding(packet.scope, row.key, cid)
                except ValueError:
                    continue
                if binding in asked:
                    continue
                asked.add(binding)
                if await self._sent_status.sent(binding) is True:
                    found.add(binding)
        return frozenset(found)

    async def _n13(  # noqa: C901, PLR0912, PLR0915 -- One bounded candidate/read/identity join.
        self,
        keys: frozenset[InstrumentKey],
        orphans: frozenset[ClientBinding],
        local: ReconLocalState,
        collected: _Collected,
    ) -> tuple[
        tuple[str, ...],
        tuple[ReadObservation[VenueOrder], ...],
        tuple[str, ...],
        frozenset[ClientBinding],
    ]:
        """Sweep each surviving context once per D14 episode, resolve only related CIDs.

        A completed family on the same symbol is not proof about another orphan.
        PRIMARY targets need current durable IntentExposure membership; reducing
        and stop targets must equal the CID derived from their surviving parent.
        """
        queried: list[str] = []
        observations: list[ReadObservation[VenueOrder]] = []
        found: list[str] = []
        related: set[ClientBinding] = set()
        completed: set[tuple[VenueScope, InstrumentKey, ContractFamily, str]] = set()
        letter = _BOOKS[self._book]
        survivors = (
            self._local.surviving_intents()
            if self._async_local is None
            else await self._async_local.read_surviving_intents()
        )
        for context in survivors:
            scope, key, family, intent = context
            if key not in keys or scope.book is not self._book:
                continue
            reader = self._reads.get(key.segment)
            if reader is None or reader.scope != scope:
                continue
            sweep = context not in self._n13_done
            targets = frozenset(
                binding for binding in orphans if (binding.scope, binding.key) == (scope, key)
            )
            roles = {binding.role for binding in targets}
            matched: set[ClientBinding] = set()
            complete = True
            for attempt in range(self._keys.reduce_only_attempts + 1):
                for purpose, role, slice_ in _REDUCE_ONLY_CANDIDATES:
                    if not sweep and role not in roles:
                        continue
                    dispatch = DispatchKey(intent, purpose, attempt, slice_)
                    cid = client_id(dispatch, role, letter, key.segment, attempt)
                    binding = ClientBinding(scope, key, cid)
                    if not sweep and binding not in targets:
                        continue
                    result = await reader.order_by_client_id(key, cid, deadline_ns=self._deadline())
                    queried.append(cid)
                    self._count(result, collected)
                    row = result.snapshot
                    if not result.outcome.data_trustworthy or row is None:
                        complete &= result.outcome.outcome_class is OutcomeClass.STATE_CONFLICT
                        continue
                    if (row.scope, row.key, row.client_id, row.family) == (scope, key, cid, family):
                        found.append(cid)
                        observations.append(
                            ReadObservation(scope, key, family, cid, self._now(), result)
                        )
                        matched.add(binding)
                    else:
                        complete = False
                        self.incidents.append(f"RECON_N13_BINDING_MISMATCH:{cid}")
                if not sweep and ClientIdRole.STP not in roles:
                    continue
                stop = DispatchKey(intent, DispatchPurpose.PROTECT_STOP, attempt, 0)
                stop_cid = client_id(stop, ClientIdRole.STP, letter, key.segment, attempt)
                stop_binding = ClientBinding(scope, key, stop_cid)
                if not sweep and stop_binding not in targets:
                    continue
                algo = await reader.algo_by_client_id(key, stop_cid, deadline_ns=self._deadline())
                queried.append(stop_cid)
                self._count(algo, collected)
                row_algo = algo.snapshot
                if not algo.outcome.data_trustworthy or row_algo is None:
                    complete &= algo.outcome.outcome_class is OutcomeClass.STATE_CONFLICT
                    continue
                if (row_algo.scope, row_algo.key, row_algo.client_id, row_algo.family) != (
                    scope,
                    key,
                    stop_cid,
                    family,
                ):
                    complete = False
                    self.incidents.append(f"RECON_N13_BINDING_MISMATCH:{stop_cid}")
                    continue
                found.append(stop_cid)
                matched.add(stop_binding)
                if row_algo.status not in _ALGO_WORKING:
                    collected.algo_rows.append(row_algo)
            # This is the dispatch owner's exact current membership, never an
            # intent guessed from a prefix, a price or an unrelated old family.
            primary = {
                binding
                for exposure in local.intent_exposures
                if (exposure.scope, exposure.key, exposure.intent_id) == (scope, key, intent)
                for binding in targets
                if binding.client_id in exposure.client_ids
            }
            for binding in sorted(primary, key=lambda item: item.client_id):
                cid = binding.client_id
                result = await reader.order_by_client_id(key, cid, deadline_ns=self._deadline())
                queried.append(cid)
                self._count(result, collected)
                row = result.snapshot
                if not result.outcome.data_trustworthy or row is None:
                    complete = False
                    continue
                if (row.scope, row.key, row.client_id, row.family) != (scope, key, cid, family):
                    complete = False
                    self.incidents.append(f"RECON_N13_BINDING_MISMATCH:{cid}")
                    continue
                found.append(cid)
                observations.append(ReadObservation(scope, key, family, cid, self._now(), result))
                matched.add(binding)
            if complete:
                completed.add(context)
                related |= matched
        # No partial cache publication on an exception or cancellation above.
        self._n13_done.update(completed)
        return tuple(queried), tuple(observations), tuple(found), frozenset(related)


def _scoped_local(local: ReconLocalState, keys: frozenset[InstrumentKey]) -> ReconLocalState:
    """A QUICK's view of the journal: only the instruments it reads. The balance, config and
    funding expectations are FULL-only reads, so a QUICK does not judge them at all."""
    return replace(
        local,
        orders=tuple(o for o in local.orders if o.key in keys),
        algos=tuple(a for a in local.algos if a.request.key in keys),
        trades=tuple(t for t in local.trades if t.key in keys),
        positions=tuple(p for p in local.positions if p.key in keys),
        tracked_keys=local.tracked_keys & keys,
        held_keys=local.held_keys & keys,
        expected_pools=(),
        expected_configs=(),
        stop_facts=tuple(f for f in local.stop_facts if f.key in keys),
        liquidation=tuple(f for f in local.liquidation if f.key in keys),
        funding=(),
        contracts=tuple(f for f in local.contracts if f.key in keys),
        quarantines=tuple(q for q in local.quarantines if q.binding.key in keys),
        take_profit_requirements=tuple(r for r in local.take_profit_requirements if r.key in keys),
        intent_exposures=tuple(e for e in local.intent_exposures if e.key in keys),
    )


def _durability_bindings(verdicts: ReconVerdicts) -> frozenset[ClientBinding]:
    """The original scoped CIDs D14 found without their journal context."""
    return frozenset(
        ClientBinding(v.scope, v.key, v.client_id)
        for v in verdicts.verdicts
        if v.rule is DriftRule.D14
        and v.kind is not ReconKind.MATCH
        and v.key is not None
        and v.client_id is not None
    )


def _with_lookups(
    read: ReadSet, observations: tuple[ReadObservation[VenueOrder], ...], observed: int
) -> ReadSet:
    """The packet with the N13 lookups added to its segments' ``by_id`` (an id already looked
    up keeps its first observation); the read ends after the last lookup."""
    segments = []
    for packet in read.segments:
        seen = {(row.key, row.client_id) for row in packet.by_id}
        extra = []
        for row in observations:
            if row.scope != packet.scope or (row.key, row.client_id) in seen:
                continue
            seen.add((row.key, row.client_id))
            extra.append(row)
        segments.append(replace(packet, by_id=(*packet.by_id, *extra)) if extra else packet)
    return replace(read, segments=tuple(segments), observed_mono_ns=observed)


__all__ = (
    "CorrectedTime",
    "GuardSentStatus",
    "LinkState",
    "LiveAuthorizationVoid",
    "LocalStateSource",
    "Loop",
    "PassKind",
    "PermissionSource",
    "ProjectionFacts",
    "RateState",
    "Recon",
    "ReconError",
    "ReconKeys",
    "ReconPass",
    "ReportSink",
    "StreamControl",
    "TermsSink",
    "classify_closure",
    "repair_intent_id",
    "stop_facts",
)
