"""One SafeBox process output owner over the original Masker and Emitters.

Python text writes are masked per call. Logging and interpreter hooks render
complete records first. Split writes, raw FDs/buffers and faulthandler C output
are not covered. Registered immutable needles remain for the process lifetime;
no restoration/unbinding API can expose retained listener/key-worker errors.
"""

from __future__ import annotations

# ruff: noqa: SLF001 -- Installer and handler share this one private process lifetime.
import logging
import sys
import threading
import traceback
from typing import TYPE_CHECKING, Final, TextIO, cast

from trader_safebox.vault.scrub import Emitter, EmitterOutputError, Masker

if TYPE_CHECKING:
    from collections.abc import Callable
    from types import TracebackType

WITHHELD_LINE: Final = "sbox-output: one record withheld\n"
OUTPUT_FAILED_LINE: Final = "sbox-output: diagnostic output failed\n"
_INSTALL_LOCK: Final = threading.Lock()


class _TextStream:
    """The process's Python text-write port; original descriptors remain outside its scope."""

    def __init__(self, emitter: Emitter, stream: TextIO) -> None:
        self._emitter, self._stream = emitter, stream

    @property
    def encoding(self) -> str | None:
        return self._stream.encoding

    @property
    def errors(self) -> str | None:
        return self._stream.errors

    def write(self, text: str) -> int:
        return self._emitter.write(text)

    def flush(self) -> None:
        self._emitter.flush()

    def isatty(self) -> bool:
        return self._stream.isatty()

    def fileno(self) -> int:
        return self._stream.fileno()


class ProcessOutput:
    """One masker, two original streams and their process-lifetime hooks."""

    def __init__(self, stdout: TextIO, stderr: TextIO) -> None:
        self.masker = Masker()
        self.stdout, self.stderr = Emitter(stdout, self.masker), Emitter(stderr, self.masker)
        self._stdout_stream, self._stderr_stream = stdout, stderr
        self._out, self._err = _TextStream(self.stdout, stdout), _TextStream(self.stderr, stderr)
        self._local = threading.local()
        self._hook_failed = False
        self._handler = _Handler(self)

    @property
    def output_failed(self) -> bool:
        return self._hook_failed or self.stdout.output_failed or self.stderr.output_failed

    def check(self) -> None:
        """Expose sticky failure at the original owner outcome/retirement boundary."""
        if self.output_failed:
            raise EmitterOutputError("SBOX_OUTPUT_FAILED")

    def record(self, build: Callable[[], str]) -> None:
        """Build and mask one complete diagnostic before any output I/O."""
        try:
            text = build()
            text = text if text.endswith("\n") else text + "\n"
        except BaseException:  # noqa: BLE001 -- Failed repr/formatting must not expose its args.
            text = WITHHELD_LINE
        self.stderr.write(text)
        self.stderr.flush()

    def _fallback(self) -> None:
        if getattr(self._local, "fallback_active", False):
            return
        self._local.fallback_active = True
        try:
            # Only this fixed text reaches the captured original stream.
            self._stderr_stream.write(OUTPUT_FAILED_LINE)
            self._stderr_stream.flush()
        except BaseException:  # noqa: BLE001, S110 -- output_failed remains visible even if fallback fails.
            pass
        finally:
            self._local.fallback_active = False

    def hook(self, build: Callable[[], str]) -> None:
        """Never raise into Python's unredacted original-exception fallback."""
        if getattr(self._local, "hook_active", False):
            self._hook_failed = True
            self._fallback()
            return
        self._local.hook_active = True
        try:
            self.record(build)
        except BaseException:  # noqa: BLE001 -- Raw Python fallback would repeat the original secret.
            self._hook_failed = True
            self._fallback()
        finally:
            self._local.hook_active = False

    def exception(
        self, kind: type[BaseException], value: BaseException, trace: TracebackType | None
    ) -> None:
        self.hook(lambda: "".join(traceback.format_exception(kind, value, trace)))

    def thread_exception(self, args: threading.ExceptHookArgs) -> None:
        if args.exc_type is SystemExit:
            return
        self.hook(
            lambda: "".join(
                traceback.format_exception(args.exc_type, args.exc_value, args.exc_traceback)
            )
        )

    def unraisable(self, args: sys.UnraisableHookArgs) -> None:
        def build() -> str:
            subject = "" if args.object is None else f": {args.object!r}"
            return (
                (args.err_msg or "Exception ignored in")
                + subject
                + "\n"
                + "".join(
                    traceback.format_exception(args.exc_type, args.exc_value, args.exc_traceback)
                )
            )

        self.hook(build)


class _Handler(logging.Handler):
    def __init__(self, owner: ProcessOutput) -> None:
        super().__init__(logging.WARNING)
        self.owner = owner
        self.setFormatter(logging.Formatter("%(levelname)s %(name)s: %(message)s"))

    def emit(self, record: logging.LogRecord) -> None:
        self.owner.record(lambda: self.format(record))

    def handle(self, record: logging.LogRecord) -> bool:
        """No Handler.lock spans filters, formatting or stream callbacks."""
        try:
            filtered = self.filter(record)
            if isinstance(filtered, logging.LogRecord):
                record = filtered
            accepted = bool(filtered)
        except BaseException:  # noqa: BLE001 -- Never let a filter failure print original args.
            self.owner.record(lambda: WITHHELD_LINE)
            return False
        if accepted:
            self.emit(record)
        return accepted


def install_process_output(stdout: TextIO, stderr: TextIO) -> ProcessOutput:
    """Install once before intake; repeat binds only the same original process streams.

    The install lock protects metadata/global bindings only, never output I/O.
    The original stdio, logging and hook references retain this owner until the
    process ends, including failed listener/key-worker retirement.
    """
    out_resource: object = stdout
    err_resource: object = stderr
    with _INSTALL_LOCK:
        owner = next(
            (
                handler.owner
                for handler in logging.getLogger().handlers
                if isinstance(handler, _Handler)
            ),
            None,
        )
        if owner is None:
            owner = ProcessOutput(stdout, stderr)
        elif not (
            (out_resource is owner._stdout_stream or out_resource is owner._out)
            and (err_resource is owner._stderr_stream or err_resource is owner._err)
        ):
            raise ValueError("SBOX_OUTPUT_ALREADY_INSTALLED")
        logging.getLogger().addHandler(owner._handler)
        logging.lastResort = owner._handler
        sys.excepthook = owner.exception
        threading.excepthook = owner.thread_exception
        sys.unraisablehook = owner.unraisable
        # The text-write adapters implement the stdio ports used by Python.
        sys.stdout = cast("TextIO", owner._out)
        sys.stderr = cast("TextIO", owner._err)
        return owner
