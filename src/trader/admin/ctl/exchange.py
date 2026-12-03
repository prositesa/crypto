"""The ``exchange`` command group: ``ping`` (public, no key).

Owner document: research/binance.md BX-DC-13 and BX-DC-14 (what the preflight checks),
    DEPLOYMENT_DESKTOP.md DP-W10 and 8.3 (name, measured value and fix), SECURITY.md section 12
    (nothing secret is printed), ARCHITECTURE.md AR-P-02 and AR-R-01.
Filled in: Phase 2 (AR-P-02); the Linux port (task L5, 2026-10-15) rewrote the instructions for the
    router container. Phase 6 (P6R-08, SI9 single key custody; si-design ADDENDUM PHASE-1-4-GAPS
    item 1, the approved P6S-23 choice) retired ``exchange status``: its account, apiRestrictions
    and apiTradingStatus reads were signed with a key held by the Core vault, and Core now holds no
    key, vault or signing path. Exchange keys live only in the SafeBox (trader-sbox).

WHAT YOU RUN (the USER, inside the router container, as root at RouterOS ``/container/shell``).
``trader-ctl`` is the root-only wrapper of the image; it runs ``python -I -m trader.admin.ctl`` of
the current release with no key descriptor::

    # Public ping: server time, clock offset, exchange info checked against the live order
    #    books. Sends no key, signs nothing. About 12 GET requests: 1 time, a clock round of 1
    #    warm-up and 8 time probes (one kept connection, the warm-up is never a sample), 1
    #    exchangeInfo (about 1.1 MB) and 1 bookTicker for all symbols (weight 5). The listing is
    #    judged by the book, not by the stamp inside it (check PING.exchange_info).
    #    "--clock-samples N" lowers the probes of the clock round.
    trader-ctl exchange ping

It prints each check with PASS, WARN, FAIL or UNKNOWN, what was observed, what is required and the
fix. It sends GET requests only: it places no order and changes no setting. If the exchange limits
or bans the IP address (HTTP 429 or 418) the report ends with the time before which not to run any
command again; a new run starts with no memory of the ban, so only you can hold off (SAFE-03). It
needs no console. To keep a report, copy it from the terminal window.

Exit codes (``trader.admin.ctl.exit_codes``): 0 only when every check is PASS or WARN; 1 a check
FAILED; 2 usage; 3 nothing failed but a check is UNKNOWN; 4 the command could not run (adapter not
buildable, an unexpected fault).

The command is written against ``ExchangeWiring`` and the ``ExchangeAdapter`` Protocol only; the
adapter it uses is wrapped in ``ReadOnlyAdapterView``, which has no method that writes.
"""

import asyncio
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Final, TextIO

from trader.adapters.base.readonly import ReadOnlyAdapterView
from trader.admin.ctl.exit_codes import EXIT_NOT_RUN, EXIT_USAGE, exit_code_for
from trader.admin.ctl.output import LineSink, StreamSink
from trader.admin.ctl.preflight import run_public_probe
from trader.admin.ctl.render import ping_report_lines, safe_text
from trader.admin.ctl.wiring import ExchangeWiring
from trader_domain.clock import MAX_SAMPLE_COUNT, Clock

GROUP: Final = "exchange"
COMMAND_PING: Final = "ping"

FLAG_CLOCK_SAMPLES: Final = "--clock-samples"
_PING_FLAGS: Final = frozenset({FLAG_CLOCK_SAMPLES})
_CLOCK_SAMPLES_PATTERN: Final = r"[0-9]{1,3}"
USAGE_COLUMN: Final = 28


class UsageError(Exception):
    """The arguments do not fit the command. Carries no text: nothing typed is echoed."""


@dataclass(frozen=True, slots=True, kw_only=True)
class ExchangeContext:
    """What an ``exchange`` handler may use: a clock and two masked output streams. No key."""

    clock: Clock
    out: LineSink
    err: LineSink

    @classmethod
    def create(cls, clock: Clock, stdout: TextIO, stderr: TextIO) -> "ExchangeContext":
        """A context over two public text streams with the neutral PEM redaction."""
        return cls(clock=clock, out=StreamSink(stdout), err=StreamSink(stderr))


@dataclass(frozen=True, slots=True)
class PingArguments:
    """The parsed arguments of ``exchange ping``. ``clock_samples`` None keeps the default."""

    clock_samples: int | None


def usage_lines() -> tuple[str, ...]:
    """The ``exchange`` commands, for a usage message."""
    pad = " " * USAGE_COLUMN
    return (
        f"  {GROUP} {COMMAND_PING} [{FLAG_CLOCK_SAMPLES} N]",
        pad + "public server time, clock offset, exchange info against the live book (no key)",
    )


def _flag_values(args: Sequence[str], allowed: frozenset[str]) -> dict[str, str]:
    """``--name value`` or ``--name=value`` pairs. Unknown or repeated flags are a usage error."""
    found: dict[str, str] = {}
    index = 0
    while index < len(args):
        name, equals, inline = args[index].partition("=")
        if name not in allowed or name in found:
            raise UsageError
        if equals:
            found[name] = inline
        else:
            index += 1
            if index >= len(args):
                raise UsageError
            found[name] = args[index]
        index += 1
    return found


def parse_ping_arguments(args: Sequence[str]) -> PingArguments:
    """Parse the arguments of ``exchange ping``. Nothing typed is ever echoed back.

    Raises:
        UsageError: unknown or repeated flag, missing value, or a count outside 1 to 64.
    """
    values = _flag_values(args, _PING_FLAGS)
    if FLAG_CLOCK_SAMPLES not in values:
        return PingArguments(clock_samples=None)
    text = values[FLAG_CLOCK_SAMPLES].strip()
    if re.fullmatch(_CLOCK_SAMPLES_PATTERN, text) is None or not 1 <= int(text) <= MAX_SAMPLE_COUNT:
        raise UsageError
    return PingArguments(clock_samples=int(text))


# --- the command ------------------------------------------------------------------------------


def _ping(ctx: ExchangeContext, wiring: ExchangeWiring, arguments: PingArguments) -> int:
    async def go() -> int:
        adapter = ReadOnlyAdapterView(wiring.public_adapter(clock_samples=arguments.clock_samples))
        run = await run_public_probe(adapter, ctx.clock)
        code = exit_code_for(run.report)
        for line in ping_report_lines(run):
            ctx.out.line(line)
        return code

    return asyncio.run(go())


# --- dispatch ---------------------------------------------------------------------------------


def _not_run(ctx: ExchangeContext, text: str) -> int:
    ctx.err.line(f"error: {safe_text(text)}")
    return EXIT_NOT_RUN


def _guarded(ctx: ExchangeContext, action: Callable[[], int]) -> int:
    """Run ``action``; turn every ordinary failure into a message and an exit code."""
    try:
        return action()
    except KeyboardInterrupt:
        return _not_run(ctx, "interrupted; nothing was changed")
    except Exception as error:  # noqa: BLE001
        # The boundary of the command: the text of an unexpected exception could carry a URL or
        # a value, so only its type name is shown.
        return _not_run(ctx, f"unexpected {type(error).__name__}; no detail is shown")


def _plan(ctx: ExchangeContext, wiring: ExchangeWiring, args: Sequence[str]) -> Callable[[], int]:
    """The action that ``args`` ask for, with its arguments already checked.

    Raises:
        UsageError: no such command (the retired ``status`` included), or the arguments do not
            fit it.
    """
    command, rest = (args[0], args[1:]) if args else ("", ())
    if command == COMMAND_PING:
        ping_arguments = parse_ping_arguments(rest)
        return lambda: _ping(ctx, wiring, ping_arguments)
    raise UsageError


def run_exchange(ctx: ExchangeContext, wiring: ExchangeWiring, args: Sequence[str]) -> int:
    """Run ``exchange <command> ...`` (``args`` are the words after ``exchange``).

    Returns the exit code of ``trader.admin.ctl.exit_codes``. A usage error prints the usage to
    stderr and returns 2 without touching the wiring.
    """
    try:
        action = _plan(ctx, wiring, args)
    except UsageError:
        for line in usage_lines():
            ctx.err.line(line)
        return EXIT_USAGE
    return _guarded(ctx, action)
