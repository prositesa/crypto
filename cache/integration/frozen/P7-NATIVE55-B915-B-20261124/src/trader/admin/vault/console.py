"""Native Linux no-echo console for exchange keys and secrets.

Owner: SECURITY SC-D03/SC-T17, Linux plan L6, Q-SI3-1/A3. Exchange
secret values still come only from the hidden interactive terminal prompt.
The separately typed master-key FIFO intake belongs to vaultkey, not Console.
stdin+stdout must be actual terminals for destructive/signed operations;
this prevents accidental pipes and is not an isolation/security boundary.
getpass's echoing fallback remains an error. Python cannot wipe its returned str.
"""

import getpass
import os
import sys
import warnings
from typing import IO, Protocol

from trader.admin.vault.errors import ConsoleUnavailableError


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
    """Ask the native OS, not only a stream wrapper, whether fd is a terminal."""
    return os.isatty(fd)


def _is_terminal(stream: IO[str] | None) -> bool:
    """True only for an open stream that is a console. Fail closed on anything else.

    A stream that is closed, has no file descriptor (a Python wrapper) or is the native null
    device is not a terminal here, whatever its ``isatty`` says.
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
                "redirected output. run it yourself in a terminal: "
                "RouterOS /container/shell or ssh -t"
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
