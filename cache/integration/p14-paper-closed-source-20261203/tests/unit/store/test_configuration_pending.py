"""Original Core FULL configuration reads; fixture DATA confers no HUMAN authority."""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.config.support import GOVERNOR, row
from tests.unit.learn.runtime.test_gate_runtime import owner
from tests.unit.store.test_native_configuration import _seed_data
from trader.config.errors import ConfigError, IssueKind
from trader.config.keys import (
    EXEC_GATE_READ_TIMEOUT_MS,
    SEC_KEYCHECK_INTERVAL_MIN,
    UNIVERSE_ACTIVE_SET,
)
from trader.config.vocab import KeyClass
from trader.store import core_database_settings
from trader.store.audit_db import AuditContext, AuditLog
from trader.store.connection import WriterConnection
from trader.store.errors import StatementRefusedError
from trader.store.repos import configuration as configuration_module
from trader.store.repos.configuration import (
    ConfigurationUnavailableError,
    NativeConfigurationRepository,
)
from trader.store.writer_thread import WriterThread
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import ManualClock

if TYPE_CHECKING:
    from pathlib import Path

    from trader.config.rows import ConfigRow
    from trader.store.connection import Params, Row
    from trader.store.repos.configuration import SelectedConfigurationValue

__all__ = ["owner"]

_WAIT_NS = FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
_NAMES = (SEC_KEYCHECK_INTERVAL_MIN.name, EXEC_GATE_READ_TIMEOUT_MS.name)
_METADATA = "SELECT version,audit_seq,typeof(value_json)"
_PHYSICAL_READ = (
    "WITH RECURSIVE original_selected_configuration(n) AS "
    "(VALUES(1) UNION ALL SELECT n+1 FROM original_selected_configuration WHERE n<1000000) "
    "SELECT sum(n) FROM original_selected_configuration"
)


@dataclass(frozen=True, slots=True)
class _Limits:
    names: int = 8
    value: int = 64 * 1024
    document: int = 1024 * 1024
    total: int = 4 * 1024 * 1024
    audit_rows: int = 1000
    audit_bytes: int = 16 * 1024 * 1024


_LIMITS = _Limits()


def _clock(current: WriterThread) -> ManualClock:
    result = current.clock
    assert isinstance(result, ManualClock)
    return result


def _horizon(current: WriterThread) -> int:
    return current.clock.monotonic_ns() + _WAIT_NS


def _pending(
    repository: NativeConfigurationRepository,
    writer: WriterConnection,
    *,
    names: tuple[str, ...],
    deadline_ns: int,
    limits: _Limits = _LIMITS,
) -> tuple[SelectedConfigurationValue, ...]:
    return repository.selected_pending(
        writer,
        names=names,
        deadline_ns=deadline_ns,
        max_names=limits.names,
        max_value_bytes=limits.value,
        max_document_bytes=limits.document,
        max_total_bytes=limits.total,
        max_audit_rows=limits.audit_rows,
        max_audit_bytes=limits.audit_bytes,
    )


def _read(
    current: WriterThread,
    *,
    names: tuple[str, ...] = _NAMES,
    limits: _Limits = _LIMITS,
    deadline_ns: int | None = None,
) -> tuple[SelectedConfigurationValue, ...]:
    repository = NativeConfigurationRepository(current)
    original_horizon = _horizon(current) if deadline_ns is None else deadline_ns

    def operation(writer: WriterConnection) -> tuple[SelectedConfigurationValue, ...]:
        with writer.transaction():
            return _pending(
                repository, writer, names=names, deadline_ns=original_horizon, limits=limits
            )

    return current.call(operation, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)


def _publish(current: WriterThread, document: ConfigRow) -> None:
    current.call(
        lambda writer: _seed_data(writer, document, current.clock),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )


def _contents(current: WriterThread) -> tuple[tuple[Row, ...], ...]:
    return current.call(
        lambda writer: (
            tuple(writer.query("SELECT * FROM config ORDER BY key,version")),
            tuple(writer.query("SELECT * FROM audit_log ORDER BY seq")),
            tuple(writer.query("SELECT * FROM event_outbox ORDER BY seq")),
        ),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )


def _restored(current: WriterThread) -> None:
    def inspect(writer: WriterConnection) -> None:
        assert not writer.transaction_active
        assert writer._active_read_budget() is None
        assert writer.audit_observer_owned
        assert writer.query("SELECT 1") == [(1,)]
        with writer.transaction():
            assert writer.query("SELECT 1") == [(1,)]

    current.call(inspect, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)


def test_actual_registry_defaults_preserve_input_order_without_original_user_rows(
    owner: WriterThread,
) -> None:
    before = _contents(owner)
    selected = _read(owner)
    assert tuple(item.key for item in selected) == (
        "sec.keycheck.interval_min",
        "exec.gate.read_timeout_ms",
    )
    assert tuple(item.value_json for item in selected) == (b"60", b"6000")
    assert all(item.key_class is KeyClass.H for item in selected)
    assert all(item.type_name == "int" for item in selected)
    assert all(item.version == 0 for item in selected)
    assert all(item.original_row_json is None and item.audit is None for item in selected)
    assert tuple(item.source_bytes for item in selected) == (2, 4)
    assert _contents(owner) == before
    _restored(owner)


def test_original_latest_row_and_specific_audit_survive_unrelated_commit_and_reopen(
    owner: WriterThread, tmp_path: Path
) -> None:
    first = row(EXEC_GATE_READ_TIMEOUT_MS, "5000", rationale="original fixture data")
    latest = row(
        EXEC_GATE_READ_TIMEOUT_MS,
        "7000",
        version=2,
        rationale="second original fixture data",
        evidence_refs=("fixture:original-selected-row",),
    )
    _publish(owner, first)
    _publish(owner, latest)
    (selected,) = _read(owner, names=(EXEC_GATE_READ_TIMEOUT_MS.name,))
    assert selected.version == 2
    assert selected.value_json == b"7000"
    assert selected.original_row_json == canonical_bytes(latest.model_dump(mode="json"))
    assert selected.audit is not None
    audit = selected.audit
    specific = owner.call(
        lambda writer: writer.query(
            "SELECT database_name,seq,row_hash,ts_utc_ns,payload_hash FROM audit_log WHERE seq=?",
            (audit.sequence,),
        ),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )
    assert specific == [
        (
            selected.audit.database_name,
            selected.audit.sequence,
            selected.audit.row_hash,
            selected.audit.utc_ns,
            selected.audit.payload_sha256,
        )
    ]
    clock = _clock(owner)
    clock.step_utc_ns(-1)
    owner.call(
        lambda writer: AuditLog(writer, clock).append(
            "CONTROLLED_UNRELATED_CONFIG_READ",
            {"component": "unit"},
            AuditContext("SYSTEM", "unit"),
        ),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )
    before = _contents(owner)
    assert _read(owner, names=(EXEC_GATE_READ_TIMEOUT_MS.name,)) == (selected,)
    assert _contents(owner) == before
    owner.close()
    reopened = WriterThread(core_database_settings(tmp_path / "data"), clock)
    try:
        assert _read(reopened, names=(EXEC_GATE_READ_TIMEOUT_MS.name,)) == (selected,)
        _restored(reopened)
    finally:
        reopened.close()


@pytest.mark.parametrize(
    ("name", "kind"),
    [
        ("unit.unknown-selected-key", IssueKind.UNKNOWN_KEY),
        (UNIVERSE_ACTIVE_SET.name, IssueKind.MISSING_REQUIRED),
    ],
)
def test_native_unknown_or_actually_unset_key_has_no_substitute_value(
    owner: WriterThread, name: str, kind: IssueKind
) -> None:
    before = _contents(owner)
    with pytest.raises(ConfigError) as caught:
        _read(owner, names=(name,))
    assert caught.value.kinds == {kind}
    assert _contents(owner) == before
    _restored(owner)


@pytest.mark.parametrize("failure", ["ai-row", "string-value"])
def test_original_settings_row_policy_and_strict_codec_are_reused(
    owner: WriterThread, failure: str
) -> None:
    document = (
        row(EXEC_GATE_READ_TIMEOUT_MS, "5000", actor=GOVERNOR)
        if failure == "ai-row"
        else row(EXEC_GATE_READ_TIMEOUT_MS, '"5000"')
    )
    _publish(owner, document)
    before = _contents(owner)
    with pytest.raises(ConfigError) as caught:
        _read(owner, names=(EXEC_GATE_READ_TIMEOUT_MS.name,))
    assert (
        IssueKind.CLASS_VIOLATION in caught.value.kinds
        if failure == "ai-row"
        else IssueKind.WRONG_TYPE in caught.value.kinds
    )
    assert _contents(owner) == before
    _restored(owner)


def test_caller_full_and_actual_owner_are_required_without_creating_another_transaction(
    owner: WriterThread, tmp_path: Path
) -> None:
    repository = NativeConfigurationRepository(owner)
    before = _contents(owner)
    with pytest.raises(ConfigurationUnavailableError, match="CALLER_FULL_REQUIRED"):
        owner.call(
            lambda writer: _pending(repository, writer, names=_NAMES, deadline_ns=_horizon(owner)),
            wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        )
    foreign_dir = tmp_path / "foreign"
    foreign_dir.mkdir()
    foreign = WriterThread(core_database_settings(foreign_dir), owner.clock)
    try:

        def donated(writer: WriterConnection) -> None:
            with writer.transaction():
                _pending(repository, writer, names=_NAMES, deadline_ns=_horizon(owner))

        with pytest.raises(ConfigurationUnavailableError, match="OWNED_WRITER_REQUIRED"):
            foreign.call(donated, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        _restored(foreign)
    finally:
        foreign.close()
    assert _contents(owner) == before
    _restored(owner)


@pytest.mark.parametrize("resource", ["value", "total", "names"])
def test_explicit_default_allocations_refuse_without_partial_result_or_write(
    owner: WriterThread, resource: str
) -> None:
    limits = (
        replace(_LIMITS, value=3)
        if resource == "value"
        else replace(_LIMITS, total=5)
        if resource == "total"
        else replace(_LIMITS, names=1)
    )
    before = _contents(owner)
    with pytest.raises(ConfigurationUnavailableError):
        _read(owner, limits=limits)
    assert _contents(owner) == before
    assert tuple(item.value_json for item in _read(owner)) == (b"60", b"6000")


@pytest.mark.parametrize("resource", ["value", "document", "total"])
def test_selected_row_preflight_precedes_original_document_decode(
    owner: WriterThread, monkeypatch: pytest.MonkeyPatch, resource: str
) -> None:
    _publish(owner, row(EXEC_GATE_READ_TIMEOUT_MS, "5000"))
    (original,) = _read(owner, names=(EXEC_GATE_READ_TIMEOUT_MS.name,))
    assert original.audit is not None
    audit = original.audit
    (size_row,) = owner.call(
        lambda writer: writer.query(
            "SELECT length(CAST(payload_json AS BLOB)) FROM audit_log WHERE seq=?",
            (audit.sequence,),
        ),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )
    payload_size = size_row[0]
    assert type(payload_size) is int
    assert payload_size > 65
    limits = (
        replace(_LIMITS, value=3)
        if resource == "value"
        else replace(_LIMITS, document=payload_size - 1)
        if resource == "document"
        else replace(_LIMITS, total=1)
    )
    before = _contents(owner)
    decoded: list[str] = []
    original_decoder = configuration_module._original_row

    def decode(
        writer: WriterConnection, key: str, version: int, sequence: int, clock: ManualClock
    ) -> bytes:
        decoded.append(key)
        return original_decoder(writer, key, version, sequence, clock)

    with monkeypatch.context() as patch:
        patch.setattr(configuration_module, "_original_row", decode)
        with pytest.raises(ConfigurationUnavailableError):
            _read(owner, names=(EXEC_GATE_READ_TIMEOUT_MS.name,), limits=limits)
    assert decoded == []
    assert _contents(owner) == before
    assert _read(owner, names=(EXEC_GATE_READ_TIMEOUT_MS.name,)) == (original,)


@pytest.mark.parametrize("resource", ["audit_rows", "audit_bytes"])
def test_whole_audit_fallback_preflight_precedes_audit_body_fetch(
    owner: WriterThread, monkeypatch: pytest.MonkeyPatch, resource: str
) -> None:
    _publish(owner, row(EXEC_GATE_READ_TIMEOUT_MS, "5000"))
    owner.call(
        lambda writer: AuditLog(writer, owner.clock).append(
            "CONTROLLED_UNRELATED_CONFIG_PREFLIGHT",
            {"component": "unit"},
            AuditContext("SYSTEM", "unit"),
        ),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )
    (measured,) = owner.call(
        lambda writer: writer.query(
            "SELECT COUNT(*),SUM(length(CAST(payload_json AS BLOB))) FROM audit_log"
        ),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )
    count, payload_bytes = measured
    assert type(count) is int
    assert count > 1
    assert type(payload_bytes) is int
    assert payload_bytes > 1
    limits = (
        replace(_LIMITS, audit_rows=count - 1)
        if resource == "audit_rows"
        else replace(_LIMITS, audit_bytes=payload_bytes - 1)
    )
    before = _contents(owner)
    original_query = WriterConnection.query
    fetched: list[str] = []

    def query(writer: WriterConnection, sql: str, params: Params = ()) -> list[Row]:
        if "FROM audit_log WHERE seq>?" in sql:
            fetched.append(sql)
        return original_query(writer, sql, params)

    with monkeypatch.context() as patch:
        patch.setattr(WriterConnection, "query", query)
        with pytest.raises(ConfigurationUnavailableError, match="AUDIT_ALLOCATION_LIMIT"):
            _read(owner, names=(EXEC_GATE_READ_TIMEOUT_MS.name,), limits=limits)
    assert fetched == []
    assert _contents(owner) == before
    _restored(owner)


@dataclass(slots=True)
class _Progress:
    active: bool = False
    checks: int = 0
    completed: bool = False
    failure: BaseException | None = None


def _physical_query(patch: pytest.MonkeyPatch, clock: ManualClock, horizon: int) -> _Progress:
    state = _Progress()
    original_query = WriterConnection.query
    original_mono = clock.monotonic_ns

    def query(writer: WriterConnection, sql: str, params: Params = ()) -> list[Row]:
        if sql.startswith(_METADATA):
            state.active = True
            try:
                original_query(writer, _PHYSICAL_READ)
                state.completed = True
                if original_mono() < horizon:
                    clock.advance_ns(horizon - original_mono())
            except BaseException as error:
                state.failure = error
                raise
            finally:
                state.active = False
        return original_query(writer, sql, params)

    patch.setattr(WriterConnection, "query", query)
    return state


def test_original_deadline_interrupts_actual_sql_before_selected_row_materialization(
    owner: WriterThread, monkeypatch: pytest.MonkeyPatch
) -> None:
    _publish(owner, row(EXEC_GATE_READ_TIMEOUT_MS, "5000"))
    before = _contents(owner)
    clock = _clock(owner)
    horizon = _horizon(owner)
    original_mono = clock.monotonic_ns
    with monkeypatch.context() as patch:
        state = _physical_query(patch, clock, horizon)

        def at_progress() -> int:
            if state.active:
                state.checks += 1
                if state.checks == 2:
                    clock.advance_ns(horizon - original_mono())
            return original_mono()

        patch.setattr(clock, "monotonic_ns", at_progress)
        with pytest.raises(TimeoutError, match="CONFIGURATION_SELECTED_DEADLINE_ENDED") as caught:
            _read(owner, names=(EXEC_GATE_READ_TIMEOUT_MS.name,), deadline_ns=horizon)
        assert caught.value is state.failure
    assert state.checks == 2
    assert not state.completed
    assert clock.monotonic_ns() == horizon
    assert _contents(owner) == before
    _restored(owner)


@pytest.mark.parametrize("order", ["child-earlier", "parent-earlier", "tie"])
def test_same_full_parent_read_lease_keeps_its_token_permissions_and_original_error(  # noqa: PLR0915 -- Same physical FULL/lease lifecycle is the causal subject.
    owner: WriterThread, monkeypatch: pytest.MonkeyPatch, order: str
) -> None:
    before = _contents(owner)
    repository = NativeConfigurationRepository(owner)
    clock = _clock(owner)
    start = clock.monotonic_ns()
    first, last = start + _WAIT_NS // 2, start + _WAIT_NS
    parent_h = last if order == "child-earlier" else first
    child_h = last if order == "parent-earlier" else first
    expires_at = min(parent_h, child_h)
    original_mono = clock.monotonic_ns
    parent_error = TimeoutError("original selected configuration parent expired")
    calls = 0
    with monkeypatch.context() as patch:
        state = _physical_query(patch, clock, expires_at)

        def parent_check() -> None:
            nonlocal calls
            calls += 1
            if state.active:
                state.checks += 1
                if state.checks == 2:
                    clock.advance_ns(expires_at - original_mono())
            if original_mono() >= parent_h:
                raise parent_error

        def read(writer: WriterConnection) -> None:
            with writer.transaction():
                outer_error = None
                try:
                    with writer.read_budget(parent_check):
                        token = writer._active_read_budget()
                        assert token is not None
                        initial = calls
                        with pytest.raises(TimeoutError) as caught:
                            _pending(repository, writer, names=_NAMES, deadline_ns=child_h)
                        assert caught.value is state.failure
                        assert calls > initial
                        assert writer._active_read_budget() is token
                        assert writer.transaction_active
                        if order == "child-earlier":
                            assert str(caught.value) == "CONFIGURATION_SELECTED_DEADLINE_ENDED"
                            assert original_mono() < parent_h
                            writer.check_read_budget()
                            assert writer.query("SELECT 1") == [(1,)]
                            with pytest.raises(StatementRefusedError):
                                writer.execute("DELETE FROM config WHERE 0")
                        else:
                            assert caught.value is parent_error
                            prior = calls
                            with pytest.raises(TimeoutError) as sticky:
                                writer.query("SELECT 1")
                            assert sticky.value is parent_error
                            assert calls == prior
                except TimeoutError as error:
                    outer_error = error
                assert outer_error is (None if order == "child-earlier" else parent_error)
                assert writer._active_read_budget() is None
                assert writer.query("SELECT 1") == [(1,)]

        owner.call(read, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    assert state.checks == 2
    assert not state.completed
    assert clock.monotonic_ns() == expires_at
    assert _contents(owner) == before
    _restored(owner)
