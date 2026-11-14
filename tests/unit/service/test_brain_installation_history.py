"""Original native-owner/history mechanics; prior facts and ordinary roles are DATA.

No test here qualifies the physical installation publisher, UID1001/runner cohort,
old release approval, actual CLI sign-in, paid request, or native reader rollout.
"""

from __future__ import annotations

import asyncio
import copy
import hashlib
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal, cast

import pytest

from tests.unit.brain import record_builders as records
from tests.unit.brain.short_paths import tmp_path as tmp_path  # noqa: PLC0414 -- Existing bounded Unix-path fixture.
from tests.unit.service import test_brain_current_status as current_data
from tests.unit.service import test_brain_installation_factory as factory_data
from tests.unit.service.brain_status_fixture import owned_status_files as owned_status_files  # noqa: PLC0414 -- Original complete protected-file DATA fixture.
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.runtime import InstallationHeldError
from trader.sys.service import brain
from trader.sys.service.brain_installation_history import InstallationHistoryError, NativeHistory, _replay
from trader_domain.brain_records import (
    InstallationObservationRecordV1, JournalEntry, VersionStatusConsumptionRecordV1,
    installation_source_data,
)
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import ManualClock, NS_PER_S

if TYPE_CHECKING:
    from collections.abc import AsyncIterator
    from pathlib import Path

HistoryCase = Literal["none", "closed-DATA", "orphan-DATA", "older-orphan-DATA", "metadata-DATA"]
P = factory_data._P


@dataclass(slots=True, repr=False)
class HistoryData:
    service: brain.BrainService
    clock: ManualClock
    installation: current_data.InstallationData
    journal_path: Path
    root: Path
    seeded: tuple[JournalEntry, ...]

    @property
    def history(self) -> NativeHistory:
        owner = self.service._installation
        assert owner is not None
        history = owner._history
        assert type(history) is NativeHistory
        return history


def source_version(value: dict[str, object], version: str, sequence: int) -> bytes:
    """Conditional historical public projection DATA, never an approved release."""
    source = copy.deepcopy(value)
    release = cast("dict[str, object]", source["release"])
    release["seq"] = sequence
    for row in cast("list[dict[str, object]]", source["observations"]):
        row["seq"] = sequence
        row["cli_version"] = version
    return canonical_bytes(source) + b"\n"


def append_accepted(
    journal: BrainJournal, raw: bytes, previous: JournalEntry | None,
) -> JournalEntry:
    return journal.append(InstallationObservationRecordV1(
        at_utc_ns=records.AT_NS, provider_id=P, stage="ACCEPTED",
        source_json=raw.decode("utf-8"), source_sha256=hashlib.sha256(raw).hexdigest(),
        previous_accepted_record_hash=None if previous is None else previous.record_hash,
        accepted_record_hash=None,
    ))


def append_retired(journal: BrainJournal, accepted: JournalEntry) -> JournalEntry:
    return journal.append(InstallationObservationRecordV1(
        at_utc_ns=records.AT_NS, provider_id=P, stage="RETIRED",
        source_json=None, source_sha256=None, previous_accepted_record_hash=None,
        accepted_record_hash=accepted.record_hash,
    ))


def _seed_history(
    journal: BrainJournal, value: dict[str, object], scenario: HistoryCase,
) -> tuple[JournalEntry, ...]:
    if scenario == "none":
        return ()
    current_row = cast("list[dict[str, object]]", value["observations"])[0]
    first_version = (
        cast("str", current_row["cli_version"])
        if scenario == "metadata-DATA" else "retained.native.A"
    )
    first = append_accepted(journal, source_version(value, first_version, 1), None)
    rows = [first]
    if scenario in {"closed-DATA", "metadata-DATA"}:
        rows.append(append_retired(journal, first))
    elif scenario == "older-orphan-DATA":
        second = append_accepted(journal, source_version(value, "retained.native.B", 2), first)
        rows.extend((second, append_retired(journal, second)))
    return tuple(rows)


@asynccontextmanager
async def native_history_service(
    tmp: Path, root: Path, patch: pytest.MonkeyPatch, *, scenario: HistoryCase = "none",
) -> AsyncIterator[HistoryData]:
    settings = factory_data._settings(tmp, patch)
    clock = ManualClock(records.AT_NS, NS_PER_S)
    installation = current_data._factory_installation_data(tmp, clock, patch)
    journal_path = settings.bootstrap.data_path() / "brain" / "journal"
    journal_path.mkdir(mode=0o700, parents=True)
    journal_path.parent.chmod(0o700)
    with BrainJournal.open(journal_path, clock, state_digest=provider_state_digest) as journal:
        seeded = _seed_history(journal, installation.value, scenario)
    service = brain.production_brain(settings, clock, factory_data.Log())
    value = HistoryData(service, clock, installation, journal_path, root, seeded)
    try:
        yield value
    finally:
        await service.close()


def observations(journal: BrainJournal) -> tuple[JournalEntry, ...]:
    return tuple(entry for entry in journal.replay() if type(entry.record) is InstallationObservationRecordV1)


def test_original_factory_records_owned_baseline_and_closes_it_only_after_original_cleanup(
    tmp_path: Path, owned_status_files: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        async with native_history_service(tmp_path, owned_status_files, monkeypatch) as value:
            service, history = value.service, value.history
            current = service._current_status_owner
            assert current is not None
            assert current.history is history
            assert history.owner is service._installation
            assert history.runtime is service.runtime
            assert history.journal is service.runtime.journal
            assert history.clock is service.runtime.clock is value.clock
            rows = observations(history.journal)
            assert len(rows) == 1
            accepted = rows[0]
            assert type(accepted.record) is InstallationObservationRecordV1
            assert accepted.record.stage == "ACCEPTED"
            assert accepted.record.source_json == value.installation.path.read_text(encoding="utf-8")
            assert P not in service.runtime._installation_holds
            assert NativeHistory.transition(history, P) is None
            assert not service.runtime._sessions
            assert not service.runtime._pending
            assert not service.runtime._current_status_pending
            assert not service.runtime._outbox
            journal_path, clock = value.journal_path, value.clock
        with BrainJournal.open(journal_path, clock, state_digest=provider_state_digest) as reopened:
            after = observations(reopened)
            assert tuple(entry.record.stage for entry in after) == ("ACCEPTED", "RETIRED")
            assert after[1].record.accepted_record_hash == accepted.record_hash
    asyncio.run(run())


@pytest.mark.parametrize("scenario", ["orphan-DATA", "older-orphan-DATA"])
def test_unresolved_original_lifetime_blocks_even_a_later_closed_version_transition(
    tmp_path: Path, owned_status_files: Path, monkeypatch: pytest.MonkeyPatch,
    scenario: HistoryCase,
) -> None:
    async def run() -> None:
        async with native_history_service(
            tmp_path, owned_status_files, monkeypatch, scenario=scenario,
        ) as value:
            prefix = _replay(value.service.runtime.journal.replay())
            old = value.seeded[0]
            current = prefix.latest[P]
            assert old.record_hash not in prefix.retired
            assert value.history._active[P] == current
            assert value.history._active[P] != old
            if scenario == "older-orphan-DATA":
                assert value.seeded[1].record_hash in prefix.retired
                assert current.record.previous_accepted_record_hash == value.seeded[1].record_hash
            before = value.service.runtime.journal.replay()
            selected = NativeHistory.transition(value.history, P)
            after = value.service.runtime.journal.replay()
            # Capture state and actual ownership first; only then test the eligibility refusal.
            assert before == after
            assert not value.service.runtime._current_status_pending
            assert not value.service.runtime._current_status_exchanges
            assert not value.service.runtime._outbox
            assert selected is None
    asyncio.run(run())


def test_a_closed_actual_version_change_has_original_three_refs_but_metadata_only_has_none(
    tmp_path: Path, owned_status_files: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        for scenario in ("closed-DATA", "metadata-DATA"):
            directory = tmp_path / scenario
            directory.mkdir(mode=0o700)
            with monkeypatch.context() as patch:
                async with native_history_service(
                    directory, owned_status_files, patch, scenario=scenario,
                ) as value:
                    event = NativeHistory.transition(value.history, P)
                    if scenario == "closed-DATA":
                        assert event is not None
                        assert event.old_accepted_record_hash == value.seeded[0].record_hash
                        assert event.old_retired_record_hash == value.seeded[1].record_hash
                        assert event.new_accepted_record_hash == value.history._active[P].record_hash
                        assert event.previous_installation_sha256 != event.stable_installation_sha256
                    else:
                        assert event is None
                    assert not value.service.runtime._current_status_pending
                    assert not value.service.runtime._pending
    asyncio.run(run())


def test_changed_original_reader_namespace_refuses_before_foreign_call_then_restores(
    tmp_path: Path, owned_status_files: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        async with native_history_service(tmp_path, owned_status_files, monkeypatch) as value:
            owner = value.service._installation
            assert owner is not None
            foreign_calls: list[object] = []
            before = value.service.runtime.journal.replay()
            original = brain.installed_snapshot
            def substituted(*args: object, **kwargs: object) -> object:
                foreign_calls.append((args, kwargs))
                return original(value.clock, max_age_ms=300000)
            caught: BaseException | None = None
            with monkeypatch.context() as changed:
                changed.setattr(brain, "installed_snapshot", substituted)
                try:
                    owner.check(P)
                except (InstallationHeldError, InstallationHistoryError) as error:
                    caught = error
                effects = (
                    len(foreign_calls), value.service.runtime.journal.replay(),
                    tuple(value.service.runtime._current_status_pending),
                    tuple(value.service.runtime._pending), tuple(value.service.runtime._outbox),
                )
            # Restored original source must really reach the native owner again.
            owner.check(P)
            restored = value.history._active[P]
            assert restored.record_hash == before[-1].record_hash
            assert value.service.runtime.journal.replay() == before
            assert effects == (0, before, (), (), ())
            assert caught is not None
            assert P not in value.service.runtime._installation_holds
    asyncio.run(run())
