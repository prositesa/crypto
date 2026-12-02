"""Native recovered-account observations for the existing management review path.

This producer supplies a review packet only. It does not submit orders, create a
queue, restore entry authority, or turn missing original risk into known risk.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import TYPE_CHECKING

from trader.admin.ctl.clock_service import DurableBinanceClockBundle
from trader.agent.brain.runtime import BrainJob
from trader.config.keys import RECON_ACCOUNT_MAX_AGE_MS
from trader.config.settings import Settings
from trader.risk.inputs import OwnedInstruments
from trader.store.audit_db import AuditLog
from trader.store.repos.order_machine import OrderMachineRepository
from trader.store.repos.primary_recovery import (
    AccountPositionClockSnapshot,
    AccountPositionFreshnessSnapshot,
    account_position_clock_snapshot,
    account_position_evidence_ref,
    account_position_freshness_snapshot,
    recovered_account_positions,
)
from trader.store.runtime import ExecutionStoreRuntime
from trader_domain.brain_catalog import Role
from trader_domain.brain_ids import management_request_id_of
from trader_domain.brain_invocation import InvocationIntent, InvocationKind
from trader_domain.brain_management import (
    UNKNOWN,
    ManagementInstrumentTermsV1,
    ManagementPack,
    ManagementPositionV1,
    ManagementPresentV1,
    ManagementProtectionV1,
    ManagementUnknown,
    management_pack_of,
    management_scope_of,
    unknown_management_history,
)
from trader_domain.brain_management_context import PreparedManagementContext, management_system_text
from trader_domain.brain_wire import CallPurpose, ManagementCallRequest
from trader_domain.canonical_json import content_id
from trader_domain.clock_service import ObservedExchangeTime, OwnedExchangeObservation
from trader_domain.contract_family import ContractVenue
from trader_domain.exchange_models import PositionDirection
from trader_domain.venue_models import VenueReadClockReceipt, VenueScope
from trader_domain.venues import VenueId, require_binance_segment

if TYPE_CHECKING:
    from asyncio import Future

    from trader.agent.brain.runtime import BrainRuntime, CallReceipt
    from trader.store.connection import WriterConnection
    from trader.sys.service.brain_account_context import ContextIdentityReader
    from trader_domain.brain_catalog import ProviderId
    from trader_domain.management_horizon import ManagementOperationHorizonV1
    from trader_domain.recovered_primary import RecoveredAccountPosition
    from trader_domain.risk_inputs import InstrumentRiskSpec


class RecoveredManagementUnavailableError(RuntimeError):
    """An actual current observation needed for a review pack is unavailable."""


@dataclass(frozen=True, slots=True)
class _PositionEvidence:
    position: RecoveredAccountPosition
    clock: AccountPositionClockSnapshot | None
    freshness: AccountPositionFreshnessSnapshot | None
    evidence_ref: str


def _corrected(point: OwnedExchangeObservation | None) -> int | None:
    if point is None:
        return None
    estimate = point.point.estimate
    if not estimate.usable_for_signing or estimate.offset_ns is None:
        return None
    value = point.point.host_utc_ns + estimate.offset_ns
    return value if value >= 0 else None


def _fresh_receipt(
    snapshot: AccountPositionClockSnapshot | None,
    read_id: str,
    *,
    boot_id: str,
    freshness: AccountPositionFreshnessSnapshot | None,
    observation_domain: tuple[str, str] | None,
    now: OwnedExchangeObservation,
    max_age_ns: int,
) -> VenueReadClockReceipt | None:
    if (
        snapshot is None
        or freshness is None
        or observation_domain is None
        or snapshot.receive_boot_id != boot_id
        or (freshness.receive_boot_id, freshness.time_namespace) != observation_domain
        or observation_domain[0] != boot_id
    ):
        return None
    matches = tuple(row for row in snapshot.receipts if row.read_id == read_id)
    if len(matches) != 1 or matches[0].observation is None:
        return None
    observed = matches[0].observation
    original_ns = (
        freshness.position_received_ns
        if read_id == "BN-UM-R-POSITION-RISK"
        else freshness.algo_received_ns
    )
    if original_ns is None or observed.point.monotonic_ns != original_ns:
        return None
    elapsed = now.point.monotonic_ns - observed.point.monotonic_ns
    if elapsed < 0 or elapsed > max_age_ns:
        return None
    return matches[0]


class RecoveredManagementPackSource:
    """Read one actual account scope, without conferring management authority.

    ``capture`` is synchronous and belongs inside the existing retained service
    worker. The caller owns its deadline and the worker's physical lifetime.
    """

    def __init__(
        self,
        *,
        store: ExecutionStoreRuntime,
        clock_bundle: DurableBinanceClockBundle,
        machine: OrderMachineRepository,
        settings: Settings,
        scope: VenueScope,
    ) -> None:
        if type(scope) is not VenueScope or scope.venue_id is not VenueId.BINANCE:
            raise RecoveredManagementUnavailableError("RECOVERED_MANAGEMENT_OWNER_REQUIRED")
        require_binance_segment(scope.segment)
        if (
            type(store) is not ExecutionStoreRuntime
            or type(clock_bundle) is not DurableBinanceClockBundle
            or type(machine) is not OrderMachineRepository
            or type(settings) is not Settings
            or scope.segment is not ContractVenue.USD_M
            or machine.owner is not store.core_writer
            or machine.clock is not store.clock
            or clock_bundle.financial._store.owner is not store.core_writer  # noqa: SLF001 -- Same native Store owner.
        ):
            raise RecoveredManagementUnavailableError("RECOVERED_MANAGEMENT_OWNER_REQUIRED")
        exchange_time = clock_bundle.exchange_time
        if not isinstance(exchange_time, ObservedExchangeTime):
            raise RecoveredManagementUnavailableError("RECOVERED_MANAGEMENT_CLOCK_REQUIRED")
        max_age_ms = settings.get(RECON_ACCOUNT_MAX_AGE_MS)
        if type(max_age_ms) is not int or max_age_ms <= 0:
            raise RecoveredManagementUnavailableError("RECOVERED_MANAGEMENT_FRESHNESS_REQUIRED")
        self._store, self._machine, self._scope = store, machine, scope
        self._financial, self._settings = clock_bundle.financial, settings
        self._exchange_time, self._max_age_ns = exchange_time, max_age_ms * 1_000_000
        self._instruments = OwnedInstruments(clock_bundle.repository.market_source())

    def _read(self, writer: WriterConnection) -> tuple[tuple[_PositionEvidence, ...], str]:
        audit = AuditLog(writer, self._store.clock)
        rows = tuple(
            sorted(
                (
                    row
                    for row in recovered_account_positions(audit)
                    if row.position.scope == self._scope
                ),
                key=lambda row: row.trade_ref,
            )
        )
        if not rows:
            raise RecoveredManagementUnavailableError("RECOVERED_MANAGEMENT_NO_ACTIVE_POSITION")
        refs = tuple(row.trade_ref for row in rows)
        evidence = account_position_evidence_ref(audit, refs)
        return (
            tuple(
                _PositionEvidence(
                    row,
                    account_position_clock_snapshot(audit, row.trade_ref),
                    account_position_freshness_snapshot(audit, row.trade_ref),
                    account_position_evidence_ref(audit, (row.trade_ref,)),
                )
                for row in rows
            ),
            evidence,
        )

    def capture(
        self,
        *,
        producer_ref: str,
        observation_domain: tuple[str, str] | None = None,
        identity: ContextIdentityReader | None = None,
    ) -> ManagementPack:
        """Read durable facts once and project one actual current owned clock point."""
        rows, evidence = self._store.core_writer.call(self._read)
        specs = tuple(self._instruments.instrument(row.position.position.key) for row in rows)
        if identity is not None:
            after = identity.measure()
            if observation_domain != (after.boot_id, after.time_namespace):
                raise RecoveredManagementUnavailableError("RECOVERED_MANAGEMENT_DOMAIN_CHANGED")
        now = self._exchange_time.observe()
        if now.source is not VenueId.BINANCE or (as_of := _corrected(now)) is None:
            raise RecoveredManagementUnavailableError("RECOVERED_MANAGEMENT_TIME_UNKNOWN")
        positions = tuple(
            self._position(item, now, spec, observation_domain)
            for item, spec in zip(rows, specs, strict=True)
        )
        return management_pack_of(
            book=self._scope.book,
            producer_ref=producer_ref,
            evidence_ref=evidence,
            as_of_ns=as_of,
            positions=positions,
        )

    def _position(
        self,
        held: _PositionEvidence,
        now: OwnedExchangeObservation,
        spec: InstrumentRiskSpec | None,
        observation_domain: tuple[str, str] | None,
    ) -> ManagementPositionV1:
        position, snapshot = held.position.position, held.clock
        read = _fresh_receipt(
            snapshot,
            "BN-UM-R-POSITION-RISK",
            boot_id=self._machine.boot_id,
            freshness=held.freshness,
            observation_domain=observation_domain,
            now=now,
            max_age_ns=self._max_age_ns,
        )
        if (
            read is None
            and held.freshness is not None
            and observation_domain is not None
            and (
                observation_domain
                == (held.freshness.receive_boot_id, held.freshness.time_namespace)
                or observation_domain[0] != self._machine.boot_id
            )
        ):
            raise RecoveredManagementUnavailableError("RECOVERED_MANAGEMENT_POSITION_STALE")
        mark_time = None if read is None else _corrected(read.observation)
        current_time = _corrected(now)
        if mark_time is not None and current_time is not None and mark_time > current_time:
            mark_time = None
        observed_mark = position.mark_price
        mark: Decimal | ManagementUnknown = UNKNOWN
        mark_observed: int | ManagementUnknown = UNKNOWN
        if mark_time is not None and type(observed_mark) is Decimal and observed_mark > 0:
            mark, mark_observed = observed_mark, mark_time
        stop: ManagementProtectionV1 | ManagementUnknown = UNKNOWN
        stop_price: Decimal | ManagementUnknown = UNKNOWN
        protection = held.position.protection
        stop_trigger = None if protection is None else protection.order.trigger_price
        algo = _fresh_receipt(
            snapshot,
            "BN-UM-R-OPEN-ALGO-ORDERS",
            boot_id=self._machine.boot_id,
            freshness=held.freshness,
            observation_domain=observation_domain,
            now=now,
            max_age_ns=self._max_age_ns,
        )
        stop_time = None if algo is None else _corrected(algo.observation)
        if stop_time is not None and current_time is not None and stop_time > current_time:
            stop_time = None
        if (
            protection is not None
            and snapshot is not None
            and protection.receive_boot_id == snapshot.receive_boot_id
            and protection.covers(position)
            and stop_trigger is not None
            and stop_time is not None
        ):
            order = protection.order
            stop_price = stop_trigger
            stop = ManagementProtectionV1(
                status="CONFIRMED",
                evidence_ref=held.evidence_ref,
                order_ref=order.algo_id,
                stop_price=stop_price,
                quantity=UNKNOWN if order.quantity is None else order.quantity,
                observed_ns=stop_time,
                whole=order.close_position,
            )
        terms: ManagementInstrumentTermsV1 | ManagementUnknown = UNKNOWN
        if spec is not None and spec.min_notional is not None:
            terms = ManagementInstrumentTermsV1(
                evidence_ref=content_id("evd_", spec.model_dump(mode="python")),
                tick_size=spec.tick,
                quantity_step=spec.step,
                min_quantity=spec.min_qty,
                max_quantity=spec.max_qty,
                min_notional=spec.min_notional,
            )
        return ManagementPositionV1(
            trade_ref=held.position.trade_ref,
            state_ver=held.position.state_ver,
            instrument=position.key,
            side=PositionDirection.LONG
            if position.signed_quantity > 0
            else PositionDirection.SHORT,
            quantity=abs(position.signed_quantity),
            current_stop=stop_price,
            history=unknown_management_history(),
            present=ManagementPresentV1(
                mark_price=mark,
                mark_observed_ns=mark_observed,
                protection=stop,
                instrument_terms=terms,
                risk=UNKNOWN,
            ),
        )


def recovered_management_job(
    pack: ManagementPack,
    *,
    provider_id: ProviderId,
    account_id: str,
    model_id: str,
    original_request_ref: str,
    deadline_utc_ns: int,
    operation_horizon: ManagementOperationHorizonV1 | None = None,
) -> BrainJob:
    """Build the existing management job from an explicit routing/deadline owner."""
    scope = management_scope_of(
        pack, original_request_ref=original_request_ref, deadline_utc_ns=deadline_utc_ns
    )
    request = ManagementCallRequest(
        request_id=management_request_id_of(scope.review_id, provider_id),
        cycle_id=scope.review_id,
        role=Role.FINAL,
        purpose=CallPurpose.DECISION,
        output_schema_id="review.v2",
        pack_sha256=pack.pack_sha256,
        pack_ref=pack.pack_ref,
        system_text=management_system_text(pack.pack_ref),
        user_text=pack.document.decode("ascii"),
        model_id=model_id,
        account_id=account_id,
        deadline_utc_ns=deadline_utc_ns,
        scope_kind="MANAGEMENT",
        scope=scope,
    )
    return BrainJob(
        provider_id=provider_id,
        request=request,
        episode_id=scope.episode_id,
        symbol=None,
        round_no=0,
        attempt=0,
        pack=None,
        probe_echo=None,
        invocation=InvocationIntent(InvocationKind.FINAL, probe_only=False),
        management=PreparedManagementContext(request, pack, operation_horizon=operation_horizon),
    )


def submit_recovered_management(  # noqa: PLR0913 -- Bind the original provider and horizon.
    runtime: BrainRuntime,
    pack: ManagementPack,
    *,
    provider_id: ProviderId,
    account_id: str,
    model_id: str,
    original_request_ref: str,
    deadline_utc_ns: int,
    operation_horizon: ManagementOperationHorizonV1 | None = None,
) -> Future[CallReceipt]:
    """Use the one existing P9 queue and its durable request/debit lifecycle."""
    return runtime.submit_management_review_job(
        recovered_management_job(
            pack,
            provider_id=provider_id,
            account_id=account_id,
            model_id=model_id,
            original_request_ref=original_request_ref,
            deadline_utc_ns=deadline_utc_ns,
            operation_horizon=operation_horizon,
        )
    )
