"""The console the key and secret commands read from: a hidden prompt and a visible prompt.

Owner document: SECURITY.md SC-D03 (3) ("the user enters exchange secrets only at the hidden prompt
    of ``ctl secret set`` (DP-03, DP-W2): write-only, never echoed"), DEPLOYMENT_DESKTOP.md DP-03,
    SC-T17 (no key request by message).
Filled in: Phase 2 (AR-P-02, Vault).

A secret is never read from a command-line argument, an environment variable, a file or a pipe:
the hidden prompt requires an interactive console, and refuses to run when the console cannot hide
the typing (``getpass`` would otherwise fall back to an echoing prompt with only a warning).

The commands that cannot be undone or that use the user's key against the real exchange (typed
confirmation of ``key delete`` and ``secret delete``, the signed reads of ``exchange status``) call
``require_interactive`` first. It refuses unless standard input AND standard output are terminals,
so a piped answer (``echo binance_read | ... key delete binance_read``), a script, a redirected
output or a shell without a console cannot run them (SAFE-01). On Windows ``isatty`` is also True
for the NUL device (``< NUL``, ``stdin=DEVNULL``), so a stream counts as a terminal only if the
operating system says its handle is a console (``GetConsoleMode``).

What that is and is not. It is a guard against an accidental run: by an agent's shell, a script, a
scheduled job, a pasted pipeline. It is NOT a security boundary. Any code that runs as the same
Windows user can read the Credential Manager directly, and anything with a pseudo-terminal can pass
``isatty``. SECURITY.md already counts same-user code as the residual of the Vault (SC-T01).

Plain limit: ``getpass`` returns a ``str``; Python cannot overwrite it. The command converts it to
a ``Secret`` at once and drops the reference, which shortens the time the text exists but does not
zeroise it (see ``trader.admin.vault.secret``).
"""

import ctypes
import getpass
import os
import sys
import warnings
from ctypes import wintypes
from typing import IO, Protocol

from trader.admin.vault.errors import ConsoleUnavailableError

if sys.platform == "win32":
    import msvcrt


class Console(Protocol):
    """Where the commands ask the user for input."""

    def require_interactive(self, action: str) -> None:
        """Refuse unless a person is at an interactive console (stdin and stdout are terminals).

        ``action`` is a fixed sentence that names what is about to happen; it starts the message.

        Raises:
            ConsoleUnavailableError: standard input or standard output is not a terminal.
        """

    def read_hidden(self, prompt: str) -> str:
        """Read a line without echo.

        Raises:
            ConsoleUnavailableError: no interactive console that can hide typing.
            EOFError: input ended.
        """

    def read_visible(self, prompt: str) -> str:
        """Read a line with echo (for confirmations that are not secret)."""


def _fd_is_console(fd: int) -> bool:
    """True when the operating system says that ``fd`` is a console (a terminal window).

    ``isatty`` alone is not enough on Windows: it is True for the NUL device as well, so a command
    started with ``< NUL`` (``stdin=DEVNULL`` in a script) would pass. Only a console handle
    answers ``GetConsoleMode``; NUL, a pipe and a file do not. Replaced by the tests that need a
    stream to be a console.
    """
    if sys.platform != "win32":
        return os.isatty(fd)
    mode = wintypes.DWORD()
    handle = wintypes.HANDLE(msvcrt.get_osfhandle(fd))
    return bool(ctypes.windll.kernel32.GetConsoleMode(handle, ctypes.byref(mode)))


def _is_terminal(stream: IO[str] | None) -> bool:
    """True only for an open stream that is a console. Fail closed on anything else.

    A stream that is closed, has no file descriptor (a Python wrapper) or is the NUL device is not
    a terminal here, whatever its ``isatty`` says.
    """
    if stream is None:
        return False
    try:
        return bool(stream.isatty()) and _fd_is_console(stream.fileno())
    except (ValueError, AttributeError, OSError):
        return False


class StdConsole:
    """The process's own console."""

    def require_interactive(self, action: str) -> None:
        """Refuse unless stdin and stdout are both terminals (a guard, not a security boundary)."""
        if not (_is_terminal(sys.stdin) and _is_terminal(sys.stdout)):
            raise ConsoleUnavailableError(
                f"{action}, so it runs only at an interactive console with a person typing "
                "(standard input and output both a terminal): not from a pipe, a script or a "
                "redirected output. Open a PowerShell window and run it yourself"
            )

    def read_hidden(self, prompt: str) -> str:
        """Read a line with ``getpass``, only from an interactive console."""
        stdin = sys.stdin
        if stdin is None or not stdin.isatty():
            raise ConsoleUnavailableError(
                "a secret is read only at an interactive console: not from a pipe, an argument, "
                "a file or the environment"
            )
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            try:
                return getpass.getpass(prompt)
            except getpass.GetPassWarning:
                raise ConsoleUnavailableError("the console cannot hide what is typed") from None

    def read_visible(self, prompt: str) -> str:
        """Read a line with ``input``."""
        return input(prompt)
