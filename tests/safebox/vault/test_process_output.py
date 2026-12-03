"""Synthetic SafeBox stdio/hook ownership, not native identity or full sink closure."""

from __future__ import annotations

import io
import logging
import sys
import threading
from types import SimpleNamespace
from typing import TYPE_CHECKING, cast

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from trader_safebox.vault.process_output import (
    OUTPUT_FAILED_LINE,
    WITHHELD_LINE,
    ProcessOutput,
    install_process_output,
)
from trader_safebox.vault.scrub import EmitterOutputError
from trader_safebox.vault.vaultkey import VaultKey

if TYPE_CHECKING:
    from collections.abc import Callable

_WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
_VALUE = "synthetic-process-secret"
pytestmark = pytest.mark.usefixtures("process_output_state")


@pytest.fixture
def process_output_state(monkeypatch: pytest.MonkeyPatch) -> None:
    """Only opted-in tests restore exact process globals after their workers retire."""
    monkeypatch.setattr(logging.getLogger(), "handlers", [])
    monkeypatch.setattr(logging, "lastResort", logging.lastResort)
    for name in ("stdout", "stderr", "excepthook", "unraisablehook"):
        monkeypatch.setattr(sys, name, getattr(sys, name))
    monkeypatch.setattr(threading, "excepthook", threading.excepthook)


class Stream(io.StringIO):
    def __init__(self) -> None:
        super().__init__()
        self.writes: list[str] = []
        self.flushes = 0

    def write(self, text: str) -> int:
        self.writes.append(text)
        return super().write(text)

    def flush(self) -> None:
        self.flushes += 1
        super().flush()


def installed() -> tuple[ProcessOutput, Stream, Stream]:
    stdout, stderr = Stream(), Stream()
    owner = install_process_output(stdout, stderr)
    owner.masker.add(_VALUE)
    return owner, stdout, stderr


def test_one_original_masker_binds_actual_stdout_stderr_and_repeated_install() -> None:
    owner, out, err = installed()
    assert install_process_output(sys.stdout, sys.stderr) is owner
    assert install_process_output(out, err) is owner
    assert len(logging.getLogger().handlers) == 1
    assert logging.lastResort is logging.getLogger().handlers[0]
    assert sys.excepthook == owner.exception
    assert threading.excepthook == owner.thread_exception
    assert sys.unraisablehook == owner.unraisable
    assert sys.stdout.write(_VALUE) == len(_VALUE)
    sys.stdout.flush()
    assert sys.stderr.write(_VALUE + "\n") == len(_VALUE) + 1
    sys.stderr.flush()
    assert out.writes == ["***"]
    assert err.writes == ["***\n"]
    assert out.flushes == err.flushes == 1
    owner.check()
    with pytest.raises(ValueError, match="SBOX_OUTPUT_ALREADY_INSTALLED"):
        install_process_output(Stream(), err)
    assert install_process_output(out, err) is owner


def test_original_vault_registration_covers_raw_and_native_tvk1_renderings() -> None:
    owner, out, err = installed()
    key = VaultKey(b"\xff" * 32)
    try:
        key.register_with(owner.masker)
        canonical = key.render_text()  # Synthetic test-owned key; actual export parser/format.
        for text in (canonical, repr(b"\xff" * 32)[2:-1], (b"\xff" * 32).hex()):
            owner.stdout.line(text)
            owner.stderr.line(text)
        assert out.getvalue() == err.getvalue() == "***\n" * 3
    finally:
        key.wipe()
    assert key.is_wiped
    # Existing immutable registration still protects eventual exception reports.
    assert owner.masker.mask(canonical) == "***"


class Holder:
    def __repr__(self) -> str:
        return f"Holder({_VALUE})"


def log_record() -> None:
    logging.getLogger("sbox-output-test").error("value %r", Holder())


def exception_record() -> None:
    error = RuntimeError(Holder())
    sys.excepthook(type(error), error, None)


def thread_record() -> None:
    error = RuntimeError(Holder())
    threading.excepthook(threading.ExceptHookArgs((RuntimeError, error, None, None)))


def unraisable_record() -> None:
    args = SimpleNamespace(
        err_msg=None,
        object=Holder(),
        exc_type=RuntimeError,
        exc_value=RuntimeError(Holder()),
        exc_traceback=None,
    )
    sys.unraisablehook(cast("sys.UnraisableHookArgs", args))


@pytest.mark.parametrize("emit", [log_record, exception_record, thread_record, unraisable_record])
def test_default_python_records_are_complete_before_original_masking(
    emit: Callable[[], None],
) -> None:
    owner, _out, err = installed()
    emit()
    assert _VALUE not in err.getvalue()
    assert "Holder(***)" in err.getvalue()
    assert len(err.writes) == 1
    owner.check()


def test_bad_repr_becomes_fixed_record_without_original_arguments() -> None:
    owner, _out, err = installed()

    class Broken:
        def __repr__(self) -> str:
            raise RuntimeError(_VALUE)

    logging.getLogger("sbox-output-test").error("value %r", Broken())
    assert err.writes == [WITHHELD_LINE]
    owner.check()


class FailsOnce(Stream):
    def __init__(self, operation: str) -> None:
        super().__init__()
        self.operation = operation
        self.failed = False

    def write(self, text: str) -> int:
        if not self.failed and self.operation in {"write", "short_write"}:
            self.failed = True
            if self.operation == "write":
                raise OSError(_VALUE)
            return len(text) - 1
        return super().write(text)

    def flush(self) -> None:
        if not self.failed and self.operation == "flush":
            self.failed = True
            raise OSError(_VALUE)
        super().flush()


@pytest.mark.parametrize("operation", ["write", "short_write", "flush"])
@pytest.mark.parametrize("emit", [exception_record, thread_record, unraisable_record])
def test_hook_failure_uses_only_fixed_captured_stderr_fallback(
    operation: str, emit: Callable[[], None]
) -> None:
    out, err = Stream(), FailsOnce(operation)
    owner = install_process_output(out, err)
    owner.masker.add(_VALUE)
    emit()  # Never raises into Python's raw original-exception fallback.
    assert owner.output_failed
    assert err.writes[-1] == OUTPUT_FAILED_LINE
    assert _VALUE not in err.getvalue()
    with pytest.raises(EmitterOutputError, match=r"^SBOX_OUTPUT_FAILED$"):
        owner.check()


def test_failing_and_reentrant_fallback_never_exposes_original_exception() -> None:
    class Broken(Stream):
        owner: ProcessOutput | None = None
        attempts = 0

        def write(self, _text: str) -> int:
            self.attempts += 1
            assert self.owner is not None
            self.owner.exception(RuntimeError, RuntimeError(_VALUE), None)
            raise OSError(_VALUE)

    out, err = Stream(), Broken()
    owner = install_process_output(out, err)
    err.owner = owner
    owner.masker.add(_VALUE)
    owner.exception(RuntimeError, RuntimeError(Holder()), None)
    assert err.attempts == 3
    assert owner.output_failed
    assert err.getvalue() == ""
    with pytest.raises(EmitterOutputError):
        owner.check()


def test_stream_callback_can_log_on_another_thread_without_lock_inversion() -> None:
    workers: list[threading.Thread] = []
    worker_failures: list[BaseException] = []
    finished = threading.Event()

    def worker() -> None:
        try:
            log_record()
        except BaseException as error:  # noqa: BLE001 -- Real test worker errors remain observable.
            worker_failures.append(error)
        finally:
            finished.set()

    class Callback(Stream):
        started = False

        def write(self, text: str) -> int:
            if not self.started:
                self.started = True
                thread = threading.Thread(target=worker, name="sbox-output-callback")
                workers.append(thread)
                thread.start()
                assert finished.wait(_WAIT_S), "stream callback logger blocked on an output lock"
            return super().write(text)

    out, err = Stream(), Callback()
    owner = install_process_output(out, err)
    owner.masker.add(_VALUE)
    try:
        log_record()
    finally:
        for thread in workers:
            thread.join(_WAIT_S)
    assert workers
    assert all(not thread.is_alive() for thread in workers)
    assert worker_failures == []
    assert len(err.writes) == 2
    assert _VALUE not in err.getvalue()
    owner.check()


def test_per_write_masking_does_not_claim_split_stream_or_raw_fd_coverage() -> None:
    owner, out, _err = installed()
    first, second = _VALUE[:8], _VALUE[8:]
    sys.stdout.write(first)
    sys.stdout.write(second)
    assert out.getvalue() == _VALUE
    assert owner.masker.mask(_VALUE) == "***"
    assert not owner.output_failed
