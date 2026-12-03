"""Redacting sinks for the core process's own diagnostic text (Phase 18 FN15).

Owner document: .cache/p17-design/PLAN.md FN15 ("a generic pattern scanner at every log sink";
searched in stdout and in faulthandler/crash output; mutations MS-01 and MS-03).

The service writes its events through ``JsonLog`` on stdout. Everything else a Python process
prints by itself went to stderr unredacted: a ``logging`` record with no handler (the
``logging.lastResort`` handler), an uncaught exception (``sys.excepthook``), an exception that
ends a thread (``threading.excepthook``), an exception ignored in ``__del__`` or a callback
(``sys.unraisablehook``) and asyncio's default exception handler (the ``asyncio`` logger). Each
of them renders exception text and ``repr`` output, which can carry a secret (MS-03).

``install_core_log_sinks`` routes all of them through one writer: the complete text is built
first (message with its arguments, traceback, stack), then an optional bound mask of registered
values is applied, then ``sink_scanner.redact_text``, and the result is written with one
``write`` call. If rendering fails, one fixed line replaces the record. A failed/short write or
flush raises a fixed sanitized error and latches ``output_failed``; no raw stream exception is
reported. Interpreter hooks catch that error and attempt only a fixed fallback line, so Python
never falls back to printing the original unredacted exception.

Limits, stated plainly: the pattern scanner finds secret-SHAPED text only; a short unlabelled
value is found only by a bound mask (``bind_core_log_mask`` binds the process's existing masker).
Its fail-closed rule for runs
of 40 or more encoded characters also replaces long path-like runs in a traceback. The C-level
``faulthandler`` dump, the supervisor's own sink and every other FN15 sink are not handled here.
This module is stdlib-only apart from ``sink_scanner``.
"""

import logging
import sys
import threading
import traceback
from collections.abc import Callable
from dataclasses import dataclass
from types import TracebackType
from typing import Final, TextIO

from trader.obs import sink_scanner

WITHHELD_LINE: Final = "core-log-sink: one record withheld (it could not be rendered safely)\n"
"""Written instead of a record whose rendering, masking or redaction failed; no record text."""
OUTPUT_FAILED_LINE: Final = "core-log-sink: diagnostic output failed\n"
"""Fixed interpreter-hook fallback; never contains the original record or stream exception."""

_LOG_FORMAT: Final = "%(levelname)s %(name)s: %(message)s"

type Mask = Callable[[str], str]


class LogSinkOutputError(OSError):
    """The stream failed; its possibly sensitive exception is never printed."""


class RedactingWriter:
    """Mask, redact and write one complete text with a single ``write`` call."""

    def __init__(self, stream: TextIO) -> None:
        """Write to ``stream``; no mask is bound."""
        if not callable(getattr(stream, "write", None)):
            raise TypeError("stream must have a write method")
        self._stream = stream
        self._mask: Mask | None = None
        self._output_failed = False
        self._hook_local = threading.local()

    @property
    def stream(self) -> TextIO:
        """The stream every text is written to."""
        return self._stream

    @property
    def output_failed(self) -> bool:
        """Sticky failure metadata, including when both the main and fallback sinks failed."""
        return self._output_failed

    def bind_mask(self, mask: Mask | None) -> None:
        """Apply ``mask`` (a registered-value masker's ``mask``) before the pattern scanner."""
        if mask is not None and not callable(mask):
            raise TypeError("mask must be callable or None")
        self._mask = mask

    def render(self, text: str) -> str:
        """Return the masked, redacted, newline-terminated form of ``text``."""
        mask = self._mask
        masked = text if mask is None else mask(text)
        if type(masked) is not str:
            raise TypeError("mask must return a native str")
        redacted = sink_scanner.redact_text(masked)
        return redacted if redacted.endswith("\n") else redacted + "\n"

    def write(self, build: Callable[[], str]) -> None:
        """One complete redacted write, without a product lock across stream I/O.

        Stream serialization belongs to the stream itself. Neither this writer
        nor its logging handler holds another lock while invoking it: a stream
        callback may log or invoke an interpreter hook on another thread.
        """
        try:
            line = self.render(build())
        except BaseException:  # noqa: BLE001 -- Even a failing repr must not expose its text.
            line = WITHHELD_LINE
        try:
            written = self._stream.write(line)
            if type(written) is not int or written != len(line):
                raise LogSinkOutputError("CORE_LOG_OUTPUT_FAILED")  # noqa: TRY301 -- One sanitized failure boundary.
            self._stream.flush()
        except BaseException:  # noqa: BLE001 -- Never carry the stream exception into an error report.
            self._output_failed = True
            raise LogSinkOutputError("CORE_LOG_OUTPUT_FAILED") from None

    def write_hook(self, build: Callable[[], str]) -> None:
        """Never raise into Python's raw-original-exception hook fallback."""
        try:
            self.write(build)
        except BaseException:  # noqa: BLE001 -- A hook failure otherwise prints the original exception.
            self._output_failed = True
            if getattr(self._hook_local, "fallback_active", False):
                return
            self._hook_local.fallback_active = True
            try:
                fallback = sys.__stderr__
                if fallback is not None:
                    fallback.write(OUTPUT_FAILED_LINE)
                    fallback.flush()
            except BaseException:  # noqa: BLE001, S110 -- Failure stays visible in output_failed.
                pass
            finally:
                self._hook_local.fallback_active = False


class RedactingLogHandler(logging.Handler):
    """A ``logging`` handler whose only output is the writer's redacted text."""

    def __init__(self, writer: RedactingWriter, level: int = logging.WARNING) -> None:
        """Format the whole record (arguments, ``exc_info``, ``stack_info``) for ``writer``."""
        super().__init__(level)
        self._writer = writer
        self._owner: CoreLogSinks | None = None
        self.setFormatter(logging.Formatter(_LOG_FORMAT))

    @property
    def writer(self) -> RedactingWriter:
        """The writer this handler sends its text to."""
        return self._writer

    @property
    def owner(self) -> "CoreLogSinks | None":
        """The installation this handler belongs to; ``None`` for a handler built alone."""
        return self._owner

    def adopt(self, owner: "CoreLogSinks") -> None:
        """Record the one installation this handler belongs to."""
        if self._owner is not None or self not in (owner.root_handler, owner.last_resort):
            raise ValueError("a handler belongs to the one installation that holds it")
        self._owner = owner

    def emit(self, record: logging.LogRecord) -> None:
        """Write one record; never call ``handleError``, which prints the raw record."""
        self._writer.write(lambda: self.format(record))

    def handle(self, record: logging.LogRecord) -> bool:
        """Apply standard filters without Handler.lock spanning output I/O."""
        try:
            filtered = self.filter(record)
            if isinstance(filtered, logging.LogRecord):
                record = filtered
            accepted = bool(filtered)
        except BaseException:  # noqa: BLE001 -- A failing filter may carry the original text too.
            self._writer.write(lambda: WITHHELD_LINE)
            return False
        if accepted:
            self.emit(record)
        return accepted


@dataclass(frozen=True, slots=True, eq=False)
class CoreLogSinks:
    """The installed handlers and hooks; ``bind_mask`` reaches all of them."""

    writer: RedactingWriter
    root_handler: RedactingLogHandler
    last_resort: RedactingLogHandler
    excepthook: Callable[[type[BaseException], BaseException, TracebackType | None], None]
    thread_excepthook: Callable[[threading.ExceptHookArgs], None]
    unraisablehook: Callable[[sys.UnraisableHookArgs], None]

    def bind_mask(self, mask: Mask | None) -> None:
        """Bind the registered-value mask of the process to every sink."""
        self.writer.bind_mask(mask)


def _traceback_text(
    exc_type: type[BaseException] | None,
    exc_value: BaseException | None,
    exc_traceback: TracebackType | None,
) -> str:
    if exc_type is None:
        return ""
    return "".join(traceback.format_exception(exc_type, exc_value, exc_traceback))


def _build(writer: RedactingWriter) -> CoreLogSinks:
    def excepthook(
        exc_type: type[BaseException],
        exc_value: BaseException,
        exc_traceback: TracebackType | None,
    ) -> None:
        writer.write_hook(lambda: _traceback_text(exc_type, exc_value, exc_traceback))

    def thread_excepthook(args: threading.ExceptHookArgs) -> None:
        if args.exc_type is SystemExit:  # The interpreter's own hook ignores it too.
            return

        def text() -> str:
            name = "?" if args.thread is None else args.thread.name
            return f"Exception in thread {name}:\n" + _traceback_text(
                args.exc_type, args.exc_value, args.exc_traceback
            )

        writer.write_hook(text)

    def unraisablehook(unraisable: sys.UnraisableHookArgs) -> None:
        def text() -> str:
            head = unraisable.err_msg or "Exception ignored in"
            subject = "" if unraisable.object is None else f": {unraisable.object!r}"
            return f"{head}{subject}\n" + _traceback_text(
                unraisable.exc_type, unraisable.exc_value, unraisable.exc_traceback
            )

        writer.write_hook(text)

    sinks = CoreLogSinks(
        writer=writer,
        root_handler=RedactingLogHandler(writer),
        last_resort=RedactingLogHandler(writer),
        excepthook=excepthook,
        thread_excepthook=thread_excepthook,
        unraisablehook=unraisablehook,
    )
    sinks.root_handler.adopt(sinks)
    sinks.last_resort.adopt(sinks)
    return sinks


_install_lock: Final = threading.Lock()


def installed_core_log_sinks() -> CoreLogSinks | None:
    """The installation whose handler is on the root logger or is ``logging.lastResort``.

    The process state itself is the record: this module keeps no mutable global.
    """
    for handler in (*logging.getLogger().handlers, logging.lastResort):
        if type(handler) is RedactingLogHandler and handler.owner is not None:
            return handler.owner
    return None


def bind_core_log_mask(mask: Mask | None) -> None:
    """Bind the existing registered-value mask; no value is revealed or copied.

    Native custody binds after the guarded entry has installed the sinks and
    unbinds on close. Missing installation is explicit, never silently accepted.
    """
    with _install_lock:
        sinks = installed_core_log_sinks()
        if sinks is None:
            raise RuntimeError("CORE_LOG_SINKS_NOT_INSTALLED")
        sinks.bind_mask(mask)


def install_core_log_sinks(stream: TextIO) -> CoreLogSinks:
    """Route the process's own diagnostic text through one redacting writer on ``stream``.

    Adds one WARNING handler to the root logger (so the ``asyncio`` logger and every other
    logger without a handler reach it), and replaces ``logging.lastResort``, ``sys.excepthook``,
    ``threading.excepthook`` and ``sys.unraisablehook``. A repeated call with the same stream
    returns the same sinks and adds nothing; a call with another stream is refused.
    """
    with _install_lock:
        sinks = installed_core_log_sinks()
        if sinks is None:
            sinks = _build(RedactingWriter(stream))
        elif sinks.writer.stream is not stream:
            raise ValueError("core log sinks are already installed on another stream")
        # Logger.addHandler keeps one entry per handler object, so a repeat adds nothing.
        logging.getLogger().addHandler(sinks.root_handler)
        logging.lastResort = sinks.last_resort
        sys.excepthook = sinks.excepthook
        threading.excepthook = sinks.thread_excepthook
        sys.unraisablehook = sinks.unraisablehook
        return sinks
