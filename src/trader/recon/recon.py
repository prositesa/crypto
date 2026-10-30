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

from collections import deque
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from decimal import Decimal
from enum import StrEnum
from typing import TYPE_CHECKING, Final, Protocol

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
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_inputs import (
    AccountModes,
    ReconciliationStatus,
    VenueOperatingFacts,
)
from trader_domain.risk_intent import RiskBook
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
"""A FULL run re-reads the last minute of history: the REST query lag after an accept has no
documented bound (section 6), and a fill seen twice is one fill (D10, UNIQUE trade id)."""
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
_REDUCE_ONLY_CANDIDATES: Final = (
    (DispatchPurpose.EMERGENCY, ClientIdRole.EMG, 0),
    (DispatchPurpose.EMERGENCY, ClientIdRole.BKP, 1),
    (DispatchPurpose.EMERGENCY, ClientIdRole.BRC, 2),
    (DispatchPurpose.LIQ_REDUCE, ClientIdRole.LQR, 0),
    (DispatchPurpose.KILL_FLATTEN, ClientIdRole.KFL, 0),
    (DispatchPurpose.EXCESS_CLOSE, ClientIdRole.XSC, 0),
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


class ReportSink(Protocol):
    """The recon.report writer (store.repos.reconciliation.ReconciliationRepository.record)."""

    def record(
        self,
        identity: ReportIdentity,
        local: ReconLocalState,
        read: ReadSet,
        verdicts: ReconVerdicts,
    ) -> object: ...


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
                ClassifiedOutcome(OutcomeClass.INDETERMINATE, "recon:conflicting-duplicate"), None
            )
    if len(unique) == len(rows):
        return result
    return VenueResult(result.outcome, tuple(unique))


def _transport(outcome: ClassifiedOutcome) -> bool:
    return outcome.outcome_class in {
        OutcomeClass.NOT_SENT,
        OutcomeClass.RETRYABLE_FAILURE,
        OutcomeClass.INDETERMINATE,
    }


@dataclass(slots=True)
class _Collected:
    """What one pass read, with the facts the runtime itself needs afterwards."""

    accepted: int = 0
    transport: int = 0
    banned: bool = False
    positions: dict[InstrumentKey, VenuePosition] = field(default_factory=dict)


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
        self._local = local
        self._keys = keys
        self._policy = keys.policy()
        self._boot = boot_id
        self._repairs = repairs
        self._reports = reports
        self._sent_status = sent_status
        self._permissions = permissions
        self._streams = dict(streams or {})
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
        self._income_since_ms: int | None = history_start_ms
        self._history_start_ms = history_start_ms
        self._due: dict[Loop, int] = {}
        self._quick_keys: set[InstrumentKey] = set()
        self._full_owed: str | None = None
        self._n13_done: set[InstrumentKey] = set()
        self._last: ReconPass | None = None
        self._consecutive_consistent = 0
        self._quarantined: frozenset[InstrumentKey] = frozenset()
        self._quarantine_halt = False
        self._account_events: dict[ContractVenue, list[AccountEvent]] = {}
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
        return self._quarantine_halt or (self._last is not None and self._last.verdicts.halted)

    @property
    def quarantined_keys(self) -> frozenset[InstrumentKey]:
        return self._quarantined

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
        if last is None or self.state() is not LinkState.RUNNING or not self.stable():
            return False
        if key is not None and (key in last.verdicts.blocked_keys or key in self._quarantined):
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
        last = self._last
        if key is not None and (
            key in self._quarantined or (last is not None and key in last.verdicts.blocked_keys)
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
                if verdicts.halted or RiskCode.RECONCILIATION_FAILED in ntc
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
            withdrawal = RiskCode.WITHDRAWAL_PERMISSION_DETECTED in ntc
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
            if stream.release(stream.epoch):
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

    async def tick(self) -> tuple[ReconPass, ...]:  # noqa: C901, PLR0911, PLR0912 - one per loop
        """Run every due loop once (most protective first) and return the passes made."""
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
        local = self._local.local_state()
        if self._due_now(Loop.INDETERMINATE, now):
            unresolved = {order.key for order in local.orders if order.state not in TERMINAL}
            quick |= unresolved
            trigger = trigger or Loop.INDETERMINATE.value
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
        return tuple(passes)

    def _light_interval_s(self) -> int:
        """L-D: the shortest of the positions, working-orders and algo-orders polls. COIN-M
        protection is polled by the Guard every recon.poll_s.coinm_algo (E12, BX-CFG-11)."""
        return min(
            self._keys.poll_positions_s,
            self._keys.poll_working_orders_s,
            self._keys.poll_algo_orders_s,
        )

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

    async def _run(  # noqa: PLR0912, PLR0915, C901 - the pass is one ordered sequence of steps
        self,
        kind: PassKind,
        keys: frozenset[InstrumentKey] | None,
        trigger: str,
        *,
        boot: bool,
        execute: bool,
    ) -> ReconPass | None:
        if self._rate is not None and self._rate.banned():
            return None
        local = self._local.local_state()
        if (local.book, local.venue_id) != (self._book, self._venue):
            raise ReconError("RECON_LOCAL_SCOPE_REFUSED")
        started = self._now()
        relevant = self._relevant_keys(local)
        targets = relevant if keys is None else frozenset(keys)
        collected = _Collected()
        segments: list[SegmentReads] = []
        for segment in SEGMENTS_OF[self._venue]:
            reader = self._reads.get(segment)
            if reader is None:
                continue
            packet = await self._segment(
                reader,
                local,
                frozenset(k for k in targets if k.segment is segment),
                kind=kind,
                boot=boot,
                collected=collected,
            )
            segments.append(packet)
        full = kind is PassKind.FULL
        if full or self._modes is None or started >= self._modes_due_ns:
            self._modes = await self._read_modes(collected)
            self._modes_due_ns = started + self._keys.poll_mode_flags_s * NS_PER_SECOND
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
        sent = await self._sent_bindings(local, segments)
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
        state = replace(
            local,
            previous_reads=history,
            unresolved_since_mono_ns=self._unresolved_since
            if self._unresolved_since is not None and self._unresolved_since <= observed
            else None,
        )
        verdicts = compare(state, read, self._policy)
        self._remember(coverage, read)
        self._sequence += 1
        report_id = f"recon-{self._book.value}-{self._venue.value}-{self._boot}-{self._sequence}"
        if self._reports is not None:
            self._reports.record(
                ReportIdentity(report_id, trigger, kind.value), state, read, verdicts
            )
        self._local.adopt(verdicts, read)
        quarantine_effects = self._step_quarantines(state, read, observed)
        n13: tuple[str, ...] = ()
        if any(
            v.rule is DriftRule.D14 and v.kind is not ReconKind.MATCH for v in verdicts.verdicts
        ):
            n13 = await self._n13(local, verdicts, collected)
        repairs: tuple[RepairOutcome, ...] = ()
        if execute and self._repairs is not None:
            repairs = await self._repairs.execute(verdicts, read, trigger=report_id)
            for cid, effect in quarantine_effects:
                if effect != QuarantineEffect.ADOPT_AND_VERIFY.value:
                    continue
                late = next((q for q in state.quarantines if q.binding.client_id == cid), None)
                if late is not None:
                    # Q04: the late order is adopted by its client id and its protection verified.
                    repairs = (
                        *repairs,
                        await self._repairs.adopt_and_verify(late.binding.scope, late.binding.key),
                    )
        closures = self._closures(state, read)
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
        )
        self._settle(result, observed, full=full, recovered=recovered)
        self._project(state, read, verdicts)
        self.passes.append(result)
        return result

    def _step_quarantines(
        self, local: ReconLocalState, read: ReadSet, observed: int
    ) -> tuple[tuple[str, str], ...]:
        """L-I (RC-Q03/Q04/Q06): every quarantine is stepped by this read; a quarantine of an
        earlier boot restarts its whole window at the first FULL read of this boot."""
        effects: list[tuple[str, str]] = []
        updated: list[Quarantine] = []
        for q in local.quarantines:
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

    def _closures(self, local: ReconLocalState, read: ReadSet) -> tuple[tuple[str, str], ...]:
        """Every open own trade whose position this complete read shows flat, classified."""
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
            found.append((trade.trade_id, classify_closure(trade, fills.result.snapshot)))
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

    def _settle(  # noqa: C901, PLR0912 - one branch per loop the pass closes
        self, result: ReconPass, observed: int, *, full: bool, recovered: bool
    ) -> None:
        verdicts = result.verdicts
        unresolved = bool(verdicts.blocked_keys) or verdicts.account_entry_hold
        if unresolved and full:
            if self._unresolved_since is None:
                self._unresolved_since = observed
        elif not unresolved:
            self._unresolved_since = None
        if full:
            self._last = result
            if result.consistent:
                self._consecutive_consistent += 1
            else:
                self._consecutive_consistent = 0
            self._schedule(Loop.PERIODIC_FULL, self._keys.periodic_full_s, observed)
            self._due.setdefault(
                Loop.LIGHT_POLL, observed + self._light_interval_s() * NS_PER_SECOND
            )
            gap_closed = False
            for segment in tuple(self._stale):
                stream = self._streams.get(segment)
                epoch = self._gap_epochs.get(segment)
                if stream is None:
                    self._stale.discard(segment)
                    gap_closed = True
                elif epoch is not None and stream.release(epoch):
                    # The FULL run of this epoch completed: the buffered events may flow.
                    self._stale.discard(segment)
                    self._gap_epochs.pop(segment, None)
                    gap_closed = True
            if gap_closed or recovered:
                self._hold_until_ns = observed + self._keys.net_recover_hold_s * NS_PER_SECOND
                self._consecutive_consistent = 1 if result.consistent else 0
        elif self._last is None:
            self._last = result
        if verdicts.blocked_keys:
            self._due.setdefault(
                Loop.INDETERMINATE, observed + self._keys.indeterminate_recheck_ms * NS_PER_MS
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
        for result in reads:
            if not result.outcome.data_trustworthy or result.snapshot is None:
                return VenueResult(result.outcome, None)
            rows.extend(result.snapshot)
        return VenueResult(_accepted(), tuple(rows))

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

    async def _segment(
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
            positions_result = await reader.positions(None, deadline_ns=self._deadline())
        else:
            positions_result = await self._combined(
                [await reader.positions(k, deadline_ns=self._deadline()) for k in ordered]
            )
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
        earliest: int | None = None
        for key in history_keys:
            since = self._since_ms(key, now_ms, local)
            earliest = since if earliest is None else min(earliest, since)
            fills_reads.append(
                await reader.fills_since(key, since, until_ms=None, deadline_ns=self._deadline())
            )
            history_reads.append(
                await reader.orders_since(key, since, until_ms=None, deadline_ns=self._deadline())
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
        balances: CapturedRead[tuple[VenueBalance, ...]] | None = None
        configs: CapturedRead[tuple[VenueConfig, ...]] | None = None
        income: CapturedRead[tuple[VenueIncome, ...]] | None = None
        if full:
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
            since = self._income_since_ms if self._income_since_ms is not None else now_ms - DAY_MS
            since = max(since, now_ms - HISTORY_WINDOW_MS)
            income = self._capture(
                scope,
                await reader.income_window(since, now_ms, deadline_ns=self._deadline()),
                collected,
                since_ms=since,
            )
        by_id = await self._by_id(reader, local, keys if not full else None, collected)
        if full and all(row is not None and row.complete for row in (fills, all_orders, income)):
            for key in history_keys:
                self._cursor_ms[key] = max(0, now_ms - CURSOR_OVERLAP_MS)
            self._income_since_ms = max(0, now_ms - CURSOR_OVERLAP_MS)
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
            by_id=by_id,
        )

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

    async def _read_modes(self, collected: _Collected) -> AccountModes | None:
        """dualSidePosition, multiAssetsMargin and the API trading lock of every segment; one
        unknown flag leaves that mode unknown (D8, D12: never assumed)."""
        one_way: bool | None = True
        single: bool | None = True
        locked: bool | None = False
        if not self._reads:
            return None
        for reader in self._reads.values():
            position = await reader.position_mode(deadline_ns=self._deadline())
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
        with no journal row is asked of sbox's write.status; only a SENT answer binds it."""
        if self._sent_status is None:
            return frozenset()
        journal = {(b.scope, b.key, b.client_id) for b in local.journal_clients}
        found: set[ClientBinding] = set()
        for packet in segments:
            rows: list[VenueOrder | VenueAlgo] = []
            for read in (packet.orders, packet.algos):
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
                if await self._sent_status.sent(binding) is True:
                    found.add(binding)
        return frozenset(found)

    async def _n13(
        self, local: ReconLocalState, verdicts: ReconVerdicts, collected: _Collected
    ) -> tuple[str, ...]:
        """N13: after a lost commit, every candidate client id of every surviving intent on the
        affected instruments (attempts 0..exec.retry.reduce_only_attempts) is queried by id
        before any dispatch on that instrument. Returns the queried ids, in order."""
        keys = {
            v.key
            for v in verdicts.verdicts
            if v.rule is DriftRule.D14 and v.kind is not ReconKind.MATCH and v.key is not None
        }
        queried: list[str] = []
        letter = _BOOKS[self._book]
        for scope, key, _family, intent in self._local.surviving_intents():
            if key not in keys or scope.book is not self._book:
                continue
            reader = self._reads.get(key.segment)
            if reader is None:
                continue
            for attempt in range(self._keys.reduce_only_attempts + 1):
                for purpose, role, slice_ in _REDUCE_ONLY_CANDIDATES:
                    dispatch = DispatchKey(intent, purpose, attempt, slice_)
                    cid = client_id(dispatch, role, letter, key.segment, attempt)
                    await reader.order_by_client_id(key, cid, deadline_ns=self._deadline())
                    queried.append(cid)
                stop = DispatchKey(intent, DispatchPurpose.PROTECT_STOP, attempt, 0)
                stop_cid = client_id(stop, ClientIdRole.STP, letter, key.segment, attempt)
                await reader.algo_by_client_id(key, stop_cid, deadline_ns=self._deadline())
                queried.append(stop_cid)
        self._n13_done |= keys
        del local, collected
        return tuple(queried)


__all__ = (
    "CorrectedTime",
    "GuardSentStatus",
    "LinkState",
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
    "classify_closure",
    "repair_intent_id",
    "stop_facts",
)
