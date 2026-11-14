"""Original native-owner/history mechanics; prior facts and ordinary roles are DATA.

No test here qualifies the physical installation publisher, UID1001/runner cohort,
old release approval, actual CLI sign-in, paid request, or native reader rollout.
"""

from __future__ import annotations

import asyncio
import copy
import hashlib
import sys
from contextlib import asynccontextmanager
from dataclasses import dataclass
from inspect import getattr_static
from types import FunctionType
from typing import TYPE_CHECKING, Literal, cast

import pytest

from tests.unit.brain import record_builders as records
from tests.unit.brain.short_paths import tmp_path as tmp_path  # noqa: PLC0414 -- Existing bounded Unix-path fixture.
from tests.unit.service import test_brain_current_status as current_data
from tests.unit.service import test_brain_installation_factory as factory_data
from tests.unit.service.brain_status_fixture import owned_status_files as owned_status_files  # noqa: PLC0414 -- Original complete protected-file DATA fixture.
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.runtime import BrainRuntime, InstallationHeldError
from trader.sys.service import brain
from trader.sys.service import brain_installation as reader
from trader.sys.service import brain_installation_history as history_source
from trader.sys.service.brain_installation_history import (
    InstallationHistoryError,
    NativeHistory,
    _replay,
)
from trader.sys.service.server import BrainServer
from trader_domain import brain_records as codec_source
from trader_domain.brain_records import (
    InstallationObservationRecordV1,
    JournalEntry,
)
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import NS_PER_S, ManualClock

if TYPE_CHECKING:
    from collections.abc import AsyncIterator
    from datetime import datetime
    from pathlib import Path
    from types import FrameType

    from trader_domain.clock import Clock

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
    journal: BrainJournal,
    raw: bytes,
    previous: JournalEntry | None,
) -> JournalEntry:
    return journal.append(
        InstallationObservationRecordV1(
            at_utc_ns=records.AT_NS,
            provider_id=P,
            stage="ACCEPTED",
            source_json=raw.decode("utf-8"),
            source_sha256=hashlib.sha256(raw).hexdigest(),
            previous_accepted_record_hash=None if previous is None else previous.record_hash,
            accepted_record_hash=None,
        )
    )


def append_retired(journal: BrainJournal, accepted: JournalEntry) -> JournalEntry:
    return journal.append(
        InstallationObservationRecordV1(
            at_utc_ns=records.AT_NS,
            provider_id=P,
            stage="RETIRED",
            source_json=None,
            source_sha256=None,
            previous_accepted_record_hash=None,
            accepted_record_hash=accepted.record_hash,
        )
    )


def _seed_history(
    journal: BrainJournal,
    value: dict[str, object],
    scenario: HistoryCase,
) -> tuple[JournalEntry, ...]:
    if scenario == "none":
        return ()
    current_row = cast("list[dict[str, object]]", value["observations"])[0]
    first_version = (
        cast("str", current_row["cli_version"])
        if scenario == "metadata-DATA"
        else "retained.native.A"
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
    tmp: Path,
    root: Path,
    patch: pytest.MonkeyPatch,
    *,
    scenario: HistoryCase = "none",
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


def fact(entry: JournalEntry) -> InstallationObservationRecordV1:
    record = entry.record
    assert type(record) is InstallationObservationRecordV1
    return record


def observations(journal: BrainJournal) -> tuple[JournalEntry, ...]:
    return tuple(
        entry for entry in journal.replay() if type(entry.record) is InstallationObservationRecordV1
    )


def test_original_factory_records_owned_baseline_and_closes_it_only_after_original_cleanup(
    tmp_path: Path,
    owned_status_files: Path,
    monkeypatch: pytest.MonkeyPatch,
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
            assert accepted.record.source_json == value.installation.path.read_text(
                encoding="utf-8"
            )
            assert P not in service.runtime._installation_holds
            assert NativeHistory.transition(history, P) is None
            assert not service.runtime._sessions
            assert not service.runtime._pending
            assert not service.runtime._current_status_pending
            assert not service.runtime._outbox
            journal_path, clock = value.journal_path, value.clock
        with BrainJournal.open(journal_path, clock, state_digest=provider_state_digest) as reopened:
            after = observations(reopened)
            assert tuple(fact(entry).stage for entry in after) == ("ACCEPTED", "RETIRED")
            assert fact(after[1]).accepted_record_hash == accepted.record_hash

    asyncio.run(run())


@pytest.mark.parametrize("scenario", ["orphan-DATA", "older-orphan-DATA"])
def test_unresolved_original_lifetime_blocks_even_a_later_closed_version_transition(
    tmp_path: Path,
    owned_status_files: Path,
    monkeypatch: pytest.MonkeyPatch,
    scenario: HistoryCase,
) -> None:
    async def run() -> None:
        async with native_history_service(
            tmp_path,
            owned_status_files,
            monkeypatch,
            scenario=scenario,
        ) as value:
            prefix = _replay(value.service.runtime.journal.replay())
            old = value.seeded[0]
            current = prefix.latest[P]
            assert old.record_hash not in prefix.retired
            assert value.history._active[P] == current
            assert value.history._active[P] != old
            if scenario == "older-orphan-DATA":
                assert value.seeded[1].record_hash in prefix.retired
                assert fact(current).previous_accepted_record_hash == value.seeded[1].record_hash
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
    tmp_path: Path,
    owned_status_files: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        for scenario in ("closed-DATA", "metadata-DATA"):
            directory = tmp_path / scenario
            directory.mkdir(mode=0o700)
            with monkeypatch.context() as patch:
                async with native_history_service(
                    directory,
                    owned_status_files,
                    patch,
                    scenario=scenario,
                ) as value:
                    event = NativeHistory.transition(value.history, P)
                    if scenario == "closed-DATA":
                        assert event is not None
                        assert event.old_accepted_record_hash == value.seeded[0].record_hash
                        assert event.old_retired_record_hash == value.seeded[1].record_hash
                        assert (
                            event.new_accepted_record_hash == value.history._active[P].record_hash
                        )
                        assert (
                            event.previous_installation_sha256 != event.stable_installation_sha256
                        )
                    else:
                        assert event is None
                    assert not value.service.runtime._current_status_pending
                    assert not value.service.runtime._pending

    asyncio.run(run())


def test_changed_original_reader_namespace_refuses_before_foreign_call_then_restores(
    tmp_path: Path,
    owned_status_files: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        async with native_history_service(tmp_path, owned_status_files, monkeypatch) as value:
            owner = value.service._installation
            assert owner is not None
            foreign_calls: list[object] = []
            before = value.service.runtime.journal.replay()
            original_active = value.history._active[P]
            original = reader.installed_snapshot

            def substituted(*args: object, **kwargs: object) -> object:
                foreign_calls.append((args, kwargs))
                return original(value.clock, max_age_ms=300000)

            caught: BaseException | None = None
            with monkeypatch.context() as changed:
                changed.setattr(brain, "installed_snapshot", substituted)
                try:
                    owner.check(P)
                except Exception as error:  # noqa: BLE001 -- Inspect actual outcome only; exact refusal follows original cleanup.
                    caught = error
                effects = (
                    len(foreign_calls),
                    value.service.runtime.journal.replay(),
                    tuple(value.service.runtime._current_status_pending),
                    tuple(value.service.runtime._pending),
                    tuple(value.service.runtime._outbox),
                )
            # Restored original source must really reach the native owner again.
            owner.check(P)
            restored = value.history._active[P]
            assert restored is original_active
            assert value.service.runtime.journal.replay() == before
            assert effects == (0, before, (), (), ())
            assert type(caught) in (InstallationHeldError, InstallationHistoryError)
            assert P not in value.service.runtime._installation_holds

    asyncio.run(run())


class _EqualClockData:
    """An equal-looking foreign Clock that must never be consumed as the owner."""

    def __init__(self, original: ManualClock) -> None:
        self.original = original
        self.calls: list[str] = []

    def __eq__(self, other: object) -> bool:
        self.calls.append("eq")
        return other is self.original

    def __hash__(self) -> int:
        self.calls.append("hash")
        raise TypeError("foreign clock DATA is unhashable")

    def now_utc(self) -> datetime:
        self.calls.append("datetime")
        return self.original.now_utc()

    def now_utc_ns(self) -> int:
        self.calls.append("utc")
        return self.original.now_utc_ns()

    def monotonic_ns(self) -> int:
        self.calls.append("mono")
        return self.original.monotonic_ns()


def test_equal_but_distinct_clock_never_substitutes_for_same_original_owner(
    tmp_path: Path,
    owned_status_files: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        async with native_history_service(tmp_path, owned_status_files, monkeypatch) as value:
            history = value.history
            original = history.clock
            alias = _EqualClockData(value.clock)
            assert alias == original
            calibrated = tuple(alias.calls)
            before = value.service.runtime.journal.replay()
            caught: InstallationHistoryError | None = None
            history.clock = alias
            try:
                try:
                    NativeHistory.check_binding(history)
                except InstallationHistoryError as error:
                    caught = error
                effects = (tuple(alias.calls), value.service.runtime.journal.replay())
            finally:
                history.clock = original
            NativeHistory.check_binding(history)
            assert effects == (calibrated, before)
            assert history.clock is value.service.runtime.clock is original
            assert caught is not None

    asyncio.run(run())


@pytest.mark.parametrize(
    ("module_name", "helper"),
    [
        ("history", "_replay"),
        ("history", "_consume"),
        ("history", "_transition"),
        ("history", "_source"),
        ("codec", "installation_source_data"),
        ("codec", "_installation_row"),
        ("codec", "_installation_release"),
    ],
)
@pytest.mark.parametrize("replacement", ["binding", "same_function_code"])
def test_declaring_semantic_and_parser_helpers_refuse_before_foreign_call_or_append(
    tmp_path: Path,
    owned_status_files: Path,
    monkeypatch: pytest.MonkeyPatch,
    module_name: str,
    helper: str,
    replacement: str,
) -> None:
    async def run() -> None:
        async with native_history_service(tmp_path, owned_status_files, monkeypatch) as value:
            module = history_source if module_name == "history" else codec_source
            original = getattr(module, helper)
            original_code = original.__code__
            calls: list[object] = []
            before = value.service.runtime.journal.replay()

            def foreign(*args: object, **kwargs: object) -> object:
                calls.append((args, kwargs))
                return original(*args, **kwargs)

            def donor(*_args: object, **_kwargs: object) -> object:
                raise AssertionError("foreign helper body must never execute")

            def observe(frame: FrameType, event: str, _arg: object) -> None:
                if (
                    event == "call"
                    and frame.f_code is donor.__code__
                    and frame.f_globals is original.__globals__
                ):
                    calls.append("same-function-foreign-code")

            caught: Exception | None = None
            assert sys.getprofile() is None
            try:
                sys.setprofile(observe)
                with monkeypatch.context() as changed:
                    if replacement == "binding":
                        changed.setattr(module, helper, foreign)
                    else:
                        original.__code__ = donor.__code__
                    try:
                        NativeHistory.transition(value.history, P)
                    except Exception as error:  # noqa: BLE001 -- Keep original substituted outcome as DATA, never normalize it into success.
                        caught = error
                    effects = (
                        tuple(calls),
                        value.service.runtime.journal.replay(),
                        tuple(value.service.runtime._current_status_pending),
                        tuple(value.service.runtime._outbox),
                    )
            finally:
                original.__code__ = original_code
                sys.setprofile(None)
            restored = NativeHistory.transition(value.history, P)
            assert restored is None
            assert effects == ((), before, (), ())
            assert type(caught) is InstallationHistoryError
            assert not value.service.runtime._pending

    asyncio.run(run())


def _clock_donor(owner: brain._InstallationOwner) -> Clock:
    """A foreign getter that returns the SAME real Clock; never legitimate authority."""
    return owner.runtime.clock


class _ClockOriginMutation:
    """Observe actual defining operations; no native frame/owner/Clock substitution."""

    def __init__(self, replacement: str, *, prebind: bool) -> None:
        descriptor = getattr_static(brain._InstallationOwner, "clock")
        assert type(descriptor) is property
        getter = descriptor.fget
        assert type(getter) is FunctionType
        self.descriptor, self.getter, self.code = descriptor, getter, getter.__code__
        self.replacement, self.prebind = replacement, prebind
        self.patch = pytest.MonkeyPatch()
        self.applied = False
        self.applications = 0
        self.foreign: list[str] = []
        self.effects: list[str] = []
        self.runtime: BrainRuntime | None = None
        self.server: BrainServer | None = None
        self.bind_code = brain._bind_installation_owner.__code__
        self.native_bind_code = BrainRuntime._bind_installation.__code__
        self.snapshot_code = reader.installed_snapshot.__code__
        self.append_code = BrainJournal.append.__code__

    def apply(self) -> None:
        self.applied = True
        self.applications += 1
        if self.replacement == "descriptor":
            self.patch.setattr(brain._InstallationOwner, "clock", property(_clock_donor))
        else:
            assert self.replacement == "same_fget_code"
            self.getter.__code__ = _clock_donor.__code__

    def restore(self) -> None:
        self.getter.__code__ = self.code
        self.patch.undo()
        self.applied = False

    def observe(self, frame: FrameType, event: str, _arg: object) -> None:
        if event != "call":
            return
        if frame.f_code is _clock_donor.__code__:
            self.foreign.append("foreign-getter")
        if self.prebind and not self.applications and frame.f_code is self.bind_code:
            runtime, server = frame.f_locals.get("runtime"), frame.f_locals.get("server")
            assert type(runtime) is BrainRuntime
            assert type(server) is BrainServer
            self.runtime, self.server = runtime, server
            self.apply()  # At the original binder entry, before its first native getter.
        if self.applied:
            for code, effect in (
                (self.native_bind_code, "native-bind"),
                (self.snapshot_code, "native-snapshot"),
                (self.append_code, "journal-append"),
            ):
                if frame.f_code is code:
                    self.effects.append(effect)


async def _healthy_clock_factory_control(
    leaf: Path,
    root: Path,
    patch: pytest.MonkeyPatch,
) -> None:
    with patch.context() as data:
        async with native_history_service(leaf, root, data) as value:
            owner = value.service._installation
            assert owner is not None
            owner.check(P)
            assert owner.clock is value.service.runtime.clock is value.clock
            assert value.history.owner is owner
            assert P in value.history._active
            assert not value.service.runtime._current_status_pending
            assert not value.service.runtime._outbox


async def _clock_factory_attempt(
    leaf: Path,
    root: Path,
    patch: pytest.MonkeyPatch,
    mutation: _ClockOriginMutation,
) -> Exception | None:
    caught: Exception | None = None
    with patch.context() as data:
        assert sys.getprofile() is None
        try:
            sys.setprofile(mutation.observe)
            try:
                async with native_history_service(leaf, root, data):
                    # On an unfixed source preserve original resource cleanup too.
                    mutation.restore()
            except Exception as error:  # noqa: BLE001 -- Capture actual constructor outcome, then compare the exact refusal after original cleanup/restoration.
                caught = error
        finally:
            mutation.restore()
            sys.setprofile(None)
    return caught


@pytest.mark.parametrize("replacement", ["descriptor", "same_fget_code"])
def test_clock_declaring_origin_refuses_before_original_native_bind_and_first_getter(
    tmp_path: Path,
    owned_status_files: Path,
    monkeypatch: pytest.MonkeyPatch,
    replacement: str,
) -> None:
    for name in ("healthy", "changed", "restored"):
        (tmp_path / name).mkdir()

    async def run() -> None:
        await _healthy_clock_factory_control(tmp_path / "healthy", owned_status_files, monkeypatch)
        mutation = _ClockOriginMutation(replacement, prebind=True)
        caught = await _clock_factory_attempt(
            tmp_path / "changed",
            owned_status_files,
            monkeypatch,
            mutation,
        )
        runtime, server = mutation.runtime, mutation.server
        assert runtime is not None
        assert server is not None
        effects = (
            tuple(mutation.foreign),
            tuple(mutation.effects),
            runtime._installation_owner,
            server._installation,
            tuple(runtime.journal._entries),
            runtime.journal._closed,
            tuple(runtime._current_status_pending),
            tuple(runtime._outbox),
            tuple(runtime._sessions),
        )
        await _healthy_clock_factory_control(tmp_path / "restored", owned_status_files, monkeypatch)
        assert getattr_static(brain._InstallationOwner, "clock") is mutation.descriptor
        assert mutation.getter.__code__ is mutation.code
        assert mutation.applications == 1
        assert type(caught) is InstallationHeldError
        assert effects == ((), (), None, None, (), True, (), (), ())

    asyncio.run(run())


@pytest.mark.parametrize("replacement", ["descriptor", "same_fget_code"])
def test_clock_declaring_origin_refuses_after_bind_before_later_native_snapshot_then_restores(
    tmp_path: Path,
    owned_status_files: Path,
    monkeypatch: pytest.MonkeyPatch,
    replacement: str,
) -> None:
    async def run() -> None:
        async with native_history_service(tmp_path, owned_status_files, monkeypatch) as value:
            owner = value.service._installation
            assert owner is not None
            owner.check(P)
            before, active = value.service.runtime.journal.replay(), value.history._active[P]
            mutation = _ClockOriginMutation(replacement, prebind=False)
            caught: Exception | None = None
            assert sys.getprofile() is None
            try:
                sys.setprofile(mutation.observe)
                mutation.apply()
                try:
                    owner.check(P)
                except Exception as error:  # noqa: BLE001 -- Capture the actual source-HOLD without replacing its type or claiming runtime success.
                    caught = error
                effects = (
                    tuple(mutation.foreign),
                    tuple(mutation.effects),
                    value.service.runtime.journal.replay(),
                    value.history._active[P],
                    tuple(value.service.runtime._current_status_pending),
                    tuple(value.service.runtime._outbox),
                )
            finally:
                mutation.restore()
                sys.setprofile(None)
            owner.check(P)
            assert owner.clock is value.clock
            assert value.history._active[P] is active
            assert P not in value.service.runtime._installation_holds
            assert getattr_static(brain._InstallationOwner, "clock") is mutation.descriptor
            assert mutation.getter.__code__ is mutation.code
            assert effects == ((), (), before, active, (), ())
            assert type(caught) is InstallationHeldError

    asyncio.run(run())
