"""Helpers shared by the Vault tests: fakes, a command runner and independent leak checks.

The leak checks here do NOT call ``trader.admin.vault.scrub``: a scrubber that is wrong would
otherwise certify itself. They build their own list of renderings of a value and also look for
long fragments of each, so a truncated or re-wrapped leak is found too.
"""

import base64
import binascii
import io
import os
import secrets
import sys
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from typing import NoReturn, Protocol
from urllib.parse import quote

import pytest

from trader.admin.vault.commands import CommandContext, run_command
from trader.admin.vault.errors import ConsoleUnavailableError, VaultUnavailableError
from trader.admin.vault.memory import InMemoryVault
from trader.admin.vault.secret import Secret
from trader.admin.vault.vault import Vault
from trader_domain.clock import NS_PER_S, ManualClock

# 2026-10-09T00:00:00Z (the date Phase 2 started; tests never read the host clock).
STEP_1B_NS = 1_791_504_000 * NS_PER_S
FRAGMENT_CHARS = 10  # a leak of 10 consecutive characters of a value counts as a leak
CANARY_RANDOM_BYTES = 16

REQUIRE_CREDMAN_ENV = "RUN_REQUIRE_CREDMAN"
REQUIRE_CREDMAN_VALUE = "1"
WINDOWS_PLATFORM = "win32"


class _HasTargets(Protocol):
    def targets(self, prefix: str) -> tuple[str, ...]: ...


def credman_required() -> bool:
    """True when the run must exercise the REAL Credential Manager (``RUN_REQUIRE_CREDMAN=1``).

    The gate run sets it. Exactly the value ``1`` counts: any other text, or no variable, leaves
    the real-store tests skippable on a machine that cannot run them (a developer laptop in a
    remote session, a non-Windows CI worker).
    """
    return os.environ.get(REQUIRE_CREDMAN_ENV, "").strip() == REQUIRE_CREDMAN_VALUE


def credman_unavailable(reason: str) -> NoReturn:
    """The real Credential Manager cannot be used here: FAIL when it is required, else skip.

    A skip is silent in a summary (``1 skipped``); a gate that relies on the 52 real-store tests
    must not pass without them, so with ``RUN_REQUIRE_CREDMAN=1`` this is a failure (an error at
    collection time when called at module level).
    """
    if credman_required():
        pytest.fail(
            f"{REQUIRE_CREDMAN_ENV}={REQUIRE_CREDMAN_VALUE} but the real Credential Manager "
            f"cannot be used: {reason}",
            pytrace=False,
        )
    pytest.skip(reason, allow_module_level=True)


def require_windows_credential_manager(platform: str = sys.platform) -> None:
    """Return on Windows; elsewhere skip, or fail when the real store is required."""
    if platform != WINDOWS_PLATFORM:
        credman_unavailable("the Windows Credential Manager exists on Windows only")


def ensure_credman_usable(backend: _HasTargets, head: str) -> None:
    """Return if ``backend`` can enumerate ``head``; else skip, or fail when it is required."""
    try:
        backend.targets(head)
    except VaultUnavailableError as error:
        credman_unavailable(f"the Credential Manager cannot be used in this session: {error}")


def canary(prefix: str = "CANARY") -> str:
    """A random, printable secret that appears nowhere in a legitimate output."""
    return f"{prefix}{secrets.token_hex(CANARY_RANDOM_BYTES)}"


def renderings(value: bytes | str) -> set[str]:
    """The textual forms of ``value`` that a careless message could contain."""
    raw = value.encode("utf-8") if isinstance(value, str) else value
    forms = {
        base64.b64encode(raw).decode("ascii"),
        base64.urlsafe_b64encode(raw).decode("ascii"),
        binascii.hexlify(raw).decode("ascii"),
        binascii.hexlify(raw).decode("ascii").upper(),
    }
    forms |= {form.rstrip("=") for form in forms}
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        return forms
    return forms | {text, quote(text, safe="")}


def leaked_fragments(output: str, values: Iterable[bytes | str]) -> list[str]:
    """Every rendering of a value (or a 10-character fragment of one) found in ``output``."""
    found: list[str] = []
    for value in values:
        for form in renderings(value):
            if len(form) <= FRAGMENT_CHARS:
                if form in output:
                    found.append(form)
                continue
            windows = (form[i : i + FRAGMENT_CHARS] for i in range(len(form) - FRAGMENT_CHARS + 1))
            found.extend(window for window in windows if window in output)
    return found


class FakeCredentialBackend:
    """A dictionary standing in for the Credential Manager (for logic tests of WindowsVault)."""

    def __init__(self) -> None:
        """Start empty."""
        self.blobs: dict[str, str] = {}
        self.writes: list[tuple[str, str]] = []
        self.enumerations: list[str] = []
        self.fail_on: set[str] = set()

    def _maybe_fail(self, operation: str) -> None:
        if operation in self.fail_on:
            raise VaultUnavailableError(f"{operation} failed with Windows error 5")

    def write(self, target: str, text: str) -> None:
        """Store ``text`` under ``target``."""
        self._maybe_fail("write")
        self.writes.append((target, text))
        self.blobs[target] = text

    def read(self, target: str) -> str | None:
        """The stored text, or None."""
        self._maybe_fail("read")
        return self.blobs.get(target)

    def delete(self, target: str) -> bool:
        """Remove ``target``; True if it existed."""
        self._maybe_fail("delete")
        return self.blobs.pop(target, None) is not None

    def targets(self, prefix: str) -> tuple[str, ...]:
        """The targets that start with ``prefix``."""
        self._maybe_fail("targets")
        self.enumerations.append(prefix)
        return tuple(sorted(t for t in self.blobs if t.startswith(prefix)))


class FaultyVault:
    """Wraps a vault and raises a chosen exception from a chosen operation."""

    def __init__(self, inner: Vault, *, fail: dict[str, Exception]) -> None:
        """``fail`` maps an operation (store, fetch, exists, delete, names) to its exception."""
        self._inner = inner
        self._fail = fail

    @property
    def namespace(self) -> str:
        """The namespace of the wrapped vault."""
        return self._inner.namespace

    def target_name(self, name: str) -> str:
        """The target of the wrapped vault."""
        return self._inner.target_name(name)

    def _check(self, operation: str) -> None:
        if operation in self._fail:
            raise self._fail[operation]

    def store(self, name: str, secret: Secret) -> None:
        """Store, or raise."""
        self._check("store")
        self._inner.store(name, secret)

    def fetch(self, name: str) -> Secret:
        """Fetch, or raise."""
        self._check("fetch")
        return self._inner.fetch(name)

    def exists(self, name: str) -> bool:
        """Exists, or raise."""
        self._check("exists")
        return self._inner.exists(name)

    def delete(self, name: str) -> bool:
        """Delete, or raise."""
        self._check("delete")
        return self._inner.delete(name)

    def names(self, prefix: str = "") -> tuple[str, ...]:
        """Names, or raise."""
        self._check("names")
        return self._inner.names(prefix)


@dataclass
class FakeConsole:
    """A scripted console: answers are consumed in order; running out is an end of input.

    ``interactive`` False plays a shell without a console (a pipe, a script, an agent):
    ``require_interactive`` then refuses, as ``StdConsole`` does. ``interactive_checks`` lists the
    actions that asked for the check, so a test can show a command asked BEFORE it did anything.
    """

    hidden: list[str] = field(default_factory=list)
    visible: list[str] = field(default_factory=list)
    prompts: list[tuple[str, str]] = field(default_factory=list)
    interactive: bool = True
    interactive_checks: list[str] = field(default_factory=list)

    def require_interactive(self, action: str) -> None:
        """Record the check; refuse like the real console when this one is not interactive."""
        self.interactive_checks.append(action)
        if not self.interactive:
            raise ConsoleUnavailableError(f"{action}, so it runs only at an interactive console")

    def read_hidden(self, prompt: str) -> str:
        """The next hidden answer, or EOFError."""
        self.prompts.append(("hidden", prompt))
        if not self.hidden:
            raise EOFError
        return self.hidden.pop(0)

    def read_visible(self, prompt: str) -> str:
        """The next visible answer, or EOFError."""
        self.prompts.append(("visible", prompt))
        if not self.visible:
            raise EOFError
        return self.visible.pop(0)


@dataclass
class RunResult:
    """What one command run produced."""

    code: int
    stdout: str
    stderr: str
    context: CommandContext
    console: FakeConsole

    @property
    def everything(self) -> str:
        """Standard output and standard error together."""
        return self.stdout + "\n" + self.stderr


def run(
    argv: Sequence[str],
    *,
    vault: Vault | None = None,
    hidden: Sequence[str] = (),
    visible: Sequence[str] = (),
    clock: ManualClock | None = None,
    interactive: bool = True,
) -> RunResult:
    """Run one command against a vault (an empty in-memory one by default)."""
    chosen = vault if vault is not None else InMemoryVault()
    console = FakeConsole(hidden=list(hidden), visible=list(visible), interactive=interactive)
    out, err = io.StringIO(), io.StringIO()
    context = CommandContext.create(
        chosen, clock if clock is not None else ManualClock(STEP_1B_NS), console, out, err
    )
    code = run_command(context, list(argv))
    return RunResult(code, out.getvalue(), err.getvalue(), context, console)
