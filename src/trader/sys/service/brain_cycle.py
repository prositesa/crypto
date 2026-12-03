"""B8 privileged composition: actual persisted packs, owned exchange clock and settings.

The pure compiler is bound only with the owned observation port. Runtime still
requires the actual charter, provider context and current admission facts; this
composition grants no readiness or native execution authority.
"""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING, cast

from trader.agent.brain.baselines import BaselineBook, BaselineRefusedError, CapturedBaselinePack
from trader.agent.brain.candidates import CandidateBook
from trader.agent.brain.cycle import BrainCycleEngine, CyclePolicy, CycleRefusedError
from trader.agent.brain.discussion_engine import DiscussionEngine
from trader.agent.brain.pool import ForecastPool
from trader.agent.brain.prompts import (
    CompiledBrainCall,
    compile_discussion_call,
    compile_forecast_call,
)
from trader.agent.brain.risk_feedback import OriginalRiskFeedback
from trader.agent.brain.self_review import build_self_review
from trader.config.brain_keys import (
    AI_EARLY_CADENCE_S,
    AI_EARLY_CYCLE_OFFSET_S,
    AI_EARLY_ENABLED,
    AI_EARLY_FORECAST_DEADLINE_S,
    AI_EARLY_HORIZONS_S,
    AI_EARLY_SYMBOLS,
    DEBATE_DEDUPE_S,
    DEBATE_DRIFT_SIGMA,
    DEBATE_MAX_PER_DAY,
    DEBATE_ROUNDS,
    ENSEMBLE_CANDIDATE_MIN_EDGE,
    ENSEMBLE_LOCAL_WEIGHT_CAP,
    ENSEMBLE_MODE,
    ENSEMBLE_POOL_MIN_OK,
    EPISODE_ADVISOR_TIMEOUT_S,
    EPISODE_FINAL_TIMEOUT_S,
    EPISODE_MAX_REPAIR,
    ROUTING_MODE,
    EnsembleMode,
    RoutingMode,
)
from trader.config.keys import default_registry
from trader.sys.service.brain_admin import SettingsFile
from trader.sys.service.brain_baselines import baseline_policy
from trader.sys.service.brain_packs import PackStore
from trader_domain.brain_catalog import Role
from trader_domain.brain_ensemble import DEFAULT_ROUTING, MAX_MIN_OK, EnsemblePolicy
from trader_domain.brain_ids import MAX_INT64
from trader_domain.brain_pack import EvidencePack
from trader_domain.brain_records import (
    CandidateRecord,
    CyclePolicySnapshotV1,
    CycleStartedRecordV3,
    EnsemblePolicySnapshotV1,
    ExchangeTimingV1,
    GateVerdict,
    RoutingSnapshotV1,
)
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import NS_PER_MS, ClockOffsetUnavailableError
from trader_domain.clock_service import ObservedExchangeTime

if TYPE_CHECKING:
    from collections.abc import Callable
    from decimal import Decimal

    from trader.agent.brain.cycle import CycleHandoff
    from trader.agent.brain.debate import Episode, RoleCall
    from trader.agent.brain.discussion import RoundMaterial
    from trader.agent.brain.discussion_engine import SeatRoute
    from trader.agent.brain.pack import PackBuild
    from trader.agent.brain.routing import ForecastRoute
    from trader.agent.brain.runtime import BrainRuntime
    from trader.config.registry import Key
    from trader_domain.clock_service import OwnedExchangeTime


def cycle_policy(files: SettingsFile) -> CyclePolicy:
    if type(files) is not SettingsFile:
        raise CycleRefusedError("NATIVE_SETTINGS_OWNER_REQUIRED")
    files.check()
    values = files.effective_values(files.values)
    # Re-enter the exact native policy constructor; no bool/int/string coercion.
    enabled = values[AI_EARLY_ENABLED.name]
    symbols = values[AI_EARLY_SYMBOLS.name]
    offset = values[AI_EARLY_CYCLE_OFFSET_S.name]
    deadline = values[AI_EARLY_FORECAST_DEADLINE_S.name]
    horizons = values[AI_EARLY_HORIZONS_S.name]
    max_repair = values[EPISODE_MAX_REPAIR.name]
    cadence = values[AI_EARLY_CADENCE_S.name]
    if (
        type(enabled) is not bool
        or type(symbols) is not tuple
        or any(type(s) is not str for s in symbols)
        or type(offset) is not int
        or type(deadline) is not int
        or type(max_repair) is not int
        or type(cadence) is not int
        or type(horizons) is not tuple
        or any(type(h) is not int for h in horizons)
    ):
        raise CycleRefusedError("NATIVE_CYCLE_SETTINGS_REQUIRED")
    # Tuple alternatives retain their exact heterogeneous native types above.
    text_symbols = tuple(s for s in symbols if type(s) is str)
    int_horizons = tuple(h for h in horizons if type(h) is int)
    return CyclePolicy(enabled, text_symbols, offset, deadline, int_horizons, max_repair, cadence)


def ensemble_policy(
    files: SettingsFile, original: CyclePolicy
) -> tuple[EnsembleMode, RoutingMode, EnsemblePolicy, Decimal, str]:
    """Capture the actual checked HUMAN policy and its generation, without I/O authority."""
    files.check()
    values = files.effective_values(files.values)
    registry = default_registry()

    def current[T](key: Key[T]) -> T:
        return cast(
            "T", registry.parse_value(key, canonical_bytes(values[key.name]).decode("ascii"))
        )

    mode, routing = current(ENSEMBLE_MODE), current(ROUTING_MODE)
    selected = EnsemblePolicy(
        min_ok=current(ENSEMBLE_POOL_MIN_OK),
        min_edge=current(ENSEMBLE_CANDIDATE_MIN_EDGE),
        local_weight_cap=current(ENSEMBLE_LOCAL_WEIGHT_CAP),
        debate_max_per_day=current(DEBATE_MAX_PER_DAY),
        debate_dedupe_s=current(DEBATE_DEDUPE_S),
        debate_rounds=current(DEBATE_ROUNDS),
        forecast_deadline_s=original.forecast_deadline_s,
        advisor_timeout_s=current(EPISODE_ADVISOR_TIMEOUT_S),
        final_timeout_s=current(EPISODE_FINAL_TIMEOUT_S),
    )
    return mode, routing, selected, current(DEBATE_DRIFT_SIGMA), files.current_digest


def production_cycle(  # noqa: C901, PLR0915 -- Same native policy/capture/compiler owners; no additional lifetime.
    runtime: BrainRuntime,
    files: SettingsFile,
    build_pack: Callable[[int, tuple[str, ...]], PackBuild],
    exchange_time: OwnedExchangeTime,
    packs: PackStore,
    *,
    baselines: BaselineBook | None = None,
    marks: Callable[[str], Decimal | None] | None = None,
) -> BrainCycleEngine:
    if type(packs) is not PackStore:
        raise CycleRefusedError("NATIVE_PERSISTED_PACK_OWNER_REQUIRED")

    initial = ensemble_policy(files, cycle_policy(files))
    risk_feedback = OriginalRiskFeedback(runtime.journal)
    candidates = CandidateBook(
        runtime.journal, runtime.clock, load_pack=packs.get, policy=initial[2]
    )

    def minimum_ok() -> int:
        files.check()
        value = files.effective_values(files.values)[ENSEMBLE_POOL_MIN_OK.name]
        if type(value) is not int or not 1 <= value <= MAX_MIN_OK:
            raise CycleRefusedError("NATIVE_POOL_POLICY_REQUIRED")
        return value

    def exchange_ms() -> int:
        reading = exchange_time.corrected_utc_ns()
        if type(reading) is not int or not 0 <= reading <= MAX_INT64:
            raise CycleRefusedError("EXCHANGE_CLOCK_READING_REFUSED")
        return reading // NS_PER_MS

    observed = isinstance(exchange_time, ObservedExchangeTime)

    def observe() -> ExchangeTimingV1:
        return (
            ExchangeTimingV1.from_owned(exchange_time.observe())
            if isinstance(exchange_time, ObservedExchangeTime)
            else ExchangeTimingV1.unavailable("SOURCE_UNAVAILABLE")
        )

    def prepare_discussion(  # noqa: PLR0913, PLR0917 -- Existing eight-argument DiscussionPreparer port.
        route: SeatRoute,
        episode: Episode,
        call: RoleCall,
        material: RoundMaterial,
        pack: EvidencePack,
        deadline_utc_ns: int,
        attempt: int,
        repair_message: str | None,
    ) -> CompiledBrainCall:
        starts = [
            entry.record
            for entry in runtime.journal.replay()
            if isinstance(entry.record, CycleStartedRecordV3)
            and entry.record.cycle_id == episode.cycle_id
        ]
        if len(starts) != 1:
            raise CycleRefusedError("ORIGINAL_CYCLE_START_REQUIRED")
        return compile_discussion_call(
            route,
            episode,
            call,
            material,
            pack,
            deadline_utc_ns,
            attempt,
            repair_message,
            book=starts[0].original_final_book,
            risk_feedback=risk_feedback.capture(pack),
        )

    discussion = (
        DiscussionEngine(
            runtime,
            runtime.clock,
            seats=runtime,
            original_routes=runtime.decision_routes_for_opening,
            prepare=prepare_discussion,
            marks=marks,
            exchange_ms=exchange_ms,
            load_pack=packs.get,
            policy=initial[2],
            routing=DEFAULT_ROUTING,
            drift_sigma=initial[3],
        )
        if observed and marks is not None
        else None
    )
    if discussion is not None:
        discussion.bind_original_timing()

    def captured_policy() -> CyclePolicy:
        original = cycle_policy(files)
        mode, _routing, selected, drift, generation = ensemble_policy(files, original)
        paper_origin = files.current_paper_origin()
        return replace(
            original,
            original_ensemble_policy=EnsemblePolicySnapshotV1.from_policy(selected),
            original_routing=RoutingSnapshotV1.from_routing(DEFAULT_ROUTING),
            original_drift_sigma=drift,
            original_settings_sha256=generation,
            original_final_book=None if paper_origin is None else paper_origin.book,
            final_origin=paper_origin,
            original_ensemble_mode=mode.value,
        )

    def capture_handoff(original: CyclePolicy) -> CycleHandoff:  # noqa: C901 -- This closure retains the original checked HUMAN generation.
        original_snapshot = CyclePolicySnapshotV1(
            enabled=original.enabled,
            symbols=original.symbols,
            cycle_offset_s=original.cycle_offset_s,
            forecast_deadline_s=original.forecast_deadline_s,
            horizons_s=original.horizons_s,
            max_repair=original.max_repair,
            cadence_s=original.cadence_s,
        )

        async def finish(cycle_id: str) -> tuple[tuple[str, ...], str | None]:  # noqa: C901, PLR0911, PLR0912 -- Fixed distinct HOLD paths retain their real first missing fact.
            files.check()
            starts = [
                entry.record
                for entry in runtime.journal.replay()
                if isinstance(entry.record, CycleStartedRecordV3)
                and entry.record.cycle_id == cycle_id
            ]
            if len(starts) != 1 or starts[0].original_cycle_policy != original_snapshot:
                return (), "CANDIDATE_ORIGINAL_POLICY_UNAVAILABLE"
            start = starts[0]
            if (
                start.original_ensemble_mode is None
                or start.original_ensemble_mode != original.original_ensemble_mode
            ):
                return (), "ENSEMBLE_MODE_UNAVAILABLE"
            if (
                start.original_ensemble_policy is None
                or start.original_routing is None
                or start.original_drift_sigma is None
                or start.original_settings_sha256 is None
            ):
                return (), "DISCUSSION_ORIGINAL_POLICY_UNAVAILABLE"
            if start.original_final_book is not None and start.final_origin is None:
                return (), "PAPER_SELECTION_REQUIRED"
            generation = start.original_settings_sha256
            if (
                files.current_paper_origin() != start.final_origin
                or files.current_digest != generation
            ):
                return (), "ENSEMBLE_POLICY_GENERATION_CHANGED"
            selected = start.original_ensemble_policy.to_policy()
            drift = start.original_drift_sigma
            gated = candidates.persist(cycle_id, policy=selected)
            if gated.reason is not None:
                return (), gated.reason
            entries = {entry.record_hash: entry for entry in runtime.journal.replay()}
            pending: list[CandidateRecord] = []
            for digest in gated.record_hashes:
                record = entries[digest].record
                if isinstance(record, CandidateRecord) and record.verdict is GateVerdict.CANDIDATE:
                    pending.append(record)
            if pending and discussion is None:
                return (), "DISCUSSION_MARK_OWNER_UNAVAILABLE"
            decisions: list[str] = []
            for candidate in pending:
                files.check()
                if (
                    files.current_paper_origin() != start.final_origin
                    or files.current_digest != generation
                ):
                    return tuple(decisions), "ENSEMBLE_POLICY_GENERATION_CHANGED"
                if candidate.episode_id is None:
                    raise CycleRefusedError("CANDIDATE_HANDOFF_BINDING_REFUSED")
                if discussion is None:
                    return tuple(decisions), "DISCUSSION_MARK_OWNER_UNAVAILABLE"
                result = await discussion.run(
                    candidate.episode_id,
                    policy=selected,
                    drift_sigma=drift,
                    settings_sha256=generation,
                )
                if result.reason is not None:
                    return tuple(decisions), result.reason
                if result.decision_hash is None:
                    return tuple(decisions), "DISCUSSION_DURABLE_RESULT_UNAVAILABLE"
                decisions.append(result.decision_hash)
            return tuple(decisions), None

        return finish

    book = (
        baselines
        if baselines is not None
        else BaselineBook(runtime.journal, runtime.clock, load_pack=packs.get, observe=observe)
    )

    def capture(boundary: int, policy: CyclePolicy) -> CapturedBaselinePack:
        try:
            return book.capture(
                boundary,
                policy.symbols,
                baseline_policy(files, cadence_s=policy.cadence_s, horizons_s=policy.horizons_s),
                build_pack=build_pack,
                exchange_ms=exchange_ms,
            )
        except ClockOffsetUnavailableError as error:
            raise CycleRefusedError("EXCHANGE_CLOCK_UNAVAILABLE") from error
        except BaselineRefusedError as error:
            raise CycleRefusedError(str(error)) from error

    def prepare(
        route: ForecastRoute,
        cycle_id: str,
        pack: EvidencePack,
        deadline_utc_ns: int,
        attempt: int,
        repair_message: str | None,
    ) -> CompiledBrainCall:
        prefix = runtime.journal.replay()
        starts = [
            entry.record
            for entry in prefix
            if isinstance(entry.record, CycleStartedRecordV3) and entry.record.cycle_id == cycle_id
        ]
        if len(starts) != 1:
            raise CycleRefusedError("ORIGINAL_CYCLE_START_REQUIRED")
        session = runtime._sessions.get(route.provider_id)  # noqa: SLF001 -- Same Runtime's actual selected session; submit rechecks before debit.
        selected = build_self_review(
            prefix,
            provider_id=route.provider_id,
            account_id=route.account_id,
            role=Role.FORECASTER,
            model_id=route.model_id,
            cli_version=None if session is None else session.hello.cli_version,
            market_pack=pack,
            as_of_utc_ns=runtime.clock.now_utc_ns(),
            as_of_exch_ms=exchange_ms(),
            round_deadline_s=starts[0].original_cycle_policy.forecast_deadline_s,
            load_pack=packs.get,
        )
        overlay = EvidencePack.seal(
            as_of_exch_ms=pack.as_of_exch_ms, symbols=pack.symbols, self_review=selected.review
        )
        return compile_forecast_call(
            route,
            cycle_id,
            overlay,
            deadline_utc_ns,
            attempt,
            repair_message,
            self_review_omission=selected.omission,
            risk_feedback=risk_feedback.capture(overlay),
        )

    engine = BrainCycleEngine(
        runtime,
        runtime.clock,
        build_pack=build_pack,
        exchange_ms=exchange_ms,
        policy=captured_policy,
        prepare=prepare if observed else None,
        baselines=book,
        capture_baseline=capture,
        capture_handoff=capture_handoff,
        pool=ForecastPool(
            runtime.journal, runtime.clock, load_pack=packs.get, minimum_ok=minimum_ok
        ),
    )
    if observed:
        engine.bind_original_timing()
    return engine
