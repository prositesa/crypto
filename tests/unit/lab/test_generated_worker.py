"""Real ONE-input/normalized-archive/worker composition on synthetic original DATA.

Only observed OS resources are mocked. These controls use real read-only input
descriptors, original published event files and actual independent finance/plan
kernels; they do not prove physical UID/network isolation, native registration,
captured exchange coverage, a successful strategy or phase closure.
"""

import hashlib
import os
import select
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, contextmanager
from dataclasses import asdict, replace
from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import TypeAdapter

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.lab.test_backtest_runner import PROCESSING_DEADLINE
from tests.unit.lab.test_generated_driver import no_signal_case
from tests.unit.lab.test_generated_intent import declared_strategy
from tests.unit.lab.test_worker import admission, observations
from tests.unit.learn.test_adapt import changed
from tests.unit.plans.test_plan_intent import fresh_intent_case
from tests.unit.risk.support import make_limits
from trader.labdata.chunk_store import ChunkStore
from trader.learn.lab.process import WorkerPipeConsumer
from trader.store.repos.lab import RegisteredBatch
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import NS_PER_MS, NS_PER_S, ManualClock
from trader_domain.data_manifest import DataManifest, ManifestFile
from trader_domain.event_archive import encode_event_archive
from trader_domain.exec_plan import RemainderPolicy
from trader_domain.lab_input import (
    GeneratedExecutionSeed,
    GeneratedJobInput,
    GeneratedMarketBinding,
    GeneratedStrategyNamespace,
)
from trader_domain.lab_ledger import GridPoint, Registration, StatisticalPolicy
from trader_domain.lab_spec import JobSpec, RegistrationSource
from trader_domain.lab_vocab import LabLabel
from trader_domain.plan_eval import (
    AdaptCell,
    CellState,
    CoverageFacts,
    PlanContext,
    VirtualRuleAuthority,
)
from trader_domain.replay_events import ReplayEvent, event_order_key
from trader_domain.risk_intent import AuthorityKind, RiskBook
from trader_domain.scan_features import ATR_WINDOW_BARS
from trader_domain.venue_models import VenueCapabilities, VenueScope
from trader_domain.venues import venue_of
from trader_lab import event_archive as archive_module
from trader_lab import worker as worker_module
from trader_lab.archive import ChunkCatalog, read_local_file
from trader_lab.bundle import emit_worker_output
from trader_lab.finance import ReferenceFinanceInput, ReferenceFinanceSnapshot
from trader_lab.generated_driver import GeneratedDriverSnapshot, GeneratedExecution
from trader_lab.generated_job import EVENT_ARCHIVE_ROOT_VARIABLE
from trader_lab.job import recorded_wire
from trader_lab.plan_source import GeneratedPlanFire, OriginalFeatureAtBoundary, RawPlanSource
from trader_lab.runner import BacktestMode, RunnerBinding
from trader_lab.worker import WorkerRequest, run_worker


def generated_batch(job: JobSpec) -> RegisteredBatch:
    """Construct the original registered batch DATA used by this synthetic caller."""
    return RegisteredBatch(
        registration=Registration(
            experiment=job.experiment,
            grid=(GridPoint(trial_ref=job.trial_ref, parameters_sha256=job.parameters_sha256),),
        ),
        jobs=(job,),
        policy=StatisticalPolicy(minimum_candidates=1, cash_dominance_max=Decimal("0.5")),
        deadline_utc_ns=10 * PROCESSING_DEADLINE,
    )


def generated_packet(
    root: Path, *, event_count: int = 1
) -> tuple[GeneratedJobInput, tuple[ReplayEvent, ...]]:
    case = no_signal_case()
    driver, first = case.driver, case.event
    finance = driver.runner.finance
    assert finance is not None
    events = tuple(
        first.model_copy(
            update={
                "exchange_ns": first.exchange_ns + index * NS_PER_S,
                "available_ns": first.available_ns + index * NS_PER_S,
                "seq": first.seq + index,
                "trade_id": f"synthetic-original-worker-print-{index}",
            }
        )
        for index in range(event_count)
    )
    original_books = finance.original.books
    # The first printed identity changed, but its original total-order operands did not.
    assert original_books[0].before_event == event_order_key(events[0])
    sources, normalized, sizes, line_sizes = [], [], [], []
    store = ChunkStore(root)
    for index, event in enumerate(events):
        raw = event.canonical_bytes() + b"\n"
        source = ManifestFile(
            name=f"sources/synthetic-native-{index}.jsonl",
            sha256=hashlib.sha256(raw).hexdigest(),
            size_bytes=len(raw),
            epoch_ids=(event.epoch_id,),
            start_ns=event.exchange_ns,
            end_ns=event.exchange_ns + 1,
        )
        encoded = encode_event_archive(
            source,
            (event,),
            max_bytes=len(raw),
            max_line_bytes=len(raw),
            max_events=1,
            checkpoint=lambda: None,
        )
        store.put_events(encoded)
        sources.append(source)
        normalized.append(encoded.normalized)
        sizes.append(len(encoded.data))
        line_sizes.append(len(raw))
    manifest = DataManifest(
        epochs=driver.manifest.epochs,
        files=tuple(sorted((*sources, *normalized), key=lambda source: source.name)),
        universes=driver.manifest.universes,
        labels=driver.manifest.labels,
    )
    old_job = driver.runner.job
    limits = make_limits()
    labels = {*old_job.context.labels, LabLabel.ASSUMES_ARMING}
    job = changed(
        old_job,
        context=changed(
            old_job.context,
            data_manifest_hash=manifest.data_manifest_hash,
            limit_set_hash=limits.content_hash,
            labels=tuple(label for label in LabLabel if label in labels),
        ),
    )
    declared = declared_strategy(job, driver.definition)
    strategy = GeneratedStrategyNamespace(
        strategy_version_id=declared.strategy_version_id,
        definition_sha256=declared.definition_sha256,
        job_sha256=declared.job_sha256,
        registration=RegistrationSource(**asdict(declared.registration)),
    )
    _, original_authority, economic, _ = fresh_intent_case(
        book=RiskBook.BACKTEST, kind=AuthorityKind.LAB_ASSUMED_ARMED
    )
    authority = original_authority.model_copy(
        update={
            "registered": replace(
                original_authority.registered,
                symbols=(first.key.symbol,),
                valid_until_utc_ns=job.experiment.window.end_ns,
            ),
            "scope": original_authority.scope.model_copy(update={"symbols": (first.key.symbol,)}),
        }
    )
    (cell,) = driver.adaptation.cells
    context = PlanContext(
        cell=AdaptCell(CellState.ON, driver.adaptation.adapt_set_id),
        cost=None,
        coverage=CoverageFacts((), frozenset({driver.definition.lineage_id}), "CRYPTO", "L1"),
        virtual_rule_authority=VirtualRuleAuthority(
            book=RiskBook.BACKTEST,
            kind=AuthorityKind.LAB_ASSUMED_ARMED,
            authority=authority,
            key=first.key,
            family=first.family,
        ),
    )
    scope = VenueScope(
        book=RiskBook.BACKTEST, venue_id=venue_of(first.key.segment), segment=first.key.segment
    )
    family = driver.family_rule_spec
    return GeneratedJobInput(
        registered_batch_id=generated_batch(job).batch_id,
        job=job,
        definition=driver.definition,
        family_rule_spec=RegistrationSource(
            kind="CODE_RULE_DEFINITION",
            ref=driver.definition.lineage_id,
            document_json=family.decode("ascii"),
            sha256=hashlib.sha256(family).hexdigest(),
        ),
        rule_version=driver.version,
        strategy=strategy,
        adaptation=driver.adaptation,
        selected_cell=cell.cell,
        manifest=manifest,
        files=tuple(sources),
        event_files=tuple(normalized),
        event_streams=(tuple(source.name for source in normalized),),
        chunk_catalog_json=ChunkCatalog(data_manifest_hash=manifest.data_manifest_hash, chunks=())
        .canonical_bytes()
        .decode("ascii"),
        archive_cache_bytes=max(sizes),
        archive_max_file_bytes=max(sizes),
        archive_max_line_bytes=max(line_sizes),
        max_projections=2 * len(events),
        max_plans=1,
        max_rule_observations=1,
        max_setups=1,
        max_risk_publications=1,
        max_risk_publication_bytes=1,
        markets=(
            GeneratedMarketBinding(
                key=first.key,
                reference_symbol=first.key.symbol,
                timeframes=(driver.definition.timeframe,),
            ),
        ),
        authority=authority,
        economics_json=canonical_bytes(economic.economic_fields()).decode("ascii"),
        finance_json=recorded_wire(TypeAdapter(ReferenceFinanceInput), finance.original),
        risk_limit_set_json=canonical_bytes(limits.to_record()).decode("ascii"),
        plan_context_json=recorded_wire(TypeAdapter(PlanContext), context),
        context_publications=(),
        economic_publications=(),
        feature_publications=(),
        risk_publications=(),
        execution_seed=GeneratedExecutionSeed(
            source_ref="synthetic-original-worker-execution-config",
            scope=scope,
            capabilities=VenueCapabilities(scope=scope),
            max_slippage_bps=Decimal(0),
            gtd_s=900,
            gtx_ttl_s=900,
            resting_allowed=False,
            remainder_policy=RemainderPolicy.CANCEL_AFTER_FIRST_FILL,
            protection_window_ns=NS_PER_S,
            attempt=0,
            slice=0,
            revision=0,
        ),
        clock_origin_ns=job.experiment.window.start_ns,
    ), events


@contextmanager
def generated_descriptors(
    root: Path, packet: GeneratedJobInput, event_count: int
) -> Iterator[tuple[WorkerRequest, int]]:
    job, recipe = packet.job.canonical_bytes(), packet.canonical_bytes()
    job_path, recipe_path = root / "job.json", root / "recipe.json"
    job_path.write_bytes(job)
    recipe_path.write_bytes(recipe)
    with ExitStack() as lifetime:
        job_fd = os.open(job_path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
        lifetime.callback(os.close, job_fd)
        recipe_fd = os.open(recipe_path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
        lifetime.callback(os.close, recipe_fd)
        read_fd, output_fd = os.pipe2(os.O_NONBLOCK | os.O_CLOEXEC)
        lifetime.callback(os.close, read_fd)
        lifetime.callback(os.close, output_fd)
        yield (
            WorkerRequest(
                job_fd=job_fd,
                recipe_fd=recipe_fd,
                output_fd=output_fd,
                job_sha256=packet.job.digest(),
                recipe_sha256=hashlib.sha256(recipe).hexdigest(),
                deadline_utc_ns=10 * PROCESSING_DEADLINE,
                deadline_mono_ns=PROCESSING_DEADLINE,
                delivery_deadline_mono_ns=20 * PROCESSING_DEADLINE,
                max_job_bytes=len(job),
                max_recipe_bytes=len(recipe),
                max_output_bytes=1_000_000,
                max_events=event_count,
                max_cases=1,
                bar_capacity=((ATR_WINDOW_BARS + 1) * packet.definition.timeframe.one_minute_bars),
                mode=BacktestMode.REFERENCE,
                reference_risk_fraction=Decimal("0.001"),
                resources=admission(),
                max_financial_boundaries=2 * (event_count + 1),
            ),
            read_fd,
        )


def test_actual_generated_archive_channels_reach_worker_once_with_one_live_file_budget(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(worker_module, "observe_resources", observations)
    packet, events = generated_packet(tmp_path, event_count=3)
    monkeypatch.setenv(EVENT_ARCHIVE_ROOT_VARIABLE, str(tmp_path))
    opened: list[str] = []
    read = read_local_file

    def capture(root: Path, name: str, max_bytes: int) -> bytes:
        opened.append(name)
        return read(root, name, max_bytes)

    monkeypatch.setattr(archive_module, "read_local_file", capture)
    with generated_descriptors(tmp_path, packet, len(events)) as (request, _):
        output = run_worker(request, ManualClock(0), lambda: False)
    assert output.status == "INCOMPLETE"
    assert output.error_type is None
    assert output.job_verified
    assert output.recipe_verified
    assert output.execution_wire is not None
    assert output.financial_bundle_wire is None
    execution = TypeAdapter(GeneratedExecution).validate_json(output.execution_wire, strict=True)
    assert execution.replay.events_consumed == len(events)
    assert not execution.replay.cases
    assert RunnerBinding.FULL_FM2 in execution.replay.remaining_bindings
    assert output.generated_wire is not None
    assert (
        TypeAdapter(GeneratedDriverSnapshot).validate_json(output.generated_wire, strict=True)
        == execution.generated
    )
    assert opened == list(packet.event_streams[0])
    assert tuple(row.events_consumed for _, row in execution.generated.profiles) == (3, 3)
    assert all(len(row.boundaries) == len(events) + 1 for row in execution.replay.financial)
    assert output.recorded_plans_wire is None


@pytest.mark.parametrize("stop", ["deadline", "cancel", "error"])
def test_generated_worker_retains_actual_base_prefix_and_finance_on_all_stops(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, stop: str
) -> None:
    monkeypatch.setattr(worker_module, "observe_resources", observations)
    packet, events = generated_packet(tmp_path)
    monkeypatch.setenv(EVENT_ARCHIVE_ROOT_VARIABLE, str(tmp_path))
    clock, cancelled = ManualClock(0), False
    original = RawPlanSource.step

    def after_step(
        self: RawPlanSource,
        event: ReplayEvent,
        *,
        publications: tuple[OriginalFeatureAtBoundary, ...] = (),
    ) -> tuple[GeneratedPlanFire, ...]:
        nonlocal cancelled
        result = original(self, event, publications=publications)
        if stop == "deadline":
            clock.advance_ns(PROCESSING_DEADLINE)
        elif stop == "cancel":
            cancelled = True
        else:
            raise LookupError("original factual caller failed after actual BASE step")
        return result

    monkeypatch.setattr(RawPlanSource, "step", after_step)
    with generated_descriptors(tmp_path, packet, len(events)) as (request, _):
        output = run_worker(request, clock, lambda: cancelled)
    assert output.status == {"deadline": "TIMED_OUT", "cancel": "CANCELLED", "error": "ERROR"}[stop]
    assert (
        output.error_type
        == {
            "deadline": "RunnerDeadlineError",
            "cancel": "RunnerCancelledError",
            "error": "LookupError",
        }[stop]
    )
    assert output.execution_wire is None
    assert output.generated_wire is not None
    actual = TypeAdapter(GeneratedDriverSnapshot).validate_json(output.generated_wire, strict=True)
    assert tuple(row.events_consumed for _, row in actual.profiles) == (1, 0)
    assert not actual.intents
    assert output.finance_wire is not None
    finance = TypeAdapter(tuple[ReferenceFinanceSnapshot, ...]).validate_json(
        output.finance_wire, strict=True
    )
    assert all(len(row.boundaries) == 2 for row in finance)
    assert all(row.engine.frame is not None for row in finance)
    if stop == "cancel":
        assert clock.monotonic_ns() == 0


def test_malformed_later_archive_keeps_actual_first_prefix_and_closes_reader(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(worker_module, "observe_resources", observations)
    packet, events = generated_packet(tmp_path, event_count=2)
    malformed = b"{}\n"
    digest = hashlib.sha256(malformed).hexdigest()
    original_file = packet.event_files[1]
    bad_file = changed(
        original_file,
        name="events/" + digest + ".jsonl",
        sha256=digest,
        size_bytes=len(malformed),
    )
    # A declared malformed input is not a successfully produced/captured archive.
    (tmp_path / bad_file.name).write_bytes(malformed)
    manifest = changed(
        packet.manifest,
        files=tuple(
            sorted(
                (
                    bad_file if source == original_file else source
                    for source in packet.manifest.files
                ),
                key=lambda source: source.name,
            )
        ),
    )
    job = changed(
        packet.job,
        context=changed(packet.job.context, data_manifest_hash=manifest.data_manifest_hash),
    )
    packet = changed(
        packet,
        registered_batch_id=generated_batch(job).batch_id,
        job=job,
        manifest=manifest,
        strategy=changed(packet.strategy, job_sha256=job.digest()),
        event_files=(packet.event_files[0], bad_file),
        event_streams=((packet.event_files[0].name, bad_file.name),),
        chunk_catalog_json=ChunkCatalog(data_manifest_hash=manifest.data_manifest_hash, chunks=())
        .canonical_bytes()
        .decode("ascii"),
    )
    monkeypatch.setenv(EVENT_ARCHIVE_ROOT_VARIABLE, str(tmp_path))
    closed: list[archive_module.EventArchiveReader] = []
    close = archive_module.EventArchiveReader.close

    def after_close(self: archive_module.EventArchiveReader) -> None:
        close(self)
        closed.append(self)

    monkeypatch.setattr(archive_module.EventArchiveReader, "close", after_close)
    with generated_descriptors(tmp_path, packet, len(events)) as (request, _):
        output = run_worker(request, ManualClock(0), lambda: False)
    assert output.status == "ERROR"
    assert output.error_type == "ValidationError"
    assert output.generated_wire is not None
    prefix = TypeAdapter(GeneratedDriverSnapshot).validate_json(output.generated_wire, strict=True)
    assert prefix.events_consumed == 1
    assert tuple(row.events_consumed for _, row in prefix.profiles) == (1, 1)
    assert output.completed_cases_wire == "[]"
    assert output.finance_wire is not None
    finance = TypeAdapter(tuple[ReferenceFinanceSnapshot, ...]).validate_json(
        output.finance_wire, strict=True
    )
    assert all(len(row.boundaries) == 2 for row in finance)
    assert len(closed) == 1
    with pytest.raises(ValueError, match="closed"):
        closed[0].events(packet.event_files[0])


def test_generated_missing_installed_root_refuses_without_data_selected_fallback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(worker_module, "observe_resources", observations)
    packet, events = generated_packet(tmp_path)
    monkeypatch.delenv(EVENT_ARCHIVE_ROOT_VARIABLE, raising=False)
    with generated_descriptors(tmp_path, packet, len(events)) as (request, _):
        output = run_worker(request, ManualClock(0), lambda: False)
    assert output.status == "ERROR"
    assert output.error_type == "GeneratedArchiveUnavailableError"
    assert output.job_verified
    assert output.recipe_verified
    assert output.generated_wire is None
    assert output.execution_wire is None


@pytest.mark.parametrize("missing", ["archive_as", "financial_bound"])
def test_generated_source_allocations_are_checked_before_any_event_file_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, missing: str
) -> None:
    monkeypatch.setattr(worker_module, "observe_resources", observations)
    packet, events = generated_packet(tmp_path)
    if missing == "archive_as":
        packet = changed(packet, archive_cache_bytes=admission().address_space_bytes + 1)
    monkeypatch.setenv(EVENT_ARCHIVE_ROOT_VARIABLE, str(tmp_path))

    def no_read(_root: Path, _name: str, _max_bytes: int) -> bytes:
        raise AssertionError("no event file may be opened without original allocation")

    monkeypatch.setattr(archive_module, "read_local_file", no_read)
    with generated_descriptors(tmp_path, packet, len(events)) as (original, _):
        request = (
            original.model_copy(update={"max_financial_boundaries": None})
            if missing == "financial_bound"
            else original
        )
        output = run_worker(request, ManualClock(0), lambda: False)
    assert output.status == "ERROR"
    assert output.error_type == "ValueError"
    assert output.job_verified
    assert output.recipe_verified
    assert output.generated_wire is None
    assert output.finance_wire is not None
    finance = TypeAdapter(tuple[ReferenceFinanceSnapshot, ...]).validate_json(
        output.finance_wire, strict=True
    )
    assert all(not row.boundaries for row in finance)
    assert all(row.engine.frame is None for row in finance)


def test_actual_generated_partial_output_crosses_the_existing_bounded_pipe(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(worker_module, "observe_resources", observations)
    packet, events = generated_packet(tmp_path)
    monkeypatch.setenv(EVENT_ARCHIVE_ROOT_VARIABLE, str(tmp_path))
    wait_s = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
    wait_ns = FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
    with generated_descriptors(tmp_path, packet, len(events)) as (original, read_fd):
        request = original.model_copy(
            update={"delivery_deadline_mono_ns": max(original.delivery_deadline_mono_ns, wait_ns)}
        )
        clock = ManualClock(0)
        output = run_worker(request, clock, lambda: False)
        assert output.generated_wire is not None
        with (
            WorkerPipeConsumer(
                request,
                os.dup(read_fd),
                None,
                max_stderr_bytes=128,
                cleanup_deadline_mono_ns=request.delivery_deadline_mono_ns + wait_ns,
            ) as consumer,
            ThreadPoolExecutor(max_workers=1) as pool,
        ):
            delivery = pool.submit(
                emit_worker_output,
                request.output_fd,
                output.canonical_bytes() + b"\n",
                max_bytes=request.max_output_bytes,
                deadline_mono_ns=request.delivery_deadline_mono_ns,
                clock=clock,
            )
            while consumer.snapshot().output is None:
                ready, _, _ = select.select(consumer.filenos, [], [], wait_s)
                assert ready
                for descriptor in ready:
                    consumer.on_readable(descriptor)
                assert not consumer.snapshot().errors
            delivery.result(timeout=wait_s)
            actual = consumer.snapshot()
        assert actual.output_bound
        assert actual.output == output
        assert not actual.errors
