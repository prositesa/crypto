"""Actual Core owners with declared unit privilege/path and projection-DATA seams.

These tests do not prove UID1001, SO_PEERCRED, a protected RO mount, P0 or an
installed CLI. The reader's supplied rows/HUMAN settings are synthetic fixtures;
real Runtime/Journal/PackStore/SettingsFile/Admin enforce the composition effects.
No provider, account, canary, charter or readiness authority is fabricated.
"""

from __future__ import annotations

import asyncio
import os
from dataclasses import replace
from hashlib import sha256
from typing import TYPE_CHECKING, cast

import pytest

from tests.unit.brain.short_paths import tmp_path as tmp_path  # noqa: PLC0414 -- Explicit scoped pytest fixture re-export.
from tests.unit.config.support import row
from tests.unit.service import test_brain_installation as projection_data
from tests.unit.service.test_app import settings_at
from tests.unit.service.test_brain_account_context import files as files  # noqa: PLC0414 -- Complete actual-files DATA fixture closure.
from tests.unit.service.test_brain_account_status import (
    status_files as account_context_files,  # noqa: F401 -- Existing STATUS category in the declared DATA profile.
)
from trader.agent.brain.journal import BrainJournal, JournalBrokenError
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.readviews import BrainReadProjection
from trader.agent.brain.runtime import BrainRuntime, RuntimeRefusedError
from trader.config.brain_keys import MODEL_KEYS
from trader.config.settings import build_settings
from trader.sys.service import brain
from trader.sys.service import brain_installation as reader
from trader.sys.service import brain_status_listener as listener_data
from trader.sys.service import brain_status_rpc as rpc_data
from trader.sys.service.brain_admin import BrainAdmin, SettingsFile
from trader.sys.service.brain_installation import InstallationUnavailableError
from trader.sys.service.brain_packs import PackStore
from trader_domain import brain_adminwire as aw
from trader_domain.brain_catalog import UID_OF, ProviderId
from trader_domain.brain_portal_view import DiscussionRead
from trader_domain.brain_records import (
    AdminVerb,
    BrainAdminRecord,
    DayAnchorRecord,
    InstallationObservationRecordV1,
)
from trader_domain.brain_specs import SPECS, ProviderSpec
from trader_domain.brain_wire import LinkFrame, RunnerHello
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import ManualClock

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence
    from pathlib import Path

    from trader.agent.brain.runtime import Session
    from trader.config.settings import Settings
    from trader_domain.brain_records import JournalEntry
    from trader_domain.clock import Clock

_P = ProviderId.CLAUDE_CLI
_OBSERVED_TREE = "d" * 64
_DESIRED_TREE = "e" * 64
_MODEL = "sonnet"
_UTC = 1_700_000_000_000_000_000


class Log:
    def __init__(self) -> None:
        self.events: list[tuple[str, dict[str, str | int | None]]] = []

    def emit(self, event: str, **fields: str | int | None) -> None:
        self.events.append((event, fields))


class NoSendChannel:
    async def send(self, _frame: LinkFrame) -> None:
        raise AssertionError("installation composition must not send provider work")


def _settings(tmp_path: Path, patch: pytest.MonkeyPatch) -> Settings:
    base = settings_at(tmp_path / "service")
    endpoint = tmp_path / "brain-link"
    endpoint.mkdir(mode=0o710)
    # Ordinary unit metadata seams only. The production native guard is unchanged.
    patch.setattr(brain, "_CORE_UID", os.geteuid())
    patch.setattr(brain, "_native_group", os.getegid)
    # Declared tester-role DATA only; native UID/group/mount guards are not mocked.
    patch.setattr(listener_data, "_group", os.getegid)
    patch.setattr(rpc_data, "_CORE_UID", os.geteuid())
    patch.setattr(brain, "_BRAIN_SOCKET", endpoint / "brain.sock")
    return build_settings(
        base.bootstrap,
        (row(MODEL_KEYS[_P, "forecaster"], '"' + _MODEL + '"'),),
    )


def _reader_leaves(
    directory: Path, patch: pytest.MonkeyPatch, *, boot_id: str, time_namespace: str
) -> None:
    """Only the native IO leaves of the original installation reader are DATA."""
    directory.mkdir(exist_ok=True)
    mount = directory / "mountinfo-DATA"
    mount.write_text("1 2 0:3 / /run/trader-brain-installed ro - tmpfs none ro\n", encoding="utf-8")
    patch.setattr(reader, "MOUNTINFO", mount)
    patch.setattr(reader, "_boot_id", lambda: boot_id)
    patch.setattr(reader, "_time_namespace", lambda: time_namespace)


def projection_leaves(
    clock: Clock,
    patch: pytest.MonkeyPatch,
    directory: Path,
    *,
    tree: str = _OBSERVED_TREE,
    boot_id: str = projection_data._BOOT,
    time_namespace: str = projection_data._TIME,
) -> list[bytes]:
    """PR196: brain.installed_snapshot stays the factory-census original. The original reader
    runs (RO mount check, codec, freshness, double read); its projection leaf answers one
    closed _P row published at each read on the owner's own Clock, the stable live-owner DATA
    the replaced snapshot fake supplied. No protected-file, mount or CLI authority."""
    reads: list[bytes] = []

    def projection() -> bytes:
        value = projection_data._projection()
        now = clock.monotonic_ns()
        rows = [
            observation
            for observation in cast("list[dict[str, object]]", value["observations"])
            if observation["provider_id"] == _P.value
        ]
        for observation in rows:
            observation.update(tree_pin_sha256=tree, tree_sha256=tree, measured_mono_ns=now)
        value.update(
            boot_id=boot_id, time_namespace=time_namespace, published_mono_ns=now, observations=rows
        )
        raw = canonical_bytes(value) + b"\n"
        reads.append(raw)
        return raw

    _reader_leaves(directory, patch, boot_id=boot_id, time_namespace=time_namespace)
    patch.setattr(reader, "_protected_projection", projection)
    return reads


def refusing_leaves(directory: Path, patch: pytest.MonkeyPatch, error: Exception) -> None:
    """The original reader reaches its projection leaf, which raises the typed refusal."""

    def refused() -> bytes:
        raise error

    _reader_leaves(
        directory, patch, boot_id=projection_data._BOOT, time_namespace=projection_data._TIME
    )
    patch.setattr(reader, "_protected_projection", refused)


def _hello(provider: ProviderId = _P, tree: str = _OBSERVED_TREE) -> RunnerHello:
    return RunnerHello(
        provider_id=provider,
        cli_version=SPECS[provider].version_pin,
        tree_sha256=tree,
        start_nonce="0123456789abcdef0123456789abcdef",
    )


def _status(service: brain.BrainService) -> aw.AdminStateV2:
    assert type(service.admin) is BrainAdmin
    result = service.admin.handle(
        aw.AdminReadV2(v=2, request_id="fixture-status", verb="brain.status")
    )
    assert type(result) is aw.AdminStateV2
    assert result.dispatch_capability == "UNVERIFIED"
    return result


def _assert_factory_locks(service: brain.BrainService, settings: Settings, clock: Clock) -> None:
    directory = settings.bootstrap.data_path() / "brain"
    with pytest.raises(BlockingIOError):
        PackStore(directory / "packs")
    with pytest.raises(JournalBrokenError):
        BrainJournal.open(directory / "journal", clock, state_digest=provider_state_digest)
    with pytest.raises(BlockingIOError):
        SettingsFile(directory, service.runtime.journal, settings)


def _assert_retired_factory_observation(journal: BrainJournal, source: bytes) -> None:
    entries = journal.replay()
    assert tuple(type(entry.record) for entry in entries) == (
        DayAnchorRecord,
        InstallationObservationRecordV1,
        InstallationObservationRecordV1,
    )
    anchor, accepted, retired = entries
    assert accepted.record == InstallationObservationRecordV1(
        at_utc_ns=_UTC,
        provider_id=_P,
        stage="ACCEPTED",
        source_json=source.decode("utf-8"),
        source_sha256=sha256(source).hexdigest(),
        previous_accepted_record_hash=None,
        accepted_record_hash=None,
    )
    assert retired.record == InstallationObservationRecordV1(
        at_utc_ns=_UTC,
        provider_id=_P,
        stage="RETIRED",
        source_json=None,
        source_sha256=None,
        previous_accepted_record_hash=None,
        accepted_record_hash=accepted.record_hash,
    )
    assert accepted.prev_hash == anchor.record_hash
    assert retired.prev_hash == accepted.record_hash


@pytest.mark.usefixtures("account_context_files")
def test_factory_uses_owned_clock_ceiling_and_only_observed_hello_with_real_owners(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = _settings(tmp_path, monkeypatch)
    clock, log = ManualClock(_UTC, 1_000_000_000), Log()
    calls: list[tuple[Clock, int]] = []

    def observed(owner_clock: Clock, *, max_age_ms: int) -> Mapping[ProviderId, ProviderSpec]:
        calls.append((owner_clock, max_age_ms))
        assert not (settings.bootstrap.data_path() / "brain").exists()
        return {_P: replace(SPECS[_P], tree_sha256=_OBSERVED_TREE)}

    monkeypatch.setattr(brain, "installed_specs", observed)
    reads = projection_leaves(clock, monkeypatch, tmp_path / "installation-leaves")
    service = brain.production_brain(settings, clock, log)
    directory = settings.bootstrap.data_path() / "brain"
    session: Session | None = None
    try:
        assert len(calls) == 1
        assert calls[0][0] is clock
        assert calls[0][1] == 300_000
        assert reads  # The live owner sampled the original reader.
        assert type(service.runtime) is BrainRuntime
        assert type(service.runtime.journal) is BrainJournal
        assert service.runtime.clock is clock
        assert service.runtime.journal._clock is clock
        component_healthy = service.runtime.available
        assert component_healthy is True  # Owner health, not provider readiness.
        assert service.runtime.forecast_routes() == ()
        assert service.runtime.book.snapshot() == ()
        assert _status(service).state == "CURRENT"
        with pytest.raises(RuntimeRefusedError, match="PINNED_RELEASE_REQUIRED"):
            service.runtime.attach(UID_OF[_P] + 30, _hello(tree=_DESIRED_TREE), NoSendChannel())
        session = service.runtime.attach(UID_OF[_P] + 30, _hello(), NoSendChannel())
        assert session.hello.tree_sha256 == _OBSERVED_TREE
        missing = ProviderId.CODEX_CLI
        with pytest.raises(RuntimeRefusedError, match="INSTALLATION_UNAVAILABLE"):
            service.runtime.attach(UID_OF[missing] + 30, _hello(missing), NoSendChannel())
        assert service.runtime.forecast_routes() == ()
        _assert_factory_locks(service, settings, clock)
        assert not log.events
    finally:
        if session is not None:
            service.runtime.detach(session)
            assert service.runtime._sessions.get(_P) is not session
        asyncio.run(service.close())
    assert service.runtime.available is False
    with PackStore(directory / "packs") as packs:
        assert packs.get("a" * 64) is None
    with BrainJournal.open(
        directory / "journal", clock, state_digest=provider_state_digest
    ) as journal:
        assert reads
        assert len(set(reads)) == 1
        _assert_retired_factory_observation(journal, reads[0])
        files = SettingsFile(directory, journal, settings)
        files.close()


@pytest.mark.usefixtures("account_context_files")
def test_factory_seeds_discussion_once_after_installation_records_are_durable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = _settings(tmp_path, monkeypatch)
    clock = ManualClock(_UTC, 1_000_000_000)
    projection_batches: list[tuple[JournalEntry, ...]] = []
    original_extend = BrainReadProjection.extend

    def observe_seed(owner: BrainReadProjection, entries: Sequence[JournalEntry]) -> None:
        original_extend(owner, entries)
        projection_batches.append(tuple(entries))

    def observed(_clock: Clock, *, max_age_ms: int) -> Mapping[ProviderId, ProviderSpec]:
        del max_age_ms  # The existing factory test verifies the configuration ceiling.
        return {_P: replace(SPECS[_P], tree_sha256=_OBSERVED_TREE)}

    monkeypatch.setattr(brain, "installed_specs", observed)
    monkeypatch.setattr(BrainReadProjection, "extend", observe_seed)
    projection_leaves(clock, monkeypatch, tmp_path / "installation-leaves")
    service = brain.production_brain(settings, clock, Log())
    try:
        entries = service.runtime.journal.replay()
        assert isinstance(entries[-1].record, InstallationObservationRecordV1)
        assert projection_batches == [entries]
        assert type(service.admin) is BrainAdmin
        discussions = service.admin.handle(
            aw.AdminDiscussionReadV2(
                v=2,
                request_id="factory-discussion",
                verb="brain.discussion",
                projection="private-discussion/v1",
                query=DiscussionRead(),
            )
        )
        assert isinstance(discussions, aw.AdminDiscussionStateV2)
        assert discussions.view.source_entry_count == len(entries)
        assert discussions.view.source_tip_hash == entries[-1].record_hash
        assert discussions.view.rows == ()
    finally:
        asyncio.run(service.close())


@pytest.mark.parametrize(
    "code",
    [
        "BRAIN_INSTALLATION_UNAVAILABLE",
        "BRAIN_INSTALLATION_CUSTODY_REFUSED",
        "BRAIN_INSTALLATION_STALE_OR_FUTURE",
        "BRAIN_INSTALLATION_KERNEL_BOOT_DIFFERS",
        "BRAIN_INSTALLATION_TIME_NAMESPACE_DIFFERS",
        "synthetic-private-native-detail",
    ],
)
@pytest.mark.usefixtures("account_context_files")
def test_typed_projection_refusal_keeps_catalog_models_and_unverified_administration(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    code: str,
) -> None:
    settings = _settings(tmp_path, monkeypatch)
    clock, log = ManualClock(_UTC), Log()

    def refused(_clock: Clock, *, max_age_ms: int) -> Mapping[ProviderId, ProviderSpec]:
        assert max_age_ms == 300_000
        raise InstallationUnavailableError(code)

    monkeypatch.setattr(brain, "installed_specs", refused)
    refusing_leaves(
        tmp_path / "installation-leaves", monkeypatch, InstallationUnavailableError(code)
    )
    service = brain.production_brain(settings, clock, log)
    try:
        status = _status(service)
        assert status.state == "CURRENT"
        assert {row.key: row.value for row in status.values}[
            MODEL_KEYS[_P, "forecaster"].name
        ] == _MODEL
        assert service.runtime.available is True
        assert service.runtime.forecast_routes() == ()
        assert service.runtime.book.snapshot() == ()
        assert service.runtime.journal.replay() == ()
        assert all(spec.tree_sha256 is None for spec in service.runtime._specs.values())
        with pytest.raises(RuntimeRefusedError, match="INSTALLATION_UNAVAILABLE"):
            service.runtime.attach(UID_OF[_P] + 30, _hello(), NoSendChannel())
        assert log.events == [
            ("brain", {"state": "INSTALLATION_UNAVAILABLE", "provider_readiness": "UNVERIFIED"}),
            (
                "brain",
                {
                    "state": "INSTALLATION_UNAVAILABLE",
                    "provider_readiness": "UNVERIFIED",
                    "error_type": "InstallationUnavailableError",
                },
            ),
        ]
        assert code not in repr(log.events)
    finally:
        asyncio.run(service.close())


@pytest.mark.usefixtures("account_context_files")
def test_unobserved_compiled_desired_trees_are_cleared_instead_of_becoming_installation(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = _settings(tmp_path, monkeypatch)
    monkeypatch.setattr(
        brain,
        "SPECS",
        {provider: replace(spec, tree_sha256=_DESIRED_TREE) for provider, spec in SPECS.items()},
    )

    def absent(_clock: Clock, *, max_age_ms: int) -> Mapping[ProviderId, ProviderSpec]:
        assert max_age_ms == 300_000
        raise InstallationUnavailableError("BRAIN_INSTALLATION_UNAVAILABLE")

    monkeypatch.setattr(brain, "installed_specs", absent)
    refusing_leaves(
        tmp_path / "installation-leaves",
        monkeypatch,
        InstallationUnavailableError("BRAIN_INSTALLATION_UNAVAILABLE"),
    )
    service = brain.production_brain(settings, ManualClock(_UTC), Log())
    try:
        assert _status(service).dispatch_capability == "UNVERIFIED"
        assert set(service.runtime._specs) == set(SPECS)
        for provider, spec in service.runtime._specs.items():
            assert spec.tree_sha256 is None
            assert SPECS[provider].tree_sha256 is None
            with pytest.raises(RuntimeRefusedError, match="INSTALLATION_UNAVAILABLE"):
                service.runtime.attach(
                    UID_OF[provider] + 30, _hello(provider, _DESIRED_TREE), NoSendChannel()
                )
        assert service.runtime.book.snapshot() == ()
    finally:
        asyncio.run(service.close())


@pytest.mark.usefixtures("account_context_files")
def test_unavailable_projection_keeps_live_admin_model_edit_without_provider_readiness(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = _settings(tmp_path, monkeypatch)

    def absent(_clock: Clock, *, max_age_ms: int) -> Mapping[ProviderId, ProviderSpec]:
        assert max_age_ms == 300_000
        raise InstallationUnavailableError("BRAIN_INSTALLATION_UNAVAILABLE")

    monkeypatch.setattr(brain, "installed_specs", absent)
    refusing_leaves(
        tmp_path / "installation-leaves",
        monkeypatch,
        InstallationUnavailableError("BRAIN_INSTALLATION_UNAVAILABLE"),
    )

    async def run() -> None:
        service = brain.production_brain(settings, ManualClock(_UTC), Log())
        try:
            await service.start()
            assert brain._BRAIN_SOCKET.is_socket()
            current = _status(service)
            assert type(service.admin) is BrainAdmin
            reply = service.admin.handle(
                aw.AdminWriteV2(
                    v=2,
                    request_id="fixture-model-edit",
                    verb=AdminVerb.ROLES_SET,
                    device_id="synthetic-unit-portal",
                    provider_id=_P,
                    if_settings_sha256=current.settings_sha256,
                    changes=(
                        aw.SettingChangeV2(key=MODEL_KEYS[_P, "forecaster"].name, value="opus"),
                    ),
                )
            )
            assert type(reply) is aw.AdminStateV2
            assert reply.state == "APPLIED"
            assert reply.dispatch_capability == "UNVERIFIED"
            assert {row.key: row.value for row in reply.values}[
                MODEL_KEYS[_P, "forecaster"].name
            ] == "opus"
            assert service.runtime._models[_P, "forecaster"] == "opus"
            assert service.runtime._charter is None
            assert service.runtime.available is True
            assert service.runtime.forecast_routes() == ()
            assert service.runtime.book.snapshot() == ()
            records = service.runtime.journal.replay()
            assert len(records) == 2
            assert type(records[0].record) is DayAnchorRecord
            assert type(records[1].record) is BrainAdminRecord
            assert records[1].record.verb is AdminVerb.ROLES_SET
            with pytest.raises(RuntimeRefusedError, match="INSTALLATION_UNAVAILABLE"):
                service.runtime.attach(UID_OF[_P] + 30, _hello(), NoSendChannel())
        finally:
            await service.close()
        assert not brain._BRAIN_SOCKET.exists()

    asyncio.run(run())


def test_unexpected_projection_failure_is_not_masked_or_creates_brain_owners(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = _settings(tmp_path, monkeypatch)
    error = RuntimeError("synthetic unexpected projection implementation failure")

    def unexpected(_clock: Clock, *, max_age_ms: int) -> Mapping[ProviderId, ProviderSpec]:
        assert max_age_ms == 300_000
        raise error

    monkeypatch.setattr(brain, "installed_specs", unexpected)
    log = Log()
    with pytest.raises(RuntimeError) as caught:
        brain.production_brain(settings, ManualClock(_UTC), log)
    assert caught.value is error
    assert not (settings.bootstrap.data_path() / "brain").exists()
    assert not log.events


def test_native_owner_refusal_precedes_installation_reader_and_any_journal_creation(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = _settings(tmp_path, monkeypatch)

    def owner_refused() -> int:
        raise RuntimeRefusedError("NATIVE_BRAINRUN_GROUP_REQUIRED")

    def forbidden(_clock: Clock, *, max_age_ms: int) -> Mapping[ProviderId, ProviderSpec]:
        del max_age_ms
        raise AssertionError("projection must not be read before native owner admission")

    monkeypatch.setattr(brain, "_native_group", owner_refused)
    monkeypatch.setattr(brain, "installed_specs", forbidden)
    with pytest.raises(RuntimeRefusedError, match="NATIVE_BRAINRUN_GROUP_REQUIRED"):
        brain.production_brain(settings, ManualClock(_UTC), Log())
    assert not (settings.bootstrap.data_path() / "brain").exists()


def test_brain_installation_factory_pins_its_subject_constants() -> None:
    assert ProviderId.CLAUDE_CLI.value == "claude_cli"
