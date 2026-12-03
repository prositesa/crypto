"""Actual keyless NativeVault custody binds both sinks, using only an owned empty vault.

The public production path is redirected before its first call. No descriptor,
master key, protected file or user's vault is opened. The only registered value
is a short synthetic canary added to the actual created ProductionVault.masker.
"""

import io
import json
import logging
import os
import sys
from pathlib import Path

import pytest

from tests.security.log_support import isolated_core_log_sinks
from trader.admin.vault import production
from trader.admin.vault.filevault import VaultState
from trader.admin.vault.scrub import Masker
from trader.obs.log_sink import (
    OUTPUT_FAILED_LINE,
    LogSinkOutputError,
    installed_core_log_sinks,
)
from trader.sys.service.app import JsonLog, KeyDescriptor, NativeVault
from trader_domain.clock import Clock, ManualClock

_SHORT = "hunter2-xy"  # Synthetic, short enough to require the registered-value mask.


@pytest.fixture
def vault_directory(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    target = tmp_path / "empty-synthetic-vault"
    target.mkdir(mode=0o700)
    assert target.stat().st_uid == os.geteuid()
    assert tuple(target.iterdir()) == ()
    # This MUST precede every NativeVault.state/production_vault call below.
    monkeypatch.setattr(production, "VAULT_DIRECTORY", str(target))
    return target


class _SyntheticRepr:
    def __repr__(self) -> str:
        return f"SyntheticValue({_SHORT})"


def test_actual_keyless_native_custody_binds_stdout_stderr_and_unbinds_on_close(
    vault_directory: Path,
) -> None:
    stdout, stderr = io.StringIO(), io.StringIO()
    log = JsonLog(stdout)
    native = NativeVault(ManualClock(1), KeyDescriptor(None), log)
    with isolated_core_log_sinks(stderr) as sinks:
        try:
            assert native.state() == VaultState.ABSENT.value
            actual = native._production
            assert type(actual) is production.ProductionVault
            assert actual.directory == str(vault_directory)
            assert actual.file_keys.current is None
            assert actual.file_keys.next is None
            actual.masker.add(_SHORT)
            # The callback was bound by NativeVault.state, before this value was registered.
            log.emit("custody", value=_SHORT)
            sys.excepthook(RuntimeError, RuntimeError(_SyntheticRepr()), None)
            assert json.loads(stdout.getvalue())["value"] == "***"
            assert "SyntheticValue(***)" in stderr.getvalue()
            assert _SHORT not in stdout.getvalue()
            assert _SHORT not in stderr.getvalue()
            native.close()
            stdout.seek(0)
            stdout.truncate()
            stderr.seek(0)
            stderr.truncate()
            log.emit("after_close", value=_SHORT)
            sys.excepthook(RuntimeError, RuntimeError(_SyntheticRepr()), None)
            assert json.loads(stdout.getvalue())["value"] == _SHORT
            assert _SHORT in stderr.getvalue()
            assert not sinks.writer.output_failed
            assert tuple(vault_directory.iterdir()) == ()
        finally:
            native.close()


def test_missing_diagnostic_installation_preserves_the_previous_json_mask() -> None:
    stdout = io.StringIO()
    log = JsonLog(stdout)
    original = Masker()
    original.add(_SHORT)
    with isolated_core_log_sinks(io.StringIO()):
        log.bind_masker(original.mask)
    assert installed_core_log_sinks() is None
    replacement = Masker()
    with pytest.raises(RuntimeError, match=r"^CORE_LOG_SINKS_NOT_INSTALLED$"):
        log.bind_masker(replacement.mask)
    log.emit("unchanged", value=_SHORT)
    assert json.loads(stdout.getvalue())["value"] == "***"


def test_missing_installation_retries_binding_on_the_same_cached_keyless_owner(
    vault_directory: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    original_factory, original_take = production.production_vault, KeyDescriptor.take
    created: list[production.ProductionVault] = []
    consumed: list[int | None] = []

    def observed_factory(clock: Clock, *, key_fd: int | None = None) -> production.ProductionVault:
        assert key_fd is None
        actual = original_factory(clock, key_fd=key_fd)
        created.append(actual)
        return actual

    def observed_take(descriptor: KeyDescriptor) -> int | None:
        actual = original_take(descriptor)
        consumed.append(actual)
        return actual

    monkeypatch.setattr(production, "production_vault", observed_factory)
    monkeypatch.setattr(KeyDescriptor, "take", observed_take)
    stdout, stderr = io.StringIO(), io.StringIO()
    log = JsonLog(stdout)
    native = NativeVault(ManualClock(1), KeyDescriptor(None), log)
    assert installed_core_log_sinks() is None
    try:
        for _ in range(2):
            with pytest.raises(RuntimeError, match=r"^CORE_LOG_SINKS_NOT_INSTALLED$"):
                native.state()
            assert len(created) == 1
            assert native._production is created[0]
            assert consumed == [None]
        cached = created[0]
        cached.masker.add(_SHORT)
        with isolated_core_log_sinks(stderr):
            for _ in range(2):
                assert native.state() == VaultState.ABSENT.value
                assert native._production is cached
                assert len(created) == 1
                assert consumed == [None]
            log.emit("recovered_binding", value=_SHORT)
            sys.excepthook(RuntimeError, RuntimeError(_SyntheticRepr()), None)
            assert json.loads(stdout.getvalue())["value"] == "***"
            assert _SHORT not in stderr.getvalue()
            native.close()
            assert native._production is None
            assert consumed == [None, None]
            stdout.seek(0)
            stdout.truncate()
            log.emit("after_close", value=_SHORT)
            assert json.loads(stdout.getvalue())["value"] == _SHORT
            assert tuple(vault_directory.iterdir()) == ()
    finally:
        # The keyless fixture owns no descriptors, and close still follows its actual binder.
        if installed_core_log_sinks() is None:
            with isolated_core_log_sinks(io.StringIO()):
                native.close()
        else:
            native.close()


def test_native_custody_keeps_diagnostic_output_failure_visible_without_secret_text(
    vault_directory: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    attempted: list[str] = []

    class Broken(io.StringIO):
        def write(self, text: str) -> int:
            attempted.append(text)
            raise OSError(_SHORT)

    stdout, fallback = io.StringIO(), io.StringIO()
    log = JsonLog(stdout)
    native = NativeVault(ManualClock(1), KeyDescriptor(None), log)
    monkeypatch.setattr(sys, "__stderr__", fallback)
    with isolated_core_log_sinks(Broken()) as sinks:
        try:
            assert native.state() == VaultState.ABSENT.value
            actual = native._production
            assert type(actual) is production.ProductionVault
            actual.masker.add(_SHORT)
            record = logging.LogRecord(
                "synthetic.custody", logging.ERROR, __file__, 1, "value %s", (_SHORT,), None
            )
            with pytest.raises(LogSinkOutputError, match=r"^CORE_LOG_OUTPUT_FAILED$") as failure:
                sinks.root_handler.handle(record)
            assert failure.value.__suppress_context__
            assert sinks.writer.output_failed
            assert all(_SHORT not in text for text in attempted)
            sys.excepthook(RuntimeError, RuntimeError(_SyntheticRepr()), None)
            assert fallback.getvalue() == OUTPUT_FAILED_LINE
            assert _SHORT not in fallback.getvalue()
            log.emit("still_masked", value=_SHORT)
            assert json.loads(stdout.getvalue())["value"] == "***"
            native.close()
            assert sinks.writer.output_failed
            assert tuple(vault_directory.iterdir()) == ()
        finally:
            native.close()
