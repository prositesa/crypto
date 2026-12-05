"""attestd's live stops while it drains one call (P78-2 R8; brain plan B6 step 6; M23).

Owner documents: the P78-2 runtime design (R8: "live sign-in-prompt stop, minimal live tool_use
watch"; acceptance "s11 stops at once"; mutations M14, M23) and .cache/brain-design/PLAN.md B6
("drain stdout and stderr concurrently under their caps; live lockdown watch"). Both watches read
the bytes the drainer already holds, line by line, so they are bounded by the 5.2 caps and every
byte is scanned for a line end once:

* Sign-in prompt, for a profile with pinned ``sign_in_prompts`` (agy today): each standard error
  line is read as L0 ``brain_cli.live_stop_reason`` reads it (terminal escapes removed, the line
  stripped, leading ``error:`` prefixes dropped) and a pinned pattern that matches at its start
  stops the call at once with ``SIGN_IN_PROMPT`` (L0 ``RunnerStop.SIGN_IN_PROMPT``, which L0
  ``classify`` turns into NOT_SIGNED_IN). A signed-out agy prints its paste prompt and then
  waits with no line end (fixture s11), so the unfinished last line is read as well while it is
  at most ``PARTIAL_LINE_BYTES`` long; a longer one is read when it ends or at EOF.
* Lockdown, for claude stream-json on every kind that runs the call argv (not the frozen STATUS
  and VERSION rows): each standard output line goes through ``answer.claude_lockdown_breach``,
  and the first breach (an init event that does not prove the StructuredOutput-only lockdown, or
  a tool_use of any other tool) stops the call at once. B5 gives this stop no ``RunnerStop`` on
  purpose: L0 ``classify`` reads a breach from the bytes before any stop. So the drainer keeps
  standard output exactly up to the end of the breaching line, and the runner's classify of the
  sealed bytes returns LOCKDOWN_VIOLATION.

Lines are cut at the byte line ends (``\\n`` and ``\\r``; stream-json at ``\\n``) before escapes
are removed, so the only difference from L0 is an escape string that itself spans a line end
(L0 removes it whole). Nothing here logs, echoes or keeps output; no clock is read.
"""

import re
from dataclasses import dataclass
from typing import Final

from trader_safebox.attestd.answer import claude_lockdown_breach, strip_terminal
from trader_safebox.attestd.spawn_profile import (
    ALL_KIND_NAMES,
    SCHEMALESS_KIND_NAMES,
    LaunchProfile,
)

PARTIAL_LINE_BYTES: Final = 1024
"""An unfinished standard error line is read while it is at most this long (bounded rereads)."""
STREAM_JSON_PROVIDERS: Final = frozenset({"claude_cli"})
"""Providers whose call output is stream-json lines (L0 ``OutputKind.CLAUDE_STREAM_JSON``)."""
_ERROR_PREFIX: Final = re.compile(r"(?i)^(?:(?:api\s+)?error:\s*)+")
_LINE_END: Final = re.compile(rb"[\r\n]")


class LiveWatchError(ValueError):
    """A live watch could not be built; never echoes output bytes."""


@dataclass(frozen=True, slots=True)
class LiveWatch:
    """What one drain watches live: the pinned sign-in prompts and the claude lockdown."""

    sign_in_prompts: tuple[str, ...]
    lockdown: bool

    def __post_init__(self) -> None:
        if type(self.sign_in_prompts) is not tuple or type(self.lockdown) is not bool:
            raise LiveWatchError("invalid live watch")
        for pattern in self.sign_in_prompts:
            if type(pattern) is not str or not pattern:
                raise LiveWatchError("invalid sign-in prompt pattern")
            try:
                compiled = re.compile(pattern)
            except re.error:
                raise LiveWatchError("invalid sign-in prompt pattern") from None
            if compiled.match("") is not None:
                raise LiveWatchError("a sign-in prompt pattern matches an empty line")


def watch_for(profile: LaunchProfile, kind: str) -> LiveWatch:
    """The live watch of one call: the profile's pinned prompts; the lockdown for claude calls."""
    if type(profile) is not LaunchProfile or type(kind) is not str or kind not in ALL_KIND_NAMES:
        raise LiveWatchError("invalid live watch profile or kind")
    lockdown = profile.provider in STREAM_JSON_PROVIDERS and kind not in SCHEMALESS_KIND_NAMES
    return LiveWatch(profile.sign_in_prompts, lockdown)


class LiveScan:
    """One drain's watch over its two growing buffers (or, after the fact, over kept bytes)."""

    __slots__ = (
        "_err_checked",
        "_err_scanned",
        "_err_start",
        "_lockdown",
        "_out_scanned",
        "_out_start",
        "_patterns",
    )

    def __init__(self, watch: LiveWatch) -> None:
        if type(watch) is not LiveWatch:
            raise LiveWatchError("invalid live watch")
        watch.__post_init__()
        self._patterns = tuple(re.compile(pattern) for pattern in watch.sign_in_prompts)
        self._lockdown = watch.lockdown
        self._err_start = self._err_scanned = self._err_checked = 0
        self._out_start = self._out_scanned = 0

    def _prompt_line(self, raw: bytes | bytearray) -> bool:
        text = strip_terminal(raw.decode("utf-8", errors="replace"))
        for line in text.splitlines():
            clean = _ERROR_PREFIX.sub("", line.strip())
            if any(pattern.match(clean) for pattern in self._patterns):
                return True
        return False

    def prompt(self, data: bytes | bytearray, end: int, *, eof: bool) -> bool:
        """True once standard error ``data[:end]`` shows a pinned sign-in prompt."""
        if not self._patterns:
            return False
        while (found := _LINE_END.search(data, self._err_scanned, end)) is not None:
            line = data[self._err_start : found.start()]
            self._err_start = self._err_scanned = found.end()
            self._err_checked = 0
            if self._prompt_line(line):
                return True
        self._err_scanned = end
        partial = end - self._err_start
        if partial and partial != self._err_checked and (eof or partial <= PARTIAL_LINE_BYTES):
            self._err_checked = partial
            return self._prompt_line(data[self._err_start : end])
        return False

    def breach(self, data: bytes | bytearray, end: int, *, eof: bool) -> int | None:
        """The end of the first standard output line of ``data[:end]`` that breaches the
        lockdown (just past its ``\\n``, or ``end`` for a breaching last line at EOF), or None."""
        if not self._lockdown:
            return None
        while (newline := data.find(b"\n", self._out_scanned, end)) >= 0:
            line = data[self._out_start : newline]
            self._out_start = self._out_scanned = newline + 1
            if _breaches(line):
                return newline + 1
        self._out_scanned = end
        if eof and self._out_start < end and _breaches(data[self._out_start : end]):
            return end
        return None


def _breaches(raw: bytes | bytearray) -> bool:
    text = raw.decode("utf-8", errors="replace")
    return any(claude_lockdown_breach(line) for line in text.splitlines())
