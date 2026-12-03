"""The ports of the risk engine: where its inputs come from and where its records go (L0).

Owner document: ARCHITECTURE.md AR-R-01 and AR-R-02 (engines never import adapters; ports and
    shared records live at L0), AR-S-19 (the risk tables Phase 5 stores the records in);
    RISK_PORTFOLIO.md RK-10 (a verdict is audited before it takes effect), RK-12 and RK-13 (one
    evaluation at a time per book, a recheck before dispatch), RK-64 (feasibility); TOOLS.md TL-24
    (``calculate_risk``); the Phase 4 plan of 2026-10-15 (task R3; decisions D-01, D-11 and D-13;
    hand-offs H5-02 to H5-09; amendment 2, the market-integrity input); the multi-venue plan of
    2026-10-16 (.cache/mv-design/PLAN.md, task MV1; P4 AMENDMENT 5: "nothing is keyed by a bare
    symbol"; R11: "AccountReader and market sources come per venue").
Filled in: Phase 4 (AR-P-04), task R3; multi-venue task MV1 keyed every per-instrument read by
    ``venues.InstrumentKey`` and the account read by venue, and made ``GateAnswer`` check the
    listing segment of its approval.

The application layer ``trader.risk`` (task R11) gathers ``risk_inputs.RiskInputs`` through these
Protocols and the Phase 3 ``market_ports.MarketView``; the lab (Phase 12) and the paper broker
(Phase 13) implement the same Protocols over their own data, so every book runs the same L0
evaluation. Every read is cheap and synchronous (the state lives in memory: the reconciled account
of Phase 5, the hub, the registry), except the depth, which may need an on-demand REST snapshot.
Nothing here is an implementation, sends anything, reads a clock or holds a configuration value.
Every per-instrument read takes an ``InstrumentKey`` (listing segment and symbol: two venues list
``BTCUSDT``), and the account is read per venue (one key, one wallet, one reconciliation each).

``RiskGate`` is what Phase 5 and the AI tools call (hand-off H5-02): ``evaluate`` (reserves on
approval), ``dry_run`` (``calculate_risk``: no reservation, no state change), ``recheck`` (before
dispatch) and ``feasibility``. Its answer, ``GateAnswer``, carries the verdict and, for an approved
entry that is not a dry run, the sealed ``ApprovedOrderIntent`` that Phase 5 executes; a dry run
never carries one, so a preview can never reach the order path.

``RiskStore`` keeps the risk state of each book and the scenario sets; ``AuditSink`` appends the
hash-chained records (decision D-01: memory sinks in Phase 4, the durable store in Phase 5). Both
raise their own error when they cannot do it; the engine turns that into a refusal of every
risk-increasing intent (INV-20 lets reductions through).
"""

from typing import Protocol, Self, runtime_checkable

from pydantic import BaseModel, ConfigDict, Field, model_validator

from trader_domain.candles import Candle, Timeframe
from trader_domain.contract_family import SessionGroup
from trader_domain.risk_ceilings import CeilingView, GuardFacts
from trader_domain.risk_inputs import (
    AccountState,
    BracketTable,
    DepthSample,
    FeeRates,
    InstrumentRiskSpec,
    IntegrityFact,
    NativePaperDataSource,
    PaperAccountState,
    SeriesCompleteness,
    SessionSegment,
    TradeOutcome,
)
from trader_domain.risk_intent import IntentEffect, RiskBook, TradeIntent
from trader_domain.risk_records import ChainedRecord, JsonObject, ScenarioSetRecord
from trader_domain.risk_verdict import (
    ApprovedOrderIntent,
    ApprovedProtectionIntent,
    FeasibilityAnswer,
    RiskVerdict,
    VerdictDecision,
)
from trader_domain.venues import InstrumentKey, VenueId

# ---------------------------------------------------------------------------------------------
# Errors of the ports
# ---------------------------------------------------------------------------------------------


class RiskStoreError(Exception):
    """The risk store could not read or write (an unreadable state is an ENGINE_FAULT, plan R8).

    The message is short and carries no record content.
    """


class AuditWriteError(Exception):
    """The audit sink could not append a record: a risk-increasing verdict becomes
    ``SYS.AUDIT_WRITE_FAILED`` and no reservation is made (plan task R11, INV-20)."""


class GuardUnavailable(Exception):  # noqa: N818 - the public port name in Phase 4 amendment 8
    """The read-only safe-box producer has no usable view (Phase 4 amendment 8).

    A missing producer never supplies an invented ceiling or favorable guard snapshot.
    This input failure does not prevent a valid safety reduction.
    """


# ---------------------------------------------------------------------------------------------
# Input ports
# ---------------------------------------------------------------------------------------------


@runtime_checkable
class CeilingSource(Protocol):
    """Read his original safe-box ceiling view (Phase 4 amendment 8, R11).

    This port grants no write or signing authority. The caller validates the returned
    view's original hash, identity and time; reading it does not renew its freshness.
    """

    def ceilings(self) -> CeilingView:
        """Return the original view, or raise GuardUnavailable when none can be read."""
        ...


@runtime_checkable
class GuardFactsSource(Protocol):
    """Read the safe box's original per-venue and global facts (amendment 8, R11).

    This interface does not acknowledge an individual dispatched reservation. A sequence
    or aggregate pending count cannot replace per-order reconciliation or coverage.
    """

    def facts(self) -> GuardFacts:
        """Return the original facts, or raise GuardUnavailable when none can be read."""
        ...


@runtime_checkable
class AccountReader(Protocol):
    """The account of a book on a venue: Phase 5's reconciled state, the lab's virtual account, or
    the EPHEMERAL virtual account of a Phase 4 dry run (hand-off H5-04)."""

    def account(self, book: RiskBook, venue: VenueId) -> AccountState | PaperAccountState | None:
        """The account of ``book`` on ``venue`` now, or None when it cannot be read (or the venue
        is not connected)."""
        ...


@runtime_checkable
class InstrumentSource(Protocol):
    """The instrument filters of every listing segment (each venue's listing read, kept by the
    core)."""

    def instrument(self, key: InstrumentKey) -> InstrumentRiskSpec | None:
        """The filters of the instrument ``key``, or None when the listing has none."""
        ...


@runtime_checkable
class BracketReader(Protocol):
    """The leverage brackets of an instrument from every source that has them (decision D-11).

    It returns each table it holds (at most one per ``BracketSource``); the engine chooses with
    ``risk_inputs.best_bracket_table`` for its book, so a synthetic table never sizes LIVE.
    """

    def bracket_tables(self, key: InstrumentKey) -> tuple[BracketTable, ...]:
        """Every table of the instrument ``key`` (empty when none is known)."""
        ...


@runtime_checkable
class FeeSource(Protocol):
    """The fees of an instrument (paper: ``paper.fee.*``; Phase 5: each venue's fee read)."""

    def fee_rates(self, key: InstrumentKey) -> FeeRates | None:
        """The maker and taker fee of the instrument ``key``, or None when not known."""
        ...


@runtime_checkable
class CandleReader(Protocol):
    """The closed bars of the hub's candle store, and how complete each series is (D-13).

    A forming bar is never returned.
    """

    def closed_bars(
        self, key: InstrumentKey, timeframe: Timeframe, limit: int
    ) -> tuple[Candle, ...]:
        """The newest ``limit`` closed bars of the instrument ``key`` on ``timeframe``, oldest
        first."""
        ...

    def completeness(self, key: InstrumentKey, timeframe: Timeframe) -> SeriesCompleteness | None:
        """What the series of the instrument ``key`` holds, or None when the store does not track
        it."""
        ...


@runtime_checkable
class DepthSource(Protocol):
    """The visible depth of an instrument within the band of plan amendment 1 (D-13, D-16).

    From the local book when the hub keeps one, else from an on-demand snapshot (a REST read,
    hence a coroutine); its moment says how old it is.
    """

    async def depth(self, key: InstrumentKey) -> DepthSample | None:
        """The depth sample of the instrument ``key``, or None when no depth can be had."""
        ...


@runtime_checkable
class SessionCalendar(Protocol):
    """The trading schedule of the TradFi market groups (``tradingSchedule``, decision D-17)."""

    def segments(self, group: SessionGroup) -> tuple[SessionSegment, ...] | None:
        """The segments of ``group`` in time order, or None when the schedule is not known."""
        ...

    def as_of_utc_ns(self) -> int | None:
        """When the schedule was read, or None when it never was."""
        ...


@runtime_checkable
class OutcomeReader(Protocol):
    """The closed trades of a book (the Kelly cap, the loss streak and the re-entry clip)."""

    def outcomes(self, book: RiskBook) -> tuple[TradeOutcome, ...]:
        """Every closed trade of ``book`` the reader holds, oldest first."""
        ...


@runtime_checkable
class IntegritySource(Protocol):
    """The per-symbol market-integrity verdict of plan amendment 2 (a later Phase 3 extension).

    Until its producer exists, nothing implements it and the gate is inactive by a HUMAN-owned
    configuration row.
    """

    def integrity(self, key: InstrumentKey) -> IntegrityFact | None:
        """The integrity fact of the instrument ``key``, or None when there is none."""
        ...


# ---------------------------------------------------------------------------------------------
# Output ports
# ---------------------------------------------------------------------------------------------


@runtime_checkable
class RiskStore(Protocol):
    """Where the risk state of each book and the scenario sets live (AR-S-19, decision D-01).

    The state travels as its canonical JSON object (the risk state's own ``to_record``, task R8).
    """

    def is_durable(self) -> bool:
        """True when what is saved survives a restart (the Phase 4 memory store: False)."""
        ...

    def load(self, book: RiskBook) -> JsonObject | None:
        """The last saved state of ``book``, or None when none was ever saved.

        Raises:
            RiskStoreError: the state exists and cannot be read.
        """
        ...

    def save(self, book: RiskBook, state: JsonObject) -> None:
        """Keep ``state`` as the state of ``book``.

        Raises:
            RiskStoreError: it could not be kept.
        """
        ...

    def scenario_set(self, scenario_set_hash: str) -> ScenarioSetRecord | None:
        """The scenario set stored under ``scenario_set_hash``, or None."""
        ...

    def keep_scenario_set(self, record: ScenarioSetRecord) -> None:
        """Store a scenario set once under its hash (a second store of the same hash is a no-op).

        Raises:
            RiskStoreError: it could not be stored.
        """
        ...


@runtime_checkable
class AuditSink(Protocol):
    """The hash chain of the risk records (RK-10; INV-20: written before the effect)."""

    def head_hash(self) -> str:
        """The ``record_hash`` of the last record, ``risk_records.GENESIS_HASH`` when empty."""
        ...

    def append(self, record: ChainedRecord) -> None:
        """Append a sealed record whose ``prev_hash`` is the current head.

        Raises:
            AuditWriteError: the record was not written (also when it does not link to the head).
        """
        ...


# ---------------------------------------------------------------------------------------------
# The gate
# ---------------------------------------------------------------------------------------------


class GateAnswer(BaseModel):
    """The verdict and its single executable entry or protection management payload.

    ``approval`` serves entries; ``protection_approval`` serves a widening that
    judges the whole held position. Only approved risk increases outside a dry
    run carry a payload. Management never creates an entry reservation. Each
    payload is bound to THIS verdict; a dry run, rejection or reduction carries
    neither. The absent optional management field is omitted on serialization
    so old R2 answers retain their canonical shape.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    verdict: RiskVerdict
    approval: ApprovedOrderIntent | None
    protection_approval: ApprovedProtectionIntent | None = Field(
        default=None, exclude_if=lambda value: value is None
    )

    @model_validator(mode="after")
    def _approval_of_this_verdict(self) -> Self:
        verdict, approval = self.verdict, self.approval
        management = self.protection_approval
        executable = (
            verdict.decision is not VerdictDecision.REJECTED
            and verdict.effect is IntentEffect.RISK_INCREASING
            and not verdict.dry_run
        )
        if approval is not None and management is not None:
            raise ValueError("entry and protection approvals are mutually exclusive")
        if executable != (approval is not None or management is not None):
            raise ValueError(
                "an approval comes exactly with an approved entry that is not a dry run"
            )
        if executable and (verdict.management_action is not None) != (management is not None):
            raise ValueError("the approval kind does not match this verdict's management action")
        if approval is not None and (
            approval.intent_id != verdict.intent_id
            or approval.book is not verdict.book
            or approval.venue is not verdict.venue
            or approval.verdict_hash != verdict.verdict_hash
            or approval.reservation_id != verdict.reservation_id
            or approval.valid_until_utc_ns != verdict.valid_until_utc_ns
        ):
            raise ValueError("the approval belongs to another verdict")
        if management is not None:
            management.verify()
            # model_copy can bypass Pydantic's construction checks. A new
            # management payload never grants those copies executable status.
            RiskVerdict.model_validate(verdict.model_dump())
            if (
                management.intent_id != verdict.intent_id
                or management.book is not verdict.book
                or management.venue is not verdict.venue
                or management.verdict_hash != verdict.verdict_hash
                or management.held_quantity != verdict.approved_quantity
                or management.held_leverage != verdict.effective_leverage
                or management.held_margin_type is not verdict.margin_type
                or management.margin_asset != verdict.margin_asset
                or management.limit_set_hash != verdict.limit_set_hash
                or management.inputs_hash != verdict.inputs_hash
                or management.valid_until_utc_ns != verdict.valid_until_utc_ns
                or verdict.reservation_id is not None
            ):
                raise ValueError("the protection approval belongs to another verdict or position")
        return self


@runtime_checkable
class RiskGate(Protocol):
    """The risk engine as its callers see it (hand-off H5-02; TOOLS TL-24; RK-12, RK-13, RK-64).

    Every method answers; none raises for a decision (a fault inside the engine is a REJECTED
    verdict with ``RISK.CALC_FAILURE``).
    """

    async def evaluate(self, intent: TradeIntent) -> GateAnswer:
        """Judge ``intent``, audit the verdict first, and reserve on an approved entry."""
        ...

    async def dry_run(self, intent: TradeIntent) -> GateAnswer:
        """Judge ``intent`` without a reservation, an id consumed or a state change."""
        ...

    async def recheck(self, intent: TradeIntent, prior: GateAnswer) -> GateAnswer:
        """Judge ``intent`` again before dispatch when ``prior`` expired or the limit set, the kill
        state or the position changed; else return ``prior``."""
        ...

    async def feasibility(self, intent: TradeIntent) -> FeasibilityAnswer:
        """Whether ``intent`` is feasible at the minimum size (a dry run)."""
        ...


@runtime_checkable
class NativePaperReader(Protocol):
    """One complete financial read; it grants no native runtime authority."""

    def capture_source(self) -> NativePaperDataSource:
        """Return one canonical same-cut source without restamping it."""
        ...
