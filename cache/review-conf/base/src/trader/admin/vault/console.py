"""The console the key and secret commands read from: a hidden prompt and a visible prompt.

Owner document: SECURITY.md SC-D03 (3) ("the user enters exchange secrets only at the hidden prompt
    of ``ctl secret set`` (DP-03, DP-W2): write-only, never echoed"), DEPLOYMENT_DESKTOP.md DP-03,
    SC-T17 (no key request by message).
Filled in: Phase 2 (AR-P-02, Vault).

A secret is never read from a command-line argument, an environment variable, a file or a pipe:
the hidden prompt requires an interactive console, and refuses to run when the console cannot hide
the typing (``getpass`` would otherwise fall back to an echoing prompt with only a warning).

Plain limit: ``getpass`` returns a ``str``; Python cannot overwrite it. The command converts it to
a ``Secret`` at once and drops the reference, which shortens the time the text exists but does not
zeroise it (see ``trader.admin.vault.secret``).
"""

import getpass
import sys
import warnings
from typing import Protocol

from trader.admin.vault.errors import ConsoleUnavailableError


class Console(Protocol):
    """Where the commands ask the user for input."""

    def read_hidden(self, prompt: str) -> str:
        """Read a line without echo.

        Raises:
            ConsoleUnavailableError: no interactive console that can hide typing.
            EOFError: input ended.
        """

    def read_visible(self, prompt: str) -> str:
        """Read a line with echo (for confirmations that are not secret)."""


class StdConsole:
    """The process's own console."""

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
