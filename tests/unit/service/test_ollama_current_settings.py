"""UNRUN original Store/generation DATA controls; no authenticated H5 claim.

Requires the actual P9 OLLAMA_KEYS registry import/membership dependency before
Linux execution. No substitute Registry, bootstrap file or fake database exists.
"""

from __future__ import annotations

import threading
from functools import partial
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.config.support import ANALYST, row, valid_bootstrap
from tests.unit.store.runtime_support import Background, HeldWriter, queued_jobs, wait_until
from tests.unit.store.test_configuration_generation import runtime as runtime  # noqa: PLC0414 -- Actual original Store fixture.
from tests.unit.store.test_native_configuration import _seed_data
from trader.config.ollama_settings import OLLAMA_KEYS
from trader.store.repos.configuration import NativeConfigurationRepository
from trader.sys.service import ollama_current_settings as subject
from trader_domain.clock import NS_PER_MS

if TYPE_CHECKING:
    from trader.config.rows import ActorRef
    from trader.store.connection import WriterConnection
    from trader.store.repos.configuration import ConfigurationCapture
    from trader.store.runtime import ConfigurationGeneration, ExecutionStoreRuntime
    from trader_domain.clock import ManualClock

_VALUES = (4, 8192, 1024, 120, 65536)
_FIELDS = {
    "num_thread": 4,
    "num_ctx": 8192,
    "num_predict": 1024,
    "timeout_s": 120,
    "max_response_bytes": 65536,
}


def _deadline(runtime: ExecutionStoreRuntime) -> int:
    return runtime.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS


def _seed(
    runtime: ExecutionStoreRuntime, *, missing: int | None = None, actor: ActorRef | None = None
) -> None:
    owner = runtime.core_writer
    for index, (key, value) in enumerate(zip(OLLAMA_KEYS, _VALUES, strict=True)):
        if index == missing:
            continue
        document = row(key, str(value)) if actor is None else row(key, str(value), actor=actor)
        owner.call(
            partial(_seed_data, document=document, clock=runtime.clock),
            wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        )


def test_original_rows_and_generation_share_one_owned_startup_job_but_remain_unbound(
    runtime: ExecutionStoreRuntime, monkeypatch: pytest.MonkeyPatch
) -> None:
    _seed(runtime)
    owner = runtime.core_writer
    original_generation = runtime.configuration_generation
    original_capture = NativeConfigurationRepository._capture
    events: list[tuple[str, int, bool]] = []

    def generation(writer: WriterConnection) -> ConfigurationGeneration:
        events.append(
            ("generation", threading.get_ident(), owner.audit_connection_is_owned(writer))
        )
        return original_generation(writer)

    def capture(
        self: NativeConfigurationRepository, writer: WriterConnection
    ) -> ConfigurationCapture | None:
        events.append(("rows", threading.get_ident(), owner.audit_connection_is_owned(writer)))
        return original_capture(self, writer)

    monkeypatch.setattr(runtime, "configuration_generation", generation)
    monkeypatch.setattr(NativeConfigurationRepository, "_capture", capture)
    reader = subject.OllamaCurrentSettingsCapture(runtime, valid_bootstrap())
    assert reader.binding == "UNBOUND"
    data = reader.capture_data(deadline_ns=_deadline(runtime))
    assert data.policy_fields_data() == _FIELDS
    assert dict(data.versions) == {key.name: 1 for key in OLLAMA_KEYS}
    assert [kind for kind, _thread, _owned in events] == ["generation", "rows", "generation"]
    assert len({thread for _kind, thread, _owned in events}) == 1
    assert all(thread != threading.get_ident() for _kind, thread, _owned in events)
    assert all(owned for _kind, _thread, owned in events)
    assert reader.binding == "UNBOUND"  # HUMAN row text never registers an authenticated writer.
    assert reader.read_data(deadline_ns=_deadline(runtime)) is data


def test_absent_original_history_does_not_produce_defaults(runtime: ExecutionStoreRuntime) -> None:
    reader = subject.OllamaCurrentSettingsCapture(runtime, valid_bootstrap())
    with pytest.raises(
        subject.OllamaCurrentSettingsHeldError, match="OLLAMA_SETTINGS_ROWS_UNAVAILABLE"
    ):
        reader.capture_data(deadline_ns=_deadline(runtime))
    assert reader.binding == "UNBOUND"
    with pytest.raises(
        subject.OllamaCurrentSettingsHeldError, match="OLLAMA_SETTINGS_NOT_CAPTURED"
    ):
        reader.read_data(deadline_ns=_deadline(runtime))


@pytest.mark.parametrize("missing", [0, 1, 2, 3, 4])
def test_each_partial_h5_history_is_held_without_selecting_missing_values(
    runtime: ExecutionStoreRuntime, missing: int
) -> None:
    _seed(runtime, missing=missing)
    reader = subject.OllamaCurrentSettingsCapture(runtime, valid_bootstrap())
    with pytest.raises(
        subject.OllamaCurrentSettingsHeldError, match="OLLAMA_SETTINGS_VALUES_UNAVAILABLE"
    ):
        reader.capture_data(deadline_ns=_deadline(runtime))
    assert reader.binding == "UNBOUND"


def test_original_loader_class_violation_stays_unavailable(runtime: ExecutionStoreRuntime) -> None:
    _seed(runtime, actor=ANALYST)
    reader = subject.OllamaCurrentSettingsCapture(runtime, valid_bootstrap())
    with pytest.raises(
        subject.OllamaCurrentSettingsHeldError, match="OLLAMA_SETTINGS_VALUES_UNAVAILABLE"
    ):
        reader.capture_data(deadline_ns=_deadline(runtime))


def test_actual_config_commit_invalidates_the_original_generation_without_refresh(
    runtime: ExecutionStoreRuntime,
) -> None:
    _seed(runtime)
    reader = subject.OllamaCurrentSettingsCapture(runtime, valid_bootstrap())
    before = reader.capture_data(deadline_ns=_deadline(runtime))
    document = row(OLLAMA_KEYS[0], "5", version=2)
    runtime.core_writer.call(
        lambda writer: _seed_data(writer, document, runtime.clock),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )
    with pytest.raises(
        subject.OllamaCurrentSettingsHeldError, match="OLLAMA_SETTINGS_GENERATION_CHANGED"
    ):
        reader.read_data(deadline_ns=_deadline(runtime))
    with pytest.raises(
        subject.OllamaCurrentSettingsHeldError, match="OLLAMA_SETTINGS_GENERATION_CHANGED"
    ):
        reader.capture_data(deadline_ns=_deadline(runtime))
    assert before.policy_fields_data() == _FIELDS  # Historical DATA is not fresh permission.
    assert reader.binding == "UNBOUND"


def test_busy_actual_writer_is_unavailable_not_retired_or_an_accepted_cache(
    runtime: ExecutionStoreRuntime,
) -> None:
    _seed(runtime)
    reader = subject.OllamaCurrentSettingsCapture(runtime, valid_bootstrap())
    data = reader.capture_data(deadline_ns=_deadline(runtime))
    owner = runtime.core_writer
    with HeldWriter(owner):
        with pytest.raises(
            subject.OllamaCurrentSettingsHeldError, match="OLLAMA_SETTINGS_RECHECK_UNAVAILABLE"
        ):
            reader.read_data(deadline_ns=_deadline(runtime))
        assert queued_jobs(owner) == 1
    assert reader.read_data(deadline_ns=_deadline(runtime)) is data


def test_reader_close_does_not_close_or_reclassify_the_borrowed_store(
    runtime: ExecutionStoreRuntime,
) -> None:
    _seed(runtime)
    reader = subject.OllamaCurrentSettingsCapture(runtime, valid_bootstrap())
    reader.capture_data(deadline_ns=_deadline(runtime))
    owner = runtime.core_writer
    reader.close()
    reader.close()
    with pytest.raises(subject.OllamaCurrentSettingsHeldError, match="OLLAMA_SETTINGS_DATA_CLOSED"):
        reader.read_data(deadline_ns=_deadline(runtime))
    assert runtime.core_writer is owner


def test_actual_store_clock_replacement_is_held(
    runtime: ExecutionStoreRuntime, clock: ManualClock
) -> None:
    _seed(runtime)
    reader = subject.OllamaCurrentSettingsCapture(runtime, valid_bootstrap())
    reader.capture_data(deadline_ns=_deadline(runtime))
    original = runtime.clock
    replacement = type(clock)(clock.now_utc_ns(), clock.monotonic_ns())
    try:
        runtime.clock = replacement
        with pytest.raises(
            subject.OllamaCurrentSettingsHeldError, match="OLLAMA_SETTINGS_CLOCK_CHANGED"
        ):
            reader.read_data(deadline_ns=_deadline(runtime))
    finally:
        runtime.clock = original


def test_same_deadline_is_checked_again_after_actual_metadata_observation(
    runtime: ExecutionStoreRuntime, clock: ManualClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    _seed(runtime)
    reader = subject.OllamaCurrentSettingsCapture(runtime, valid_bootstrap())
    reader.capture_data(deadline_ns=_deadline(runtime))
    deadline = _deadline(runtime)
    original = runtime.observe_configuration

    def late(
        baseline: ConfigurationGeneration, *, deadline_ns: int
    ) -> ConfigurationGeneration | None:
        actual = original(baseline, deadline_ns=deadline_ns)
        assert actual == baseline
        clock.advance_ns(deadline - clock.monotonic_ns())
        return actual

    monkeypatch.setattr(runtime, "observe_configuration", late)
    with pytest.raises(
        subject.OllamaCurrentSettingsHeldError, match="OLLAMA_SETTINGS_DEADLINE_ENDED"
    ):
        reader.read_data(deadline_ns=deadline)


def test_a_close_during_actual_startup_wait_never_publishes_a_late_capture(
    runtime: ExecutionStoreRuntime,
) -> None:
    _seed(runtime)
    reader = subject.OllamaCurrentSettingsCapture(runtime, valid_bootstrap())
    owner = runtime.core_writer
    with HeldWriter(owner) as held:
        background = Background(
            lambda: reader.capture_data(deadline_ns=_deadline(runtime)), "current-settings-capture"
        )
        try:
            wait_until(lambda: queued_jobs(owner) == 2)
            reader.close()
            assert not background.done.is_set()
        finally:
            held.release.set()
        with pytest.raises(
            subject.OllamaCurrentSettingsHeldError, match="OLLAMA_SETTINGS_DATA_CLOSED"
        ):
            background.result()
    assert runtime.core_writer is owner


@pytest.mark.asyncio
async def test_event_loop_never_performs_the_original_capture_or_metadata_io(
    runtime: ExecutionStoreRuntime,
) -> None:
    reader = subject.OllamaCurrentSettingsCapture(runtime, valid_bootstrap())
    with pytest.raises(
        subject.OllamaCurrentSettingsHeldError, match="OLLAMA_SETTINGS_OFF_LOOP_REQUIRED"
    ):
        reader.capture_data(deadline_ns=_deadline(runtime))
    with pytest.raises(
        subject.OllamaCurrentSettingsHeldError, match="OLLAMA_SETTINGS_OFF_LOOP_REQUIRED"
    ):
        reader.read_data(deadline_ns=_deadline(runtime))
    assert reader.binding == "UNBOUND"


def test_expired_deadline_does_not_capture_or_recheck(runtime: ExecutionStoreRuntime) -> None:
    reader = subject.OllamaCurrentSettingsCapture(runtime, valid_bootstrap())
    with pytest.raises(
        subject.OllamaCurrentSettingsHeldError, match="OLLAMA_SETTINGS_DEADLINE_ENDED"
    ):
        reader.capture_data(deadline_ns=runtime.clock.monotonic_ns())
    assert reader.binding == "UNBOUND"


def test_concurrent_capture_keeps_one_original_startup_job_without_an_extra_queue(
    runtime: ExecutionStoreRuntime,
) -> None:
    _seed(runtime)
    reader = subject.OllamaCurrentSettingsCapture(runtime, valid_bootstrap())
    owner = runtime.core_writer
    with HeldWriter(owner) as held:
        background = Background(
            lambda: reader.capture_data(deadline_ns=_deadline(runtime)),
            "one-current-settings-capture",
        )
        try:
            wait_until(lambda: queued_jobs(owner) == 2)
            with pytest.raises(
                subject.OllamaCurrentSettingsHeldError, match="OLLAMA_SETTINGS_CAPTURE_IN_PROGRESS"
            ):
                reader.capture_data(deadline_ns=_deadline(runtime))
            assert queued_jobs(owner) == 2
        finally:
            held.release.set()
        data = background.result()
    assert data.policy_fields_data() == _FIELDS
    assert reader.read_data(deadline_ns=_deadline(runtime)) is data
    assert reader.binding == "UNBOUND"


def test_actual_store_close_invalidates_the_borrowed_capture(
    runtime: ExecutionStoreRuntime,
) -> None:
    _seed(runtime)
    reader = subject.OllamaCurrentSettingsCapture(runtime, valid_bootstrap())
    reader.capture_data(deadline_ns=_deadline(runtime))
    runtime.close()
    with pytest.raises(
        subject.OllamaCurrentSettingsHeldError, match="OLLAMA_SETTINGS_RECHECK_UNAVAILABLE"
    ):
        reader.read_data(deadline_ns=_deadline(runtime))


def test_projection_is_detached_five_field_data_and_still_not_a_registration(
    runtime: ExecutionStoreRuntime,
) -> None:
    _seed(runtime)
    reader = subject.OllamaCurrentSettingsCapture(runtime, valid_bootstrap())
    data = reader.capture_data(deadline_ns=_deadline(runtime))
    detached = data.policy_fields_data()
    detached["num_thread"] = 8
    assert reader.read_data(deadline_ns=_deadline(runtime)).policy_fields_data() == _FIELDS
    assert reader.binding == "UNBOUND"


def test_actual_change_during_startup_capture_cannot_publish_a_mixed_generation(
    runtime: ExecutionStoreRuntime, monkeypatch: pytest.MonkeyPatch
) -> None:
    _seed(runtime)
    original = runtime.configuration_generation
    calls = 0
    document = row(OLLAMA_KEYS[0], "5", version=2)

    def changed(writer: WriterConnection) -> ConfigurationGeneration:
        nonlocal calls
        calls += 1
        if calls == 2:
            _seed_data(writer, document, runtime.clock)
        return original(writer)

    monkeypatch.setattr(runtime, "configuration_generation", changed)
    reader = subject.OllamaCurrentSettingsCapture(runtime, valid_bootstrap())
    with pytest.raises(
        subject.OllamaCurrentSettingsHeldError, match="OLLAMA_SETTINGS_GENERATION_CHANGED"
    ):
        reader.capture_data(deadline_ns=_deadline(runtime))
    assert calls == 2
    with pytest.raises(
        subject.OllamaCurrentSettingsHeldError, match="OLLAMA_SETTINGS_NOT_CAPTURED"
    ):
        reader.read_data(deadline_ns=_deadline(runtime))


def test_actual_store_close_after_observation_is_rechecked_before_returning_data(
    runtime: ExecutionStoreRuntime, monkeypatch: pytest.MonkeyPatch
) -> None:
    _seed(runtime)
    reader = subject.OllamaCurrentSettingsCapture(runtime, valid_bootstrap())
    reader.capture_data(deadline_ns=_deadline(runtime))
    original = runtime.observe_configuration

    def closed(
        baseline: ConfigurationGeneration, *, deadline_ns: int
    ) -> ConfigurationGeneration | None:
        actual = original(baseline, deadline_ns=deadline_ns)
        assert actual == baseline
        runtime.close()
        return actual

    monkeypatch.setattr(runtime, "observe_configuration", closed)
    with pytest.raises(
        subject.OllamaCurrentSettingsHeldError, match="OLLAMA_SETTINGS_NATIVE_OWNER_CHANGED"
    ):
        reader.read_data(deadline_ns=_deadline(runtime))
