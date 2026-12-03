"""One generated input, original financial decoder and lazy registered event channels.

Core owns the packet, independent admission bounds and archive mount. This module
does not build a second input schema, native parser, identity/guard adapter,
financial engine or successful report from a partial generated execution.
"""

import os
from collections.abc import Callable, Generator
from contextlib import ExitStack
from pathlib import Path

from pydantic import TypeAdapter

from trader_domain.data_manifest import ManifestFile
from trader_domain.lab_input import GeneratedJobInput
from trader_domain.replay_events import ReplayEvent
from trader_lab.archive import ChunkCatalog
from trader_lab.episode_source import EpisodeSourceRegistration
from trader_lab.event_archive import EventArchiveReader
from trader_lab.finance import ReferenceFinanceInput
from trader_lab.generated_driver import (
    GeneratedAllocation,
    GeneratedCaseDriver,
    GeneratedExecution,
    GeneratedInputBindings,
)
from trader_lab.job import decode_recorded_wire
from trader_lab.runner import (
    BacktestRunner,
    RunnerCancelledError,
    RunnerDeadlineError,
    RunnerExecutionError,
)

EVENT_ARCHIVE_ROOT_VARIABLE = "TRADER_LAB_EVENT_ARCHIVE_ROOT"


class GeneratedArchiveUnavailableError(ValueError):
    """The launcher has not installed the original generated archive configuration."""


def configured_event_archive_root() -> Path:
    """Read only the launcher-owned configuration; recipe DATA never selects a root."""
    configured = os.environ.get(EVENT_ARCHIVE_ROOT_VARIABLE)
    if not configured:
        raise GeneratedArchiveUnavailableError("GENERATED_EVENT_ARCHIVE_ROOT_UNAVAILABLE")
    root = Path(configured)
    if not root.is_absolute():
        raise GeneratedArchiveUnavailableError("GENERATED_EVENT_ARCHIVE_ROOT_NOT_ABSOLUTE")
    return root


def decode_generated_finance(packet: GeneratedJobInput) -> ReferenceFinanceInput:
    """Decode the exact existing financial input grammar, without captured-time renewal."""
    return decode_recorded_wire(TypeAdapter(ReferenceFinanceInput), packet.finance_json)


def _channel(
    reader: EventArchiveReader,
    files: tuple[ManifestFile, ...],
    checkpoint: Callable[[], None],
) -> Generator[ReplayEvent]:
    # Files are chronological partitions of ONE declared channel. Opening every
    # daily file as a merge input would pin the entire archive before its first row.
    for source in files:
        checkpoint()
        with reader.events(source) as events:
            yield from events
        checkpoint()


def execute_generated_job(
    packet: GeneratedJobInput,
    runner: BacktestRunner,
    bindings: GeneratedInputBindings,
    *,
    archive_root: Path,
    allocation: GeneratedAllocation,
    archive_max_file_bytes: int,
    archive_max_line_bytes: int,
) -> GeneratedExecution:
    """Run the one actual generated driver on lazily consumed original event channels."""
    runner.checkpoint()
    if (
        runner.job != packet.job
        or runner.finance is None
        or runner.finance.original != decode_generated_finance(packet)
        or not archive_root.is_absolute()
        or len(packet.markets) != 1
    ):
        raise ValueError("generated execution retains its original job, finance and mounted input")
    market = packet.markets[0]
    if (
        market.key != runner.finance.original.base.key
        or market.reference_symbol != market.key.symbol
        or packet.definition.timeframe not in market.timeframes
    ):
        raise ValueError("generated native reference conversion or financial scope is unavailable")
    catalog = decode_recorded_wire(TypeAdapter(ChunkCatalog), packet.chunk_catalog_json)
    if catalog.data_manifest_hash != packet.manifest.data_manifest_hash:
        raise ValueError("generated original chunk catalogue retains its registered manifest")
    driver = GeneratedCaseDriver(
        runner,
        packet.definition,
        packet.rule_version,
        packet.adaptation,
        packet.manifest,
        bindings,
        key=market.key,
        allocation=allocation,
        family_rule_spec=packet.family_rule_spec.document_json.encode("utf-8"),
        strategy=packet.strategy,
        episode_registration=EpisodeSourceRegistration(
            job=packet.job,
            batch_id=packet.registered_batch_id,
            strategy=packet.strategy,
            definition=packet.definition,
        ),
        max_episode_source_bytes=packet.max_episode_source_bytes,
    )
    rows = {source.name: source for source in packet.event_files}
    partial: RunnerCancelledError | RunnerDeadlineError | RunnerExecutionError | None = None
    try:
        with ExitStack() as lifetime:
            reader = lifetime.enter_context(
                EventArchiveReader(
                    archive_root,
                    packet.manifest,
                    cache_bytes=packet.archive_cache_bytes,
                    max_file_bytes=archive_max_file_bytes,
                    max_line_bytes=archive_max_line_bytes,
                    max_events=allocation.max_events,
                    checkpoint=runner.checkpoint,
                )
            )
            streams = tuple(
                _channel(reader, tuple(rows[name] for name in names), runner.checkpoint)
                for names in packet.event_streams
            )
            for stream in streams:
                lifetime.callback(stream.close)
            try:
                return driver.execute(streams)
            except (RunnerCancelledError, RunnerDeadlineError, RunnerExecutionError) as error:
                partial = error
                raise
    except (RunnerCancelledError, RunnerDeadlineError, RunnerExecutionError):
        raise
    except Exception as error:
        cause = (
            error
            if partial is None
            else ExceptionGroup("generated execution and input cleanup failed", [partial, error])
        )
        raise RunnerExecutionError(
            driver.completed if partial is None else partial.completed,
            None,
            cause,
            finance=runner.finance.snapshots(),
            generated=driver.snapshot(),
        ) from error
