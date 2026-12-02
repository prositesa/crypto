"""FN15 core logging sink: synthetic canaries through the real logging and hook paths.

Every canary is the synthetic text of tests/security/test_secret_sinks.py; no real secret.
Mutations: MS-01 (the scanner removed) and MS-03 (a repr leak).
"""

import asyncio
import io
import json
import logging
import os
import re
import sys
import threading
import types
from collections.abc import Callable, Iterator

import pytest

from tests.conftest import PROJECT_ROOT
from tests.security.test_secret_sinks import CANARIES
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.scaffold.test_hypothesis import run_bounded
from trader.admin.vault.scrub import Masker
from trader.obs import sink_scanner
from trader.obs.log_sink import (
    OUTPUT_FAILED_LINE,
    WITHHELD_LINE,
    CoreLogSinks,
    LogSinkOutputError,
    RedactingLogHandler,
    RedactingWriter,
    bind_core_log_mask,
    install_core_log_sinks,
    installed_core_log_sinks,
)
from trader.obs.sink_scanner import REDACTED

_CANARY_TEXTS = tuple(text for _, text in CANARIES)
_IDS = tuple(f"{index:02d}-{kind.value}" for index, (kind, _) in enumerate(CANARIES))
_LOGGER = "p18.log_sink.test"
_CHILD_TIMEOUT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
_SRC = str(PROJECT_ROOT / "src")
_MIN_FRAGMENT = 20
_SHORT = "hunter2-xy"  # 10 characters: not secret-shaped, found only by a registered-value mask.
_THREAD_WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000


def _fragments(canary: str) -> tuple[str, ...]:
    """The canary and each of its long unbroken pieces (a PEM body line, an encoded run)."""
    pieces = re.split(r"\\n|\s+", canary)
    long_pieces = [
        piece for piece in pieces if len(piece) >= _MIN_FRAGMENT and not piece.startswith("-----")
    ]
    return (canary, *long_pieces)


def _assert_redacted(canary: str, output: str) -> None:
    for fragment in _fragments(canary):
        assert fragment not in output
    assert REDACTED in output


class _Holder:
    """An object whose repr carries a secret (MS-03)."""

    def __init__(self, value: str) -> None:
        self._value = value

    def __repr__(self) -> str:
        return f"Holder(key={self._value!r})"


class _Stream(io.StringIO):
    """Records every ``write`` call."""

    def __init__(self) -> None:
        super().__init__()
        self.writes: list[str] = []

    def write(self, text: str) -> int:
        self.writes.append(text)
        return super().write(text)


@pytest.fixture
def stream() -> Iterator[_Stream]:
    """A fresh stream; root handlers, lastResort and the three hooks are restored exactly."""
    root = logging.getLogger()
    handlers = list(root.handlers)
    last_resort = logging.lastResort
    hooks = (sys.excepthook, threading.excepthook, sys.unraisablehook)
    assert installed_core_log_sinks() is None
    try:
        yield _Stream()
    finally:
        root.handlers[:] = handlers
        logging.lastResort = last_resort
        sys.excepthook, threading.excepthook, sys.unraisablehook = hooks


def _raise(error: Exception) -> None:
    raise error


def _log_message(canary: str) -> None:
    text = "value " + canary + " end"
    logging.getLogger(_LOGGER).warning(text)


def _log_args(canary: str) -> None:
    logging.getLogger(_LOGGER).error("value %s end", canary)


def _log_exception(canary: str) -> None:
    try:
        _raise(RuntimeError(canary))
    except RuntimeError:
        logging.getLogger(_LOGGER).exception("operation failed")


def _log_stack(canary: str) -> None:
    logger = logging.getLogger(_LOGGER)
    record = logger.makeRecord(
        _LOGGER,
        logging.WARNING,
        __file__,
        1,
        "with a stack",
        (),
        None,
        sinfo="Stack (most recent call last):\n  frame text " + canary,
    )
    logger.handle(record)


def _uncaught_repr(canary: str) -> None:
    try:
        _raise(ValueError(_Holder(canary)))
    except ValueError:
        kind, value, trace = sys.exc_info()
        assert kind is not None
        assert value is not None
        sys.excepthook(kind, value, trace)


def _thread_raise(canary: str) -> None:
    def boom() -> None:
        raise RuntimeError(canary)

    thread = threading.Thread(target=boom, name="p18-worker")
    thread.start()
    thread.join(_THREAD_WAIT_S)
    assert not thread.is_alive()


def _del_raise(canary: str) -> None:
    class Dying:
        def __del__(self) -> None:
            raise RuntimeError(canary)

    Dying()


def _asyncio_default_handler(canary: str) -> None:
    loop = asyncio.new_event_loop()
    try:
        loop.call_exception_handler(
            {"message": "callback failed", "exception": RuntimeError(canary)}
        )
    finally:
        loop.close()


_PATHS: dict[str, tuple[Callable[[str], None], str]] = {
    "message": (_log_message, "WARNING p18.log_sink.test: value "),
    "args": (_log_args, "ERROR p18.log_sink.test: value "),
    "exception": (_log_exception, "RuntimeError: "),
    "stack_info": (_log_stack, "Stack (most recent call last):"),
    "excepthook_repr": (_uncaught_repr, "ValueError: Holder(key="),
    "thread": (_thread_raise, "Exception in thread p18-worker:"),
    "unraisable": (_del_raise, "Exception ignored"),
    "asyncio": (_asyncio_default_handler, "ERROR asyncio: callback failed"),
}


@pytest.mark.parametrize("path", sorted(_PATHS))
@pytest.mark.parametrize("canary", _CANARY_TEXTS, ids=_IDS)
def test_every_canary_is_redacted_on_every_core_diagnostic_path(
    stream: _Stream, path: str, canary: str
) -> None:
    emit, marker = _PATHS[path]
    install_core_log_sinks(stream)
    emit(canary)
    output = stream.getvalue()
    assert marker in output
    _assert_redacted(canary, output)
    assert len(stream.writes) == 1
    assert output.endswith("\n")


@pytest.mark.parametrize("path", sorted(_PATHS))
@pytest.mark.parametrize("canary", _CANARY_TEXTS, ids=_IDS)
def test_ms01_without_the_scanner_the_canary_assertion_is_red(
    stream: _Stream, monkeypatch: pytest.MonkeyPatch, path: str, canary: str
) -> None:
    """MS-01 control: the same paths with ``redact_text`` replaced by the identity."""
    emit, marker = _PATHS[path]
    monkeypatch.setattr(sink_scanner, "redact_text", lambda text: text)
    install_core_log_sinks(stream)
    emit(canary)
    output = stream.getvalue()
    assert marker in output
    with pytest.raises(AssertionError):
        _assert_redacted(canary, output)


def test_safe_text_is_written_unchanged_and_below_warning_is_not_written(
    stream: _Stream,
) -> None:
    install_core_log_sinks(stream)
    logger = logging.getLogger(_LOGGER)
    level = logger.level
    logger.setLevel(logging.DEBUG)
    try:
        logger.info("not written")
        logger.warning("order %s refused: %s", "BTCUSDT", "RISK_LIMIT")
    finally:
        logger.setLevel(level)
    assert stream.writes == ["WARNING p18.log_sink.test: order BTCUSDT refused: RISK_LIMIT\n"]


def test_a_logger_without_any_handler_reaches_the_redacting_last_resort(
    stream: _Stream,
) -> None:
    sinks = install_core_log_sinks(stream)
    logging.getLogger().handlers[:] = []
    assert logging.lastResort is sinks.last_resort
    _log_args(_CANARY_TEXTS[0])
    _assert_redacted(_CANARY_TEXTS[0], stream.getvalue())
    assert len(stream.writes) == 1


def test_a_bound_mask_redacts_a_short_registered_value_only_while_bound(
    stream: _Stream,
) -> None:
    sinks = install_core_log_sinks(stream)
    masker = Masker()
    masker.add(_SHORT)
    logger = logging.getLogger(_LOGGER)
    logger.warning("label %s", _SHORT)
    sinks.bind_mask(masker.mask)
    logger.warning("label %s", _SHORT)
    _uncaught_repr(_SHORT)
    sinks.bind_mask(None)
    logger.warning("label %s", _SHORT)
    unbound, bound, hook, released = stream.writes
    assert unbound == released == f"WARNING p18.log_sink.test: label {_SHORT}\n"
    assert bound == f"WARNING p18.log_sink.test: label {REDACTED}\n"
    assert _SHORT not in hook
    assert f"Holder(key='{REDACTED}')" in hook


class _BadRepr:
    def __repr__(self) -> str:
        raise RuntimeError(_CANARY_TEXTS[0])


def _bad_arguments(sinks: CoreLogSinks) -> None:
    # Handed to the sink handler alone: pytest's own capture handler raises on such a record.
    arguments = ("text " + _CANARY_TEXTS[0],)
    record = logging.LogRecord(_LOGGER, logging.WARNING, __file__, 1, "%d items", arguments, None)
    with pytest.raises(TypeError):
        record.getMessage()
    sinks.root_handler.handle(record)


def _raising_mask(sinks: CoreLogSinks) -> None:
    def mask(text: str) -> str:
        raise RuntimeError(text)

    sinks.bind_mask(mask)
    _log_args(_CANARY_TEXTS[0])


def _non_text_mask(sinks: CoreLogSinks) -> None:
    sinks.writer._mask = lambda text: text.encode("utf-8")  # type: ignore[assignment,return-value]
    _log_args(_CANARY_TEXTS[0])


def _unraisable_bad_repr(sinks: CoreLogSinks) -> None:
    sinks.unraisablehook(
        types.SimpleNamespace(
            err_msg=None,
            object=_BadRepr(),
            exc_type=RuntimeError,
            exc_value=RuntimeError(_CANARY_TEXTS[0]),
            exc_traceback=None,
        )
    )


def _failing_scanner(sinks: CoreLogSinks) -> None:
    def refuse(text: str) -> str:
        raise RuntimeError(text)

    assert sinks.root_handler in logging.getLogger().handlers
    original = sink_scanner.redact_text
    sink_scanner.redact_text = refuse
    try:
        _log_args(_CANARY_TEXTS[0])
    finally:
        sink_scanner.redact_text = original


@pytest.mark.parametrize(
    "fail",
    [_bad_arguments, _raising_mask, _non_text_mask, _unraisable_bad_repr, _failing_scanner],
)
def test_a_record_that_cannot_be_rendered_becomes_one_fixed_line(
    stream: _Stream, fail: Callable[[CoreLogSinks], None]
) -> None:
    sinks = install_core_log_sinks(stream)
    fail(sinks)
    assert stream.writes == [WITHHELD_LINE]
    assert "%" not in WITHHELD_LINE


@pytest.mark.parametrize("failed_operation", ["write", "flush", "short_write"])
def test_a_broken_stream_raises_only_a_fixed_sanitized_error(failed_operation: str) -> None:
    class Broken(io.StringIO):
        def write(self, text: str) -> int:
            if failed_operation == "write":
                raise OSError(_CANARY_TEXTS[0])
            if failed_operation == "short_write":
                return len(text) - 1
            return super().write(text)

        def flush(self) -> None:
            if failed_operation == "flush":
                raise OSError(_CANARY_TEXTS[0])
            super().flush()

    writer = RedactingWriter(Broken())
    handler = RedactingLogHandler(writer)
    record = logging.LogRecord(_LOGGER, logging.ERROR, __file__, 1, "text", (), None)
    initially_failed = writer.output_failed
    assert not initially_failed
    with pytest.raises(LogSinkOutputError, match=r"^CORE_LOG_OUTPUT_FAILED$") as error:
        handler.handle(record)
    assert error.value.__suppress_context__
    assert writer.output_failed
    with pytest.raises(LogSinkOutputError, match=r"^CORE_LOG_OUTPUT_FAILED$"):
        writer.write(lambda: "text")


@pytest.mark.parametrize("hook", ["excepthook_repr", "thread", "unraisable"])
@pytest.mark.parametrize("fallback_broken", [False, True])
def test_interpreter_hooks_never_raise_to_the_raw_original_exception_fallback(
    stream: _Stream, monkeypatch: pytest.MonkeyPatch, hook: str, fallback_broken: bool
) -> None:
    class Broken(io.StringIO):
        def write(self, text: str) -> int:
            del text
            raise OSError(_CANARY_TEXTS[0])

    sinks = install_core_log_sinks(Broken())
    monkeypatch.setattr(sys, "__stderr__", Broken() if fallback_broken else stream)
    emit, _marker = _PATHS[hook]
    emit(_CANARY_TEXTS[0])
    assert sinks.writer.output_failed
    assert stream.writes == ([] if fallback_broken else [OUTPUT_FAILED_LINE])
    assert _CANARY_TEXTS[0] not in stream.getvalue()


def test_failed_hook_fallback_can_reenter_a_hook_without_recursion(
    stream: _Stream, monkeypatch: pytest.MonkeyPatch
) -> None:
    class Broken(io.StringIO):
        def write(self, text: str) -> int:
            del text
            raise OSError(_CANARY_TEXTS[0])

    sinks = install_core_log_sinks(Broken())

    class ReentrantFallback(io.StringIO):
        def write(self, text: str) -> int:
            _uncaught_repr(_CANARY_TEXTS[0])
            return stream.write(text)

    monkeypatch.setattr(sys, "__stderr__", ReentrantFallback())
    _uncaught_repr(_CANARY_TEXTS[0])
    assert stream.writes == [OUTPUT_FAILED_LINE]
    assert sinks.writer.output_failed


def test_public_mask_binder_reaches_the_installed_sinks_and_can_unbind(stream: _Stream) -> None:
    sinks = install_core_log_sinks(stream)
    masker = Masker()
    masker.add(_SHORT)
    bind_core_log_mask(masker.mask)
    _log_args(_SHORT)
    _uncaught_repr(_SHORT)
    assert _SHORT not in stream.getvalue()
    assert REDACTED in stream.getvalue()
    bind_core_log_mask(None)
    _log_args(_SHORT)
    assert _SHORT in stream.writes[-1]
    assert not sinks.writer.output_failed


def test_public_mask_binder_refuses_a_missing_installation() -> None:
    assert installed_core_log_sinks() is None
    with pytest.raises(RuntimeError, match=r"^CORE_LOG_SINKS_NOT_INSTALLED$"):
        bind_core_log_mask(None)


def test_filter_suppression_and_record_replacement_keep_standard_handler_behaviour() -> None:
    stream = _Stream()
    handler = RedactingLogHandler(RedactingWriter(stream))
    original = logging.LogRecord(_LOGGER, logging.WARNING, __file__, 1, "original", (), None)
    replacement = logging.LogRecord(_LOGGER, logging.WARNING, __file__, 1, "replacement", (), None)
    handler.addFilter(lambda _record: False)
    assert not handler.handle(original)
    assert stream.writes == []
    handler.filters.clear()
    handler.addFilter(lambda _record: replacement)
    assert handler.handle(original)
    assert stream.writes == ["WARNING p18.log_sink.test: replacement\n"]


def test_cross_thread_hook_and_stream_logging_do_not_hold_each_others_locks(
    stream: _Stream,
) -> None:
    outer_entered, hook_completed = threading.Event(), threading.Event()
    failures: list[BaseException] = []

    class CoordinatedStream(io.StringIO):
        def write(self, text: str) -> int:
            if "outer-record" in text:
                outer_entered.set()
                if not hook_completed.wait(_THREAD_WAIT_S):
                    raise TimeoutError("test hook did not finish")
            elif "ValueError:" in text:
                logging.getLogger(_LOGGER).warning("nested-record")
            return stream.write(text)

    sinks = install_core_log_sinks(CoordinatedStream())

    def log_outer() -> None:
        try:
            logging.getLogger(_LOGGER).warning("outer-record")
        except BaseException as error:  # noqa: BLE001 -- Retain thread failures for the test owner.
            failures.append(error)

    def run_hook() -> None:
        try:
            sinks.excepthook(ValueError, ValueError(_CANARY_TEXTS[0]), None)
        except BaseException as error:  # noqa: BLE001 -- Retain thread failures for the test owner.
            failures.append(error)
        finally:
            hook_completed.set()

    outer = threading.Thread(target=log_outer)
    hooked = threading.Thread(target=run_hook)
    outer.start()
    try:
        assert outer_entered.wait(_THREAD_WAIT_S)
        hooked.start()
        outer.join(_THREAD_WAIT_S)
        hooked.join(_THREAD_WAIT_S)
        assert not outer.is_alive()
        assert not hooked.is_alive()
        assert failures == []
    finally:
        hook_completed.set()
        outer.join(_THREAD_WAIT_S)
        if hooked.ident is not None:
            hooked.join(_THREAD_WAIT_S)
    assert len(stream.writes) == 3
    assert "outer-record" in stream.getvalue()
    assert "nested-record" in stream.getvalue()
    assert _CANARY_TEXTS[0] not in stream.getvalue()


def test_the_writer_refuses_a_non_stream_and_a_non_callable_mask() -> None:
    with pytest.raises(TypeError):
        RedactingWriter(object())  # type: ignore[arg-type]
    writer = RedactingWriter(io.StringIO())
    with pytest.raises(TypeError):
        writer.bind_mask("mask")  # type: ignore[arg-type]


def test_install_is_idempotent_and_refuses_another_stream(stream: _Stream) -> None:
    root = logging.getLogger()
    before = list(root.handlers)
    first = install_core_log_sinks(stream)
    second = install_core_log_sinks(stream)
    assert second is first
    assert root.handlers == [*before, first.root_handler]
    assert first.root_handler.level == logging.WARNING
    assert first.last_resort.level == logging.WARNING
    assert logging.lastResort is first.last_resort
    assert sys.excepthook is first.excepthook
    assert threading.excepthook is first.thread_excepthook
    assert sys.unraisablehook is first.unraisablehook
    with pytest.raises(ValueError, match="another stream"):
        install_core_log_sinks(io.StringIO())
    assert root.handlers == [*before, first.root_handler]
    _log_message("plain")
    assert stream.writes == ["WARNING p18.log_sink.test: value plain end\n"]


def test_the_installation_is_found_from_the_process_state_alone(stream: _Stream) -> None:
    lone = RedactingLogHandler(RedactingWriter(stream))
    logging.getLogger().addHandler(lone)
    assert lone.owner is None
    assert installed_core_log_sinks() is None
    sinks = install_core_log_sinks(stream)
    assert installed_core_log_sinks() is sinks
    assert sinks.root_handler.owner is sinks
    assert sinks.last_resort.owner is sinks
    with pytest.raises(ValueError, match="one installation"):
        sinks.root_handler.adopt(sinks)
    with pytest.raises(ValueError, match="one installation"):
        lone.adopt(sinks)
    logging.getLogger().removeHandler(sinks.root_handler)
    assert installed_core_log_sinks() is sinks
    logging.lastResort = None
    assert installed_core_log_sinks() is None


def test_a_repeated_install_puts_back_a_hook_something_else_replaced(
    stream: _Stream,
) -> None:
    first = install_core_log_sinks(stream)
    sys.excepthook = sys.__excepthook__
    logging.getLogger().removeHandler(first.root_handler)
    assert install_core_log_sinks(stream) is first
    assert sys.excepthook is first.excepthook
    assert logging.getLogger().handlers.count(first.root_handler) == 1


def test_a_thread_ended_by_system_exit_writes_nothing(stream: _Stream) -> None:
    install_core_log_sinks(stream)

    def leave() -> None:
        raise SystemExit(3)

    thread = threading.Thread(target=leave)
    thread.start()
    thread.join(_THREAD_WAIT_S)
    assert not thread.is_alive()
    assert stream.writes == []


def test_the_fixture_restores_the_process_state_exactly() -> None:
    """Runs the fixture body by hand around an install and compares every restored object."""
    root = logging.getLogger()
    before = (
        list(root.handlers),
        logging.lastResort,
        sys.excepthook,
        threading.excepthook,
        sys.unraisablehook,
    )
    generator = stream.__wrapped__()  # type: ignore[attr-defined]
    sinks = install_core_log_sinks(next(generator))
    assert sinks.root_handler in root.handlers
    assert sys.excepthook is sinks.excepthook
    with pytest.raises(StopIteration):
        next(generator)
    after = (
        list(root.handlers),
        logging.lastResort,
        sys.excepthook,
        threading.excepthook,
        sys.unraisablehook,
    )
    assert len(after[0]) == len(before[0])
    assert all(left is right for left, right in zip(after[0], before[0], strict=True))
    assert all(left is right for left, right in zip(after[1:], before[1:], strict=True))
    assert installed_core_log_sinks() is None
    assert not any(type(handler) is RedactingLogHandler for handler in root.handlers)


_CHILD_PRELUDE = r"""
import json, logging, sys, threading, types
sys.path.insert(0, sys.argv[1])
CANARIES = json.loads(sys.argv[2])
class Holder:
    def __init__(self, value):
        self._value = value
    def __repr__(self):
        return f"Holder(key={self._value!r})"
def emit_all():
    logger = logging.getLogger("child")
    for canary in CANARIES:
        logger.error("value %s end", canary)
        try:
            raise RuntimeError(canary)
        except RuntimeError:
            logger.exception("operation failed")
        def boom(canary=canary):
            raise ValueError(Holder(canary))
        thread = threading.Thread(target=boom, name="child-worker")
        thread.start()
        thread.join(float(sys.argv[4]))
        if thread.is_alive():
            raise RuntimeError("diagnostic child thread did not finish")
"""

_END_TO_END_CHILD = (
    _CHILD_PRELUDE
    + r"""
import trader
from trader.obs.log_sink import install_core_log_sinks
if sys.argv[3] == "installed":
    install_core_log_sinks(sys.stderr)
print(json.dumps({"origin": trader.__file__}), flush=True)
emit_all()
raise RuntimeError(Holder(CANARIES[0]))
"""
)

# The guard is replaced as tests/integration/service/test_lifecycle.py replaces it. Its module
# imports ``resource``, which Windows lacks: an empty stand-in lets the host import the module
# whose only function is replaced anyway. The app module is a stand-in that emits diagnostics.
_MAIN_CHILD = (
    _CHILD_PRELUDE
    + r"""
if sys.platform == "win32":
    sys.modules.setdefault("resource", types.ModuleType("resource"))
import trader
from trader.admin.vault import process_guard
order = []
MODE = sys.argv[3]
# Loaded by the entry only after the guard: the sink module when wired, the app when refused.
LAZY = "trader.obs.log_sink" if MODE == "wired" else "trader.sys.service.app"
def guarded():
    assert LAZY not in sys.modules
    order.append("guard")
process_guard.guard_process = guarded
if MODE == "installer_fails":
    from trader.obs import log_sink
    def refuse(stream):
        raise RuntimeError("private-installer-error " + CANARIES[0])
    log_sink.install_core_log_sinks = refuse
else:
    app = types.ModuleType("trader.sys.service.app")
    def run(arguments):
        from trader.obs import log_sink
        assert order == ["guard"]
        handlers = logging.getLogger().handlers
        assert sum(type(h) is log_sink.RedactingLogHandler for h in handlers) == 1
        assert type(logging.lastResort) is log_sink.RedactingLogHandler
        assert handlers[-1].writer.stream is sys.stderr
        assert sys.excepthook is not sys.__excepthook__
        assert threading.excepthook is not threading.__excepthook__
        assert sys.unraisablehook is not sys.__unraisablehook__
        print(json.dumps({"origin": trader.__file__, "arguments": list(arguments)}), flush=True)
        emit_all()
        return 0
    app.main = run
    sys.modules["trader.sys.service.app"] = app
from trader.sys.service.__main__ import main
status = main(("--bootstrap", "/not/read"))
if MODE == "installer_fails":
    assert order == ["guard"]
    assert "trader.sys.service.app" not in sys.modules
raise SystemExit(status)
"""
)


def _child(code: str, mode: str) -> tuple[int, str, str]:
    compile(code, "<p18-log-sink-child>", "exec")
    done = run_bounded(
        [
            sys.executable,
            "-I",
            "-B",
            "-c",
            code,
            _SRC,
            json.dumps(_CANARY_TEXTS),
            mode,
            str(_CHILD_TIMEOUT_S),
        ],
        cwd=PROJECT_ROOT,
        env=dict(os.environ),
        timeout_s=_CHILD_TIMEOUT_S,
    )
    return done.returncode, done.stdout, done.stderr


def _assert_child_origin(stdout: str) -> dict[str, object]:
    """The child imported this tree's ``trader``, not another checkout's (AGENTS lesson 36)."""
    report: dict[str, object] = json.loads(stdout)
    assert os.path.normcase(str(report["origin"])).startswith(os.path.normcase(_SRC))
    return report


def _assert_child_stderr_redacted(stderr: str) -> None:
    for canary in _CANARY_TEXTS:
        _assert_redacted(canary, stderr)
    assert stderr.count("ERROR child: value *** end") == len(_CANARY_TEXTS)
    assert stderr.count("ERROR child: operation failed") == len(_CANARY_TEXTS)
    assert stderr.count("Exception in thread child-worker:") == len(_CANARY_TEXTS)
    assert stderr.count("Traceback (most recent call last):") >= 2 * len(_CANARY_TEXTS)


def test_a_real_child_process_writes_only_redacted_diagnostics_to_stderr() -> None:
    status, stdout, stderr = _child(_END_TO_END_CHILD, "installed")
    assert status == 1
    _assert_child_origin(stdout)
    _assert_child_stderr_redacted(stderr)
    assert stderr.splitlines()[-1] == f"RuntimeError: Holder(key='{REDACTED}')"


def test_ms01_the_same_child_without_the_sinks_leaks_every_canary() -> None:
    """Control of the end-to-end test: the interpreter's own writers print each canary."""
    status, stdout, stderr = _child(_END_TO_END_CHILD, "absent")
    assert status == 1
    _assert_child_origin(stdout)
    for canary in _CANARY_TEXTS:
        with pytest.raises(AssertionError):
            _assert_redacted(canary, stderr)
    with pytest.raises(AssertionError):
        _assert_child_stderr_redacted(stderr)


def test_the_guarded_entry_installs_the_sinks_after_the_guard_and_before_the_app() -> None:
    status, stdout, stderr = _child(_MAIN_CHILD, "wired")
    assert status == 0, stderr
    report = _assert_child_origin(stdout)
    assert report["arguments"] == ["--bootstrap", "/not/read"]
    assert len(stdout.splitlines()) == 1
    _assert_child_stderr_redacted(stderr)


def test_an_installer_failure_is_a_protection_refusal_with_no_foreign_text() -> None:
    status, stdout, stderr = _child(_MAIN_CHILD, "installer_fails")
    assert status == 75, stderr
    assert stdout == '{"event":"service","state":"PROTECTION_REFUSED"}\n'
    assert stderr == ""


# A diagnostic raised on the same thread while the stream's ``write`` runs re-enters the writer.
# The existing run_bounded owner kills the entire child session at the shared functional bound.
_NESTED_CHILD = r"""
import gc, io, json, logging, sys
sys.path.insert(0, sys.argv[1])
import trader
from trader.obs import log_sink
MODE = sys.argv[2]
class Dying:
    def __del__(self):
        raise RuntimeError("nested-unraisable")
class Stream(io.StringIO):
    armed = True
    def write(self, text):
        if Stream.armed:
            Stream.armed = False
            if MODE == "unraisable":
                dying = Dying()
                dying.cycle = dying
                del dying
                gc.collect()
            else:
                logging.getLogger("nested").warning("nested-log")
        return super().write(text)
stream = Stream()
log_sink.install_core_log_sinks(stream)
logging.getLogger("outer").warning("outer-record")
print(json.dumps({"origin": trader.__file__, "written": stream.getvalue()}), flush=True)
"""


@pytest.mark.parametrize("mode", ["unraisable", "log"])
def test_a_same_thread_diagnostic_inside_the_stream_write_does_not_deadlock(mode: str) -> None:
    compile(_NESTED_CHILD, "<p18-nested-log-sink-child>", "exec")
    done = run_bounded(
        [sys.executable, "-I", "-B", "-c", _NESTED_CHILD, _SRC, mode],
        cwd=PROJECT_ROOT,
        env=dict(os.environ),
        timeout_s=_CHILD_TIMEOUT_S,
    )
    assert done.returncode == 0, done.stderr
    report = _assert_child_origin(done.stdout)
    written = str(report["written"])
    assert "WARNING outer: outer-record\n" in written
    nested = "RuntimeError: nested-unraisable" if mode == "unraisable" else "nested: nested-log"
    assert nested in written
