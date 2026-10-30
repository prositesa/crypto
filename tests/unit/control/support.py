"""Fakes for the P5 E16 control tests: audit sinks, phase producers, packages, a fake account.

Nothing here opens a socket, a database or a credential; the software live lock stays closed
in every fixture except the explicit all-phases-passed producer used for the package and the
truth table (which never reaches a write path).
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Literal

from trader.execution.emergency import (
    AccountListing,
    ListedOrder,
    ListedPosition,
    ProcedureStep,
    StepOutcome,
)
from trader.sys.control.authority import AuthorityState, ConsentRecord
from trader.sys.control.golive_package import (
    AssetBalance,
    GoLiveInputs,
    GoLivePackage,
    LimitFigure,
    LimitFigures,
    PermissionRead,
    ReconFact,
    VenueFigures,
    build_golive_package,
)
from trader_domain.clock import ManualClock
from trader_domain.exchange_models import OrderKind, PositionSide
from trader_domain.exec_ids import ClientIdRole
from trader_domain.venues import VenueId

START_NS = 1_800_000_000_000_000_000
ALL_PHASES = tuple(range(1, 20))
EARLY_PHASES = (1, 2, 3, 4, 5)
CEILING_SHA = "c" * 64
OTHER_SHA = "d" * 64
ACCOUNT_SHA = "a" * 64
KEY_SHA = "b" * 64
BASELINE_SHA = "e" * 64


class AuditDownError(RuntimeError):
    """The audit (core.db) cannot be written."""


@dataclass
class RecordingAudit:
    """core.db's audit: durable across an AuthorityState restart when the same object is reused.
    ``unreadable`` makes the history read fail (the restore must then refuse)."""

    rows: list[tuple[str, dict[str, object], str]] = field(default_factory=list)
    down: bool = False
    unreadable: bool = False

    def append(self, action: str, payload: Mapping[str, object], actor: str) -> None:
        if self.down:
            raise AuditDownError("core.db unwritable")
        self.rows.append((action, dict(payload), actor))

    def control_rows(self) -> tuple[tuple[str, Mapping[str, object]], ...]:
        if self.unreadable:
            raise AuditDownError("core.db unreadable")
        return tuple((action, payload) for action, payload, _actor in self.rows)

    def actions(self) -> list[str]:
        return [row[0] for row in self.rows]


@dataclass
class RecordingFallback:
    """The EmergencyJournal fallback: durable across a restart when the same object is reused."""

    rows: list[tuple[str, dict[str, object], str]] = field(default_factory=list)
    down: bool = False
    unreadable: bool = False

    def note(self, action: str, payload: Mapping[str, object], actor: str) -> None:
        if self.down:
            raise AuditDownError("emergency journal unwritable")
        self.rows.append((action, dict(payload), actor))

    def control_rows(self) -> tuple[tuple[str, Mapping[str, object]], ...]:
        if self.unreadable:
            raise AuditDownError("emergency journal unreadable")
        return tuple((action, payload) for action, payload, _actor in self.rows)


@dataclass
class PhaseSource:
    phases: tuple[int, ...] | None
    fail: bool = False
    reads: int = 0

    async def passed_phases(self, *, deadline_ns: int) -> tuple[int, ...] | None:
        assert deadline_ns > 0
        self.reads += 1
        if self.fail:
            raise RuntimeError("phase_gate unreadable")
        return self.phases


def clock() -> ManualClock:
    return ManualClock(START_NS, 10)


def authority(
    audit: RecordingAudit | None = None,
    fallback: RecordingFallback | None = None,
    *,
    at: ManualClock | None = None,
) -> AuthorityState:
    return AuthorityState(
        audit=audit if audit is not None else RecordingAudit(),
        fallback=fallback if fallback is not None else RecordingFallback(),
        clock=at if at is not None else clock(),
    )


def figure(ceiling: str, step: str) -> LimitFigure:
    return LimitFigure(ceiling=Decimal(ceiling), step=Decimal(step))


def venue_figures(
    venue: VenueId = VenueId.BINANCE,
    *,
    permission: PermissionRead = PermissionRead.OFF,
    read_ns: int = START_NS,
) -> VenueFigures:
    return VenueFigures(
        venue=venue,
        key_id="KEYIDABCDEFGH1234",
        account_fingerprint=ACCOUNT_SHA,
        key_fingerprint=KEY_SHA,
        balances=(AssetBalance(asset="USDT", amount=Decimal("812.50")),),
        total_at_mark_usd=Decimal("812.50"),
        withdrawal_permission=permission,
        permission_read_utc_ns=read_ns,
    )


def inputs(
    *,
    phases: tuple[int, ...] = ALL_PHASES,
    venues: tuple[VenueFigures, ...] | None = None,
    recon: ReconFact = ReconFact.MATCH,
    profile: str = "PRODUCTION",
    ceiling_sha: str = CEILING_SHA,
    opened_ns: int = START_NS - 1,
) -> GoLiveInputs:
    return GoLiveInputs(
        passed_phases=phases,
        live_requires=19,
        venues=(venue_figures(),) if venues is None else venues,
        limits=LimitFigures(
            risk_per_trade=figure("0.01", "0.005"),
            maximum_exposure=figure("1.5", "1.0"),
            leverage=figure("5", "3"),
            daily_loss_limit=figure("0.03", "0.02"),
            ceiling_set_sha256=ceiling_sha,
        ),
        recon=recon,
        policy_profile=profile,
        page_opened_utc_ns=opened_ns,
    )


def package(**kwargs: object) -> GoLivePackage:
    built = build_golive_package(inputs(**kwargs))  # type: ignore[arg-type]
    assert type(built) is GoLivePackage
    return built


def consent(built: GoLivePackage, *, ceiling_sha: str = CEILING_SHA) -> ConsentRecord:
    return ConsentRecord(
        consent_id="con_01TEST",
        package_sha256=built.sha256,
        ceiling_set_sha256=ceiling_sha,
        pressed_utc_ns=START_NS,
    )


def cid(role: ClientIdRole, number: int, book: str = "L") -> str:
    return f"{role.value}{book}00{number:026d}"


# ----- a fake exchange account for the procedures -------------------------------------------


@dataclass
class FakeAccount:
    """Both stores and the positions; actions mutate it like the venue would."""

    orders: list[ListedOrder] = field(default_factory=list)
    positions: list[ListedPosition] = field(default_factory=list)
    calls: list[tuple[str, str, str | None]] = field(default_factory=list)
    fill_closes: bool = True
    listings: int = 0
    raise_on: set[str] = field(default_factory=set)

    async def listing(self, *, deadline_ns: int) -> AccountListing:
        assert deadline_ns > 0
        self.listings += 1
        return AccountListing(orders=tuple(self.orders), positions=tuple(self.positions))

    async def cancel_by_id(self, step: ProcedureStep, *, deadline_ns: int) -> StepOutcome:
        assert deadline_ns > 0
        self.calls.append(("cancel", step.symbol or "", step.order_id))
        if "cancel" in self.raise_on:
            raise TimeoutError("indeterminate")
        before = len(self.orders)
        self.orders = [o for o in self.orders if o.order_id != step.order_id]
        return StepOutcome.DONE if len(self.orders) < before else StepOutcome.GONE

    async def reduce_close(
        self, step: ProcedureStep, *, side: PositionSide, role: ClientIdRole, deadline_ns: int
    ) -> StepOutcome:
        assert deadline_ns > 0
        self.calls.append((f"close:{role.value}:{side.value}", step.symbol or "", None))
        if "close" in self.raise_on:
            raise TimeoutError("indeterminate")
        if self.fill_closes:
            self.positions = [
                p for p in self.positions if not (p.venue == step.venue and p.symbol == step.symbol)
            ]
        return StepOutcome.DONE

    async def protect(
        self, step: ProcedureStep, *, side: PositionSide, stop_price: Decimal, deadline_ns: int
    ) -> StepOutcome:
        assert deadline_ns > 0
        self.calls.append((f"protect:{stop_price}:{side.value}", step.symbol or "", None))
        return StepOutcome.DONE


@dataclass
class FakeStepJournal:
    states: dict[str, StepOutcome | Literal["BEGUN"]] = field(default_factory=dict)
    order: list[str] = field(default_factory=list)
    down: bool = False

    def begin(self, step: ProcedureStep) -> None:
        if self.down:
            raise AuditDownError("no journal sink")
        self.states[step.step_id] = "BEGUN"
        self.order.append(f"begin:{step.kind.value}:{step.symbol}")

    def finish(self, step: ProcedureStep, outcome: StepOutcome) -> None:
        self.states[step.step_id] = outcome
        self.order.append(f"finish:{step.kind.value}:{step.symbol}")

    def state(self, step_id: str) -> StepOutcome | Literal["BEGUN"] | None:
        return self.states.get(step_id)


@dataclass
class FakeStopper:
    stops: list[str] = field(default_factory=list)

    def stop(self, *, actor: str) -> None:
        self.stops.append(actor)


def order(
    role: ClientIdRole | None, number: int, symbol: str = "BTCUSDT", book: str = "L"
) -> ListedOrder:
    return ListedOrder(
        venue=VenueId.BINANCE,
        symbol=symbol,
        order_id=f"o{number}",
        client_id=None if role is None else cid(role, number, book),
        store=OrderKind.ALGO if role in {ClientIdRole.STP, ClientIdRole.TRL} else OrderKind.ORDER,
    )


def position(
    symbol: str, notional: str, *, verified: bool, side: PositionSide = PositionSide.LONG
) -> ListedPosition:
    return ListedPosition(
        venue=VenueId.BINANCE,
        symbol=symbol,
        side=side,
        quantity=Decimal("0.5"),
        notional_usd=Decimal(notional),
        protection_verified=verified,
    )
