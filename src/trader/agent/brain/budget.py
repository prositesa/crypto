"""B7 replayable provider budgets and in-flight slots over the actual Core journal.

Admission fsyncs AI_DISPATCH before a transport may send. Uncertain delivery is
charged, never refunded; completed calls release only slots, not window debits.
No timer, account switching, provider call, readiness or second database owner.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal, overload

from trader.agent.brain.completion import ordinary_completion_matches, ordinary_native_invoked
from trader.agent.brain.duration_projection import DurationProjection, DurationProjectionError
from trader.agent.brain.journal import BrainJournal, JournalBrokenError
from trader.agent.brain.settings import BrainSettings, ProviderBudget
from trader_domain.brain_catalog import ProviderId, Role
from trader_domain.brain_ids import MAX_INT64, request_id_of
from trader_domain.brain_records import (
    GENESIS_HASH,
    AdminVerb,
    AiCallPlannedRecordV2,
    AiCallRecord,
    AiCallRecordV2,
    AiCallRecordV3,
    AiCallRecordV4,
    AiCallRecordV5,
    AiDispatchRecord,
    AiDispatchRecordV2,
    AiDispatchRecordV3,
    AiDispatchRecordV4,
    AiInvocationRecordV4,
    BrainAdminRecord,
    CheckStatus,
    JournalEntry,
    ManagementReviewRecord,
    ManagementReviewRecordV2,
    NativeAiCall,
    NativeAiDispatch,
    ProviderBookState,
    ProviderStateRecord,
    RecordedClockObservationV1,
    WorkDeclaredRecordV1,
    read_entry,
)
from trader_domain.brain_wire import BrainReason, CallOutcome, CallPurpose, NativeCallCompletionV1
from trader_domain.clock import (
    DEFAULT_DRIFT_BOUND_PPM,
    NS_PER_S,
    PPM_DIVISOR,
    SECONDS_PER_DAY,
    WALL_CLOCK_ALLOWANCE_NS,
    Clock,
)

if TYPE_CHECKING:
    from collections.abc import Callable

SlotLifetime = Literal["LEGACY_UTC", "LIVE", "EXPIRED", "UNKNOWN"]

_HOUR_NS = 3600 * NS_PER_S
_DAY_NS = SECONDS_PER_DAY * NS_PER_S
_WEEK_NS = 7 * _DAY_NS
_LAST_RAMP_STAGE = 2


class BudgetRefusedError(RuntimeError):
    def __init__(self, reason: BrainReason, retry_utc_ns: int | None = None) -> None:
        self.reason = reason
        self.retry_utc_ns = retry_utc_ns
        self.retry_mono_ns: int | None = None
        super().__init__(reason.value)


@dataclass(frozen=True, slots=True)
class BudgetView:
    provider_id: ProviderId
    hour: int
    five_hours: int
    day: int
    week: int
    in_flight: int
    effective_cadence_s: int | None


def _time(value: object) -> int:
    if type(value) is not int or not 0 <= value <= MAX_INT64:
        raise BudgetRefusedError(BrainReason.STALE_RESPONSE)
    return value


def _native_released(
    entries: tuple[JournalEntry, ...],
    debit: NativeAiDispatch | None,
    completion: NativeCallCompletionV1 | None,
) -> bool:
    return (
        not isinstance(debit, AiDispatchRecordV3)
        or not ordinary_native_invoked(entries, debit)
        or ordinary_completion_matches(entries, debit, completion)
    )


def _require_work_completion(
    entries: tuple[JournalEntry, ...],
    record: AiCallRecordV4 | AiCallRecordV5,
) -> None:
    if isinstance(record, AiCallRecordV5) and not any(
        isinstance(before.record, AiInvocationRecordV4)
        and before.record_hash == record.invocation_record_hash
        and before.record.request_id == record.request_id
        and before.record.context.dispatch_record_hash == record.dispatch_record_hash
        for before in entries
    ):
        raise JournalBrokenError


def _debits(
    entries: tuple[JournalEntry, ...],
) -> tuple[dict[str, NativeAiDispatch], dict[str, NativeAiCall]]:
    dispatched: dict[str, NativeAiDispatch] = {}
    completed: dict[str, NativeAiCall] = {}
    dispatch_hashes: dict[str, str] = {}
    result_ids: set[str] = set()
    for index, entry in enumerate(entries):
        record = entry.record
        if isinstance(
            record, (AiDispatchRecord, AiDispatchRecordV2, AiDispatchRecordV3, AiDispatchRecordV4)
        ):
            if record.request_id in dispatched or record.request_id in completed:
                raise JournalBrokenError
            dispatched[record.request_id] = record
            dispatch_hashes[record.request_id] = entry.record_hash
        elif isinstance(record, AiCallRecordV4 | AiCallRecordV5):
            if (
                record.request_id in result_ids
                or dispatched.get(record.request_id) != record.dispatch
                or dispatch_hashes.get(record.request_id) != record.dispatch_record_hash
            ):
                raise JournalBrokenError
            _require_work_completion(entries[:index], record)
            result_ids.add(record.request_id)
            if _native_released(
                entries[:index],
                record.dispatch,
                record.native_completion if isinstance(record, AiCallRecordV4) else None,
            ):
                completed[record.request_id] = record
        elif isinstance(record, (AiCallRecord, AiCallRecordV2, AiCallRecordV3)):
            if record.request_id in result_ids:
                raise JournalBrokenError
            result_ids.add(record.request_id)
            debit = dispatched.get(record.request_id)
            if debit is not None and (
                debit.provider_id,
                debit.account_id,
                debit.model_id,
                debit.role,
                debit.purpose,
            ) != (
                record.result.provider_id,
                record.result.account_id,
                record.result.model,
                record.role,
                record.purpose,
            ):
                raise JournalBrokenError
            if debit is not None and (
                (debit.scope if isinstance(debit, AiDispatchRecordV2) else None)
                != (record.scope if isinstance(record, AiCallRecordV2) else None)
            ):
                raise JournalBrokenError
            if _native_released(entries[:index], debit, record.result.native_completion):
                completed[record.request_id] = record
    return dispatched, completed


def _repair_scope(record: NativeAiDispatch) -> tuple[object, ...]:
    return (
        record.provider_id,
        record.account_id,
        record.model_id,
        record.cycle_id,
        record.episode_id,
        record.symbol,
        record.role,
        record.purpose,
        record.round_no,
        record.output_schema_id,
        record.pack_sha256,
        record.pack_ref,
        record.charter_sha256,
        record.context_ref,
        record.context_generation,
        record.context_sha256,
        record.deadline_utc_ns,
        record.scope if isinstance(record, AiDispatchRecordV2) else None,
    )


def _checked_original(debit: NativeAiDispatch, result: NativeAiCall) -> bool:
    if isinstance(result, AiCallRecordV4 | AiCallRecordV5):
        # A completed security refusal grants no automatic repair or new debit.
        return False
    declared = (
        result.request_id,
        result.cycle_id,
        result.episode_id,
        result.symbol,
        result.role,
        result.purpose,
        result.round_no,
        result.attempt,
        result.output_schema_id,
        result.pack_sha256,
        result.pack_ref,
        result.prompt_sha256,
        result.deadline_utc_ns,
    )
    original = (
        debit.request_id,
        debit.cycle_id,
        debit.episode_id,
        debit.symbol,
        debit.role,
        debit.purpose,
        debit.round_no,
        debit.attempt,
        debit.output_schema_id,
        debit.pack_sha256,
        debit.pack_ref,
        debit.prompt_sha256,
        debit.deadline_utc_ns,
    )
    return (
        declared == original
        and (result.scope if isinstance(result, AiCallRecordV2) else None)
        == (debit.scope if isinstance(debit, AiDispatchRecordV2) else None)
        and result.result.outcome is CallOutcome.OK
        and result.check is CheckStatus.ABSTAIN
        and result.check_reason is BrainReason.INVALID_OUTPUT
        and bool(result.check_message)
        and debit.at_utc_ns
        <= result.result.started_utc_ns
        <= result.result.received_utc_ns
        <= result.at_utc_ns
        <= debit.deadline_utc_ns
    )


def _invalid_repair(
    record: NativeAiDispatch,
    dispatches: dict[str, NativeAiDispatch],
    completed: dict[str, NativeAiCall],
) -> bool:
    # An attempt number supplied by a caller is never enough. Only the actual
    # native journal's real debit + Core-checked invalid result can exempt this
    # same-context repair from the cycle cadence. This is accounting, not auth.
    if (
        isinstance(record, AiDispatchRecordV4)
        or record.attempt != 1
        or record.role is not Role.FORECASTER
        or record.purpose is not CallPurpose.DECISION
    ):
        return False
    first_id = request_id_of(record.cycle_id, Role.FORECASTER, record.provider_id, 0)
    debit, result = dispatches.get(first_id), completed.get(first_id)
    if debit is None or result is None:
        return False
    return (
        _repair_scope(record) == _repair_scope(debit)
        and _checked_original(debit, result)
        and result.at_utc_ns <= record.at_utc_ns
    )


def _ramp_stage(started: int, at: int, stage: int) -> tuple[int, int]:
    while stage < _LAST_RAMP_STAGE and at - started >= _DAY_NS:
        started += _DAY_NS
        stage += 1
    return started, stage


class CallBudget:
    def __init__(
        self,
        journal: BrainJournal,
        clock: Clock,
        settings: BrainSettings,
        *,
        management_slot: Callable[[NativeAiDispatch, tuple[JournalEntry, ...]], SlotLifetime]
        | None = None,
        clock_observation: Callable[[], RecordedClockObservationV1 | None] | None = None,
        ordinary_clock: Callable[
            [AiDispatchRecordV3, tuple[JournalEntry, ...]], RecordedClockObservationV1 | None
        ]
        | None = None,
    ) -> None:
        if type(journal) is not BrainJournal or type(settings) is not BrainSettings:
            raise ValueError("BRAIN_BUDGET_OWNER_REQUIRED")
        self._journal = journal
        self._clock = clock
        self._management_slot = management_slot
        self._clock_observation = clock_observation
        self._ordinary_clock = ordinary_clock
        self._settings = BrainSettings(
            settings.budgets,
            settings.enabled,
            settings.max_concurrent_calls,
            settings.configured_cadence_s,
            settings.frame_timeout_ms,
        )
        self._last_mono: int | None = None
        self._last_utc: int | None = None
        self._anchor_mono: int | None = None
        self._anchor_utc: int | None = None

    def configure(self, settings: BrainSettings) -> None:
        """Replace only validated limits; never reset ledger or clock progress anchors."""
        if type(settings) is not BrainSettings:
            raise ValueError("BRAIN_SETTINGS_REFUSED")
        fresh = BrainSettings(
            settings.budgets,
            settings.enabled,
            settings.max_concurrent_calls,
            settings.configured_cadence_s,
            settings.frame_timeout_ms,
        )
        self._settings = fresh

    def _now(self, captured: RecordedClockObservationV1 | None = None) -> int:
        utc, mono = (
            (_time(self._clock.now_utc_ns()), _time(self._clock.monotonic_ns()))
            if captured is None
            else (_time(captured.host_utc_ns), _time(captured.monotonic_after_ns))
        )
        if self._last_mono is not None and (
            mono < self._last_mono or self._last_utc is None or utc < self._last_utc
        ):
            raise BudgetRefusedError(BrainReason.STALE_RESPONSE)
        if self._anchor_mono is None:
            self._anchor_mono, self._anchor_utc = mono, utc
        elif self._anchor_utc is None:
            raise BudgetRefusedError(BrainReason.STALE_RESPONSE)
        elapsed = mono - self._anchor_mono
        if (
            abs((utc - self._anchor_utc) - elapsed)
            > WALL_CLOCK_ALLOWANCE_NS + elapsed * DEFAULT_DRIFT_BOUND_PPM // PPM_DIVISOR
        ):
            raise BudgetRefusedError(BrainReason.STALE_RESPONSE)
        # Existing clock.py _sample_cause/_offset_allowance_ns progress rule;
        # this is a local stability guard, not a fabricated offset observation.
        # Keep the original anchor so many small wall steps cannot launder it.
        self._last_utc, self._last_mono = utc, mono
        return utc

    def _ledger(
        self, now: int
    ) -> tuple[tuple[JournalEntry, ...], dict[str, NativeAiDispatch], dict[str, NativeAiCall]]:
        entries = self._journal.replay()
        if any(entry.record.at_utc_ns > now for entry in entries):
            raise BudgetRefusedError(BrainReason.STALE_RESPONSE)
        dispatches, completed = _debits(entries)
        return entries, dispatches, completed

    def _cadence(
        self,
        provider: ProviderId,
        limits: ProviderBudget,
        entries: tuple[JournalEntry, ...],
        now: int,
    ) -> int | None:
        enabled = [
            entry.record.at_utc_ns
            for entry in entries
            if isinstance(entry.record, BrainAdminRecord)
            and entry.record.provider_id is provider
            and entry.record.verb is AdminVerb.PROVIDER_ENABLE
        ]
        if not enabled:
            return None
        if not limits.ramp:
            return self._settings.configured_cadence_s
        started, stage = enabled[-1], 0
        for entry in entries:
            record = entry.record
            if (
                isinstance(record, ProviderStateRecord)
                and record.provider_id is provider
                and record.state is ProviderBookState.QUOTA
                and record.at_utc_ns >= enabled[-1]
            ):
                started, stage = _ramp_stage(started, record.at_utc_ns, stage)
                stage, started = max(0, stage - 1), record.at_utc_ns
        _, stage = _ramp_stage(started, now, stage)
        return max(
            self._settings.configured_cadence_s,
            (3600, 1800, self._settings.configured_cadence_s)[stage],
        )

    @staticmethod
    def _calls(
        provider: ProviderId,
        dispatches: dict[str, NativeAiDispatch],
        completed: dict[str, NativeAiCall],
    ) -> tuple[int, ...]:
        # Legacy completed v1 calls still count; adding dispatch records never double-debits them.
        return tuple(
            record.at_utc_ns for record in dispatches.values() if record.provider_id is provider
        ) + tuple(
            record.result.started_utc_ns
            for key, record in completed.items()
            if not isinstance(record, AiCallRecordV4 | AiCallRecordV5)
            and key not in dispatches
            and record.result.provider_id is provider
        )

    def _occupied(
        self,
        entries: tuple[JournalEntry, ...],
        dispatched: dict[str, NativeAiDispatch],
        completed: dict[str, NativeAiCall],
        now: int,
    ) -> tuple[tuple[NativeAiDispatch, SlotLifetime], ...]:
        """Project unfinished debits; uncertainty never certifies native retirement."""
        occupied: list[tuple[NativeAiDispatch, SlotLifetime]] = []
        for key, debit in dispatched.items():
            if key in completed:
                continue
            state: SlotLifetime = "LEGACY_UTC"
            if isinstance(debit, AiDispatchRecordV3) and ordinary_native_invoked(entries, debit):
                occupied.append((debit, "UNKNOWN"))
                continue
            if isinstance(debit, AiDispatchRecordV2 | AiDispatchRecordV4) or (
                isinstance(debit, AiDispatchRecordV3) and debit.coordinator_call_window is not None
            ):
                if self._management_slot is not None:
                    state = self._management_slot(debit, entries)
                elif isinstance(debit, AiDispatchRecordV4 | AiDispatchRecordV3):
                    state = "UNKNOWN"
                else:
                    originals = [
                        e.record
                        for e in entries
                        if isinstance(e.record, ManagementReviewRecord)
                        and e.record.request_id == key
                    ]
                    if len(originals) != 1 or (
                        isinstance(originals[0], ManagementReviewRecordV2)
                        and originals[0].operation_horizon is not None
                    ):
                        state = "UNKNOWN"
            if state in {"LIVE", "UNKNOWN"} or (
                state == "LEGACY_UTC" and debit.deadline_utc_ns >= now
            ):
                occupied.append((debit, state))
        return tuple(occupied)

    def view(self, provider: ProviderId) -> BudgetView:
        limits = self._settings.budget(provider)
        now = self._now()
        entries, dispatches, completed = self._ledger(now)
        calls = self._calls(provider, dispatches, completed)
        pending = sum(
            record.provider_id is provider
            for record, _ in self._occupied(entries, dispatches, completed, now)
        )
        hour, five_hours, day, week = (
            sum(now - at < window for at in calls)
            for window in (_HOUR_NS, 5 * _HOUR_NS, _DAY_NS, _WEEK_NS)
        )
        return BudgetView(
            provider,
            hour,
            five_hours,
            day,
            week,
            pending,
            self._cadence(provider, limits, entries, now),
        )

    def view_observed(
        self, provider: ProviderId, observation: RecordedClockObservationV1
    ) -> BudgetView:
        """Same original counters at a supplied owner-observed prefix, no grant."""
        try:
            entries = self._journal.replay()
            projection = DurationProjection(entries, observation)
            dispatched, completed = _debits(entries)
            calls = self._charge_entries(provider, entries, dispatched, completed)
            counts = tuple(
                sum((age := projection.age_lower(entry)) is None or age < window for entry in calls)
                for window in (_HOUR_NS, 5 * _HOUR_NS, _DAY_NS, _WEEK_NS)
            )
            pending = sum(
                row.provider_id is provider
                for row, _ in self._occupied_owned(dispatched, completed)
            )
            cadence = self._cadence_owned(
                provider, self._settings.budget(provider), entries, projection
            )
        except DurationProjectionError as error:
            raise BudgetRefusedError(BrainReason.STALE_RESPONSE) from error
        hour, five_hours, day, week = counts
        return BudgetView(provider, hour, five_hours, day, week, pending, cadence)

    def check_probe_availability(self, provider: ProviderId, account: str) -> None:
        """Inspect original PROBE limits without admission or a durable effect.

        This projection supplies only an expected refusal and its native retry
        time. Original reserve remains authoritative after any intervening work.
        """
        if type(provider) is not ProviderId or type(account) is not str:
            raise ValueError("BRAIN_PROBE_AVAILABILITY_REFUSED")
        now = self._now()
        limits = self._settings.budget(provider)
        entries, dispatched, completed = self._ledger(now)
        if provider not in self._settings.enabled:
            raise BudgetRefusedError(BrainReason.DISABLED)
        self._admit(provider, account, limits, (entries, dispatched, completed), now)

    def _admit(
        self,
        provider: ProviderId,
        account: str,
        limits: ProviderBudget,
        ledger: tuple[
            tuple[JournalEntry, ...], dict[str, NativeAiDispatch], dict[str, NativeAiCall]
        ],
        now: int,
    ) -> int:
        """The one shared admission verdict of reserve and the PROBE availability check."""
        entries, dispatched, completed = ledger
        self._parked(entries, provider, account, now)
        calls = self._calls(provider, dispatched, completed)
        self._windows(limits, calls, now)
        pending = self._occupied(entries, dispatched, completed, now)
        global_busy = len(pending) >= self._settings.max_concurrent_calls
        if (
            global_busy
            or sum(row.provider_id is provider for row, _ in pending) >= limits.max_parallel
        ):
            # Only the legacy contract supplies a UTC retry. An original native
            # cap or UNKNOWN occupation cannot be projected into a new UTC deadline.
            retry = (
                min(row.deadline_utc_ns for row, state in pending if state == "LEGACY_UTC") + 1
                if not any(
                    state != "LEGACY_UTC" and (global_busy or row.provider_id is provider)
                    for row, state in pending
                )
                else None
            )
            raise BudgetRefusedError(BrainReason.SLOT_BUSY, retry)
        cadence = self._cadence(provider, limits, entries, now)
        if cadence is None:
            raise BudgetRefusedError(BrainReason.DISABLED)
        return cadence

    @overload
    def reserve(self, record: AiDispatchRecord) -> AiDispatchRecord: ...

    @overload
    def reserve(self, record: AiDispatchRecordV2) -> AiDispatchRecordV2: ...

    @overload
    def reserve(self, record: AiDispatchRecordV3) -> AiDispatchRecordV3: ...

    @overload
    def reserve(self, record: AiDispatchRecordV4) -> AiDispatchRecordV4: ...

    @overload
    def reserve(self, record: NativeAiDispatch) -> NativeAiDispatch: ...

    def reserve(self, record: NativeAiDispatch) -> NativeAiDispatch:
        if type(record) not in {
            AiDispatchRecord,
            AiDispatchRecordV2,
            AiDispatchRecordV3,
            AiDispatchRecordV4,
        }:
            raise ValueError("NATIVE_DISPATCH_REQUIRED")
        held = read_entry(JournalEntry.seal(GENESIS_HASH, record).line()).record
        if (
            type(held) is not AiDispatchRecord
            and type(held) is not AiDispatchRecordV2
            and type(held) is not AiDispatchRecordV3
            and type(held) is not AiDispatchRecordV4
        ):
            raise ValueError("NATIVE_DISPATCH_REQUIRED")
        entries = self._journal.replay()
        owned = self._owned_observation(held, entries)
        if owned is not None:
            original, owned_clock = owned
            return self._reserve_owned(original, entries, owned_clock)
        captured = self._clock_observation() if self._clock_observation else None
        now = self._now(captured)
        entries, dispatched, completed = self._ledger(now)
        ordinary = (
            self._management_slot(held, entries)
            if isinstance(held, AiDispatchRecordV3)
            and held.coordinator_call_window is None
            and self._management_slot is not None
            else "LEGACY_UTC"
        )
        if ordinary == "UNKNOWN":
            raise BudgetRefusedError(BrainReason.STALE_RESPONSE)
        if held.at_utc_ns > now or (
            ordinary != "LIVE"
            and not isinstance(held, AiDispatchRecordV4)
            and held.deadline_utc_ns < now
        ):
            raise BudgetRefusedError(BrainReason.LATE)
        held = type(record).model_validate(
            {**held.model_dump(mode="python"), "at_utc_ns": now}, strict=True
        )
        held = self._stamp_dispatch(held, entries, captured)
        limits = self._settings.budget(held.provider_id)
        if isinstance(held, AiDispatchRecordV4):
            self._work_plan(held, entries)
        if isinstance(held, AiDispatchRecordV4) and (
            self._management_slot is None or self._management_slot(held, entries) != "LIVE"
        ):
            raise BudgetRefusedError(BrainReason.STALE_RESPONSE)
        if held.provider_id not in self._settings.enabled:
            raise BudgetRefusedError(BrainReason.DISABLED)
        if held.request_id in dispatched or held.request_id in completed:
            raise BudgetRefusedError(BrainReason.PACING_DEFERRED)
        cadence = self._admit(
            held.provider_id, held.account_id, limits, (entries, dispatched, completed), now
        )
        repair = _invalid_repair(held, dispatched, completed)
        if (
            not isinstance(held, AiDispatchRecordV4)
            and held.role is Role.FORECASTER
            and held.attempt == 1
            and not repair
        ):
            raise BudgetRefusedError(BrainReason.PACING_DEFERRED)
        forecasts = [
            row.at_utc_ns
            for row in dispatched.values()
            if row.provider_id is held.provider_id
            and row.purpose is CallPurpose.DECISION
            and row.role is Role.FORECASTER
        ]
        if (
            held.purpose is CallPurpose.DECISION
            and held.role is Role.FORECASTER
            and forecasts
            and now - max(forecasts) < cadence * NS_PER_S
            and not repair
        ):
            raise BudgetRefusedError(
                BrainReason.PACING_DEFERRED, max(forecasts) + cadence * NS_PER_S
            )
        # Synchronous journal append/fsync contains no await, so reserve is event-loop atomic.
        self._journal.append(held)
        return held

    @staticmethod
    def _work_plan(record: AiDispatchRecordV4, entries: tuple[JournalEntry, ...]) -> None:
        declarations = [e for e in entries if e.record_hash == record.declaration_record_hash]
        plans = [e for e in entries if e.record_hash == record.planned_record_hash]
        if (
            len(declarations) != 1
            or not isinstance(declarations[0].record, WorkDeclaredRecordV1)
            or len(plans) != 1
            or not isinstance(plans[0].record, AiCallPlannedRecordV2)
        ):
            raise BudgetRefusedError(BrainReason.STALE_RESPONSE)
        declaration, plan = declarations[0].record, plans[0].record
        window, operation = record.call_window, declaration.operation_window
        if (
            entries.index(declarations[0]) >= entries.index(plans[0])
            or plan.request.binding != record.binding
            or plan.request.declaration_record_hash != declarations[0].record_hash
            or (window.boot_id, window.time_namespace)
            != (operation.boot_id, operation.time_namespace)
            or not operation.issued_mono_ns
            <= window.issued_mono_ns
            < window.expires_mono_ns
            <= operation.expires_mono_ns
            or not any(item == record.binding.definition.work for item in declaration.graph.items)
        ):
            raise BudgetRefusedError(BrainReason.STALE_RESPONSE)

    def _owned_observation(
        self, held: NativeAiDispatch, entries: tuple[JournalEntry, ...]
    ) -> tuple[AiDispatchRecordV3, RecordedClockObservationV1] | None:
        if not isinstance(held, AiDispatchRecordV3) or held.coordinator_call_window is not None:
            return None
        state = (
            self._management_slot(held, entries)
            if self._management_slot is not None
            else "LEGACY_UTC"
        )
        if state == "UNKNOWN":
            raise BudgetRefusedError(BrainReason.STALE_RESPONSE)
        if state != "LIVE":
            return None
        point = self._ordinary_clock(held, entries) if self._ordinary_clock else None
        if point is None:
            raise BudgetRefusedError(BrainReason.STALE_RESPONSE)
        return held, point

    @staticmethod
    def _stamp_dispatch(
        held: NativeAiDispatch,
        entries: tuple[JournalEntry, ...],
        captured: RecordedClockObservationV1 | None,
    ) -> NativeAiDispatch:
        if captured is None:
            return held
        if captured.prefix_hash != (entries[-1].record_hash if entries else GENESIS_HASH):
            raise BudgetRefusedError(BrainReason.STALE_RESPONSE)
        return type(held).model_validate(
            {**held.model_dump(mode="python"), "clock_observation": captured}, strict=True
        )

    def _parked_owned(
        self,
        provider: ProviderId,
        account: str,
        entries: tuple[JournalEntry, ...],
        projection: DurationProjection,
    ) -> None:
        states: dict[str | None, ProviderStateRecord] = {}
        for entry in entries:
            row = entry.record
            if (
                isinstance(row, ProviderStateRecord)
                and row.provider_id is provider
                and row.account_id in {None, account}
            ):
                states[row.account_id] = row
        for row in states.values():
            if projection.parked(row):
                raise self._owned_refusal(
                    BrainReason.QUOTA_EXHAUSTED
                    if row.state is ProviderBookState.QUOTA
                    else BrainReason.CLI_ERROR
                )

    @staticmethod
    def _occupied_owned(
        dispatched: dict[str, NativeAiDispatch], completed: dict[str, NativeAiCall]
    ) -> tuple[tuple[NativeAiDispatch, SlotLifetime], ...]:
        # Established completed contracts remain exactly _debits'. No unfinished
        # debit is retired by a wall label or by a logical role/legacy expiry.
        return tuple(
            (debit, "UNKNOWN") for key, debit in dispatched.items() if key not in completed
        )

    @staticmethod
    def _charge_entries(
        provider: ProviderId,
        entries: tuple[JournalEntry, ...],
        dispatched: dict[str, NativeAiDispatch],
        completed: dict[str, NativeAiCall],
    ) -> tuple[JournalEntry, ...]:
        charges: list[JournalEntry] = []
        for entry in entries:
            row = entry.record
            if isinstance(
                row, (AiDispatchRecord, AiDispatchRecordV2, AiDispatchRecordV3, AiDispatchRecordV4)
            ):
                if row.provider_id is provider:
                    charges.append(entry)
            elif (
                isinstance(row, (AiCallRecord, AiCallRecordV2, AiCallRecordV3))
                and row.result.provider_id is provider
                and row.request_id not in dispatched
                and completed.get(row.request_id) == row
            ):
                charges.append(entry)
        return tuple(charges)

    @staticmethod
    def _owned_refusal(reason: BrainReason, retry_mono_ns: int | None = None) -> BudgetRefusedError:
        error = BudgetRefusedError(reason)
        error.retry_mono_ns = retry_mono_ns
        return error

    def _cadence_owned(
        self,
        provider: ProviderId,
        limits: ProviderBudget,
        entries: tuple[JournalEntry, ...],
        projection: DurationProjection,
    ) -> int | None:
        enabled = [
            (index, entry)
            for index, entry in enumerate(entries)
            if isinstance(entry.record, BrainAdminRecord)
            and entry.record.provider_id is provider
            and entry.record.verb is AdminVerb.PROVIDER_ENABLE
        ]
        if not enabled:
            return None
        if not limits.ramp:
            return self._settings.configured_cadence_s
        enabled_index, origin = enabled[-1]
        stage = 0
        started = projection.upper_bound(origin)
        for entry in entries[enabled_index + 1 :]:
            row = entry.record
            if (
                isinstance(row, ProviderStateRecord)
                and row.provider_id is provider
                and row.state is ProviderBookState.QUOTA
            ):
                at = projection.upper_bound(entry)
                before = projection.lower_bound(entry)
                # Prove the full interval with quota-before minus enable-after.
                # A later prefix can bound an old event's age, not its earliest
                # occurrence; bracket uncertainty cannot accelerate the ramp.
                if before is not None and started is not None and before >= started:
                    _, stage = _ramp_stage(started, before, stage)
                stage = max(0, stage - 1)
                started = at
        if started is not None:
            if projection.current.monotonic_before_ns < started:
                raise DurationProjectionError("MONOTONIC_RAMP_REGRESSED")
            _, stage = _ramp_stage(started, projection.current.monotonic_before_ns, stage)
        return max(
            self._settings.configured_cadence_s,
            (3600, 1800, self._settings.configured_cadence_s)[stage],
        )

    def _windows_owned(
        self,
        limits: ProviderBudget,
        calls: tuple[JournalEntry, ...],
        projection: DurationProjection,
    ) -> None:
        retries: list[int] = []
        uncertain = False
        caps = (
            limits.max_calls_hour,
            limits.max_calls_5h,
            limits.max_calls_day,
            limits.max_calls_week,
        )
        for cap, window in zip(caps, (_HOUR_NS, 5 * _HOUR_NS, _DAY_NS, _WEEK_NS), strict=True):
            active = [
                entry
                for entry in calls
                if (age := projection.age_lower(entry)) is None or age < window
            ]
            if cap == 0:
                raise self._owned_refusal(BrainReason.PACING_DEFERRED)
            if cap is not None and len(active) >= cap:
                expiries = [projection.ready_mono(entry, window) for entry in active]
                uncertain = uncertain or any(at is None for at in expiries)
                known = sorted(at for at in expiries if at is not None)
                if not uncertain:
                    retries.append(known[len(active) - cap])
        gap = limits.min_gap_s * NS_PER_S
        if gap:
            for entry in calls:
                age = projection.age_lower(entry)
                if age is None or age < gap:
                    ready = projection.ready_mono(entry, gap)
                    if ready is None:
                        uncertain = True
                    else:
                        retries.append(ready)
        if uncertain or retries:
            raise self._owned_refusal(
                BrainReason.PACING_DEFERRED,
                None if uncertain else max(retries),
            )

    def _reserve_owned(
        self,
        held: AiDispatchRecordV3,
        entries: tuple[JournalEntry, ...],
        captured: RecordedClockObservationV1,
    ) -> AiDispatchRecordV3:
        """All original K18 checks over the same physical ledger and owned time."""
        try:
            projection = DurationProjection(entries, captured)
            dispatched, completed = _debits(entries)
            provider, account = held.provider_id, held.account_id
            limits = self._settings.budget(provider)
            if provider not in self._settings.enabled:
                raise self._owned_refusal(BrainReason.DISABLED)
            if held.request_id in dispatched or held.request_id in completed:
                raise self._owned_refusal(BrainReason.PACING_DEFERRED)
            self._parked_owned(provider, account, entries, projection)
            calls = self._charge_entries(provider, entries, dispatched, completed)
            self._windows_owned(limits, calls, projection)
            pending = self._occupied_owned(dispatched, completed)
            if (
                len(pending) >= self._settings.max_concurrent_calls
                or sum(row.provider_id is provider for row, _ in pending) >= limits.max_parallel
            ):
                # Native logical time does not imply physical retirement.
                raise self._owned_refusal(BrainReason.SLOT_BUSY)
            cadence = self._cadence_owned(provider, limits, entries, projection)
            if cadence is None:
                raise self._owned_refusal(BrainReason.DISABLED)
            repair = _invalid_repair(held, dispatched, completed)
            if held.role is Role.FORECASTER and held.attempt == 1 and not repair:
                raise self._owned_refusal(BrainReason.PACING_DEFERRED)
            forecasts = tuple(
                entry
                for entry in entries
                if isinstance(
                    entry.record,
                    (AiDispatchRecord, AiDispatchRecordV2, AiDispatchRecordV3, AiDispatchRecordV4),
                )
                and entry.record.provider_id is provider
                and entry.record.purpose is CallPurpose.DECISION
                and entry.record.role is Role.FORECASTER
            )
            if held.role is Role.FORECASTER and not repair:
                for entry in forecasts:
                    age = projection.age_lower(entry)
                    if age is None or age < cadence * NS_PER_S:
                        raise self._owned_refusal(
                            BrainReason.PACING_DEFERRED,
                            projection.ready_mono(entry, cadence * NS_PER_S),
                        )
            native = AiDispatchRecordV3.model_validate(
                {
                    **held.model_dump(mode="python"),
                    "at_utc_ns": captured.host_utc_ns,
                    "clock_observation": captured,
                },
                strict=True,
            )
        except DurationProjectionError as error:
            raise BudgetRefusedError(BrainReason.STALE_RESPONSE) from error
        self._journal.append(native)
        return native

    @staticmethod
    def _windows(limits: ProviderBudget, calls: tuple[int, ...], now: int) -> None:
        caps = (
            limits.max_calls_hour,
            limits.max_calls_5h,
            limits.max_calls_day,
            limits.max_calls_week,
        )
        retries = []
        for cap, window in zip(caps, (_HOUR_NS, 5 * _HOUR_NS, _DAY_NS, _WEEK_NS), strict=True):
            active = sorted(at for at in calls if now - at < window)
            if cap == 0:
                raise BudgetRefusedError(BrainReason.PACING_DEFERRED)
            if cap is not None and len(active) >= cap:
                retries.append(active[len(active) - cap] + window)
        if retries:
            raise BudgetRefusedError(BrainReason.PACING_DEFERRED, max(retries))
        if calls and now - max(calls) < limits.min_gap_s * NS_PER_S:
            raise BudgetRefusedError(
                BrainReason.PACING_DEFERRED, max(calls) + limits.min_gap_s * NS_PER_S
            )

    @staticmethod
    def _parked(
        entries: tuple[JournalEntry, ...], provider: ProviderId, account: str, now: int
    ) -> None:
        states: dict[str | None, ProviderStateRecord] = {}
        for entry in entries:
            row = entry.record
            if (
                isinstance(row, ProviderStateRecord)
                and row.provider_id is provider
                and row.account_id in {None, account}
            ):
                states[row.account_id] = row
        if any(
            row.state is ProviderBookState.QUOTA
            and (row.until_utc_ns is None or now < row.until_utc_ns)
            for row in states.values()
        ):
            until = (
                None
                if any(
                    row.until_utc_ns is None
                    for row in states.values()
                    if row.state is ProviderBookState.QUOTA
                )
                else max(
                    row.until_utc_ns or 0
                    for row in states.values()
                    if row.state is ProviderBookState.QUOTA
                )
            )
            raise BudgetRefusedError(BrainReason.QUOTA_EXHAUSTED, until)
