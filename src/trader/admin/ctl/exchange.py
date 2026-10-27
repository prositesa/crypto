"""The ``exchange`` command group: ``ping`` (public, no key) and ``status`` (stored key, read only).

Owner document: research/binance.md BX-DC-13 and BX-DC-14 (what the preflight checks),
    DEPLOYMENT_DESKTOP.md DP-W2 (the user creates the key), DP-W10 and 8.3 (name, measured
    value and fix), SECURITY.md SC-D03 and section 12 (hidden prompt; nothing secret is printed),
    ARCHITECTURE.md AR-P-02 and AR-R-01.
Filled in: Phase 2 (AR-P-02); the key model wording was added in the Phase 2 follow-up of
    2026-10-10 (answer "Key model 2026-10-10"); the Linux port (task L5, 2026-10-15) rewrote the
    instructions for the router container.

WHAT YOU RUN (the USER, inside the router container, as root at RouterOS ``/container/shell``;
the product is Linux only since 2026-10-15). ``trader-vault`` and ``trader-ctl`` are the root-only
wrappers of the image (Linux port plan, section 0 and task L9): they run
``python -I -m trader.admin.vault`` and ``python -I -m trader.admin.ctl`` of the current release as
the core account and hand them the vault key, so the key never reaches the trader account where
the AI tools run. The encrypted vault and the wrappers arrive with Linux port tasks L6 and L9;
until then no command below runs with a key. An agent has no key and makes no authenticated call;
every command below that touches your key is yours to run::

    # 1. Make a key pair here. The private key goes into the encrypted vault and is never shown;
    #    the PUBLIC key is printed (it is not a secret). Copy it from the terminal window. The
    #    label "binance_read" is only the default name; with a single-key model it names the
    #    one key.
    trader-vault key generate binance_read

    # 2. In Binance (API Management) create a self-generated (Ed25519) API key and paste the
    #    public key. Which permissions to tick depends on the key model, the configuration key
    #    "sec.exchange_key.model" (SECURITY SC-D03). Until the stored configuration is read
    #    (Phase 5) the model in force is the default, SINGLE_KEY_FULL_TRADING, and there is
    #    deliberately no command-line switch for it:
    #      SINGLE_KEY_FULL_TRADING (the default; your decision of 2026-10-10): ONE key that keeps
    #        every trading permission you chose (Enable Reading, Enable Futures, Spot and Margin
    #        trading, Margin, Universal Transfer). Withdrawals and internal transfer must stay
    #        OFF, and so must portfolio margin. Each trading permission that is on is a WARN, and
    #        so is Enable Futures when it is off (the product trades futures only), and so is the
    #        key model itself: any process that can read the Vault can place orders at the
    #        exchange once an order path exists. The software live lock still refuses every
    #        order. Options and FIX API trading are named by no decision of yours: each one that
    #        is on is a WARN, to be seen and decided.
    #      SINGLE_KEY_FUTURES: ONE key with Enable Reading and Enable Futures; Spot and Margin
    #        trading, Margin, Universal Transfer, Options and FIX API trading must be OFF (a FAIL
    #        otherwise).
    #      SEPARATE_READ_TRADE (the original design): a READ key with "Enable Reading" ONLY: no
    #        futures trading, no withdrawals, no transfers. A READ key with the futures permission
    #        on is a FAIL of "exchange status" (SC-D03 (2): a read key reads only).
    #    Binance then shows an API key id. Under every model a withdrawal, internal transfer or
    #    portfolio margin permission that is on is a FAIL.

    # 3. Store that id with the key pair. It is typed at a hidden prompt (twice) and never shown.
    trader-vault key set-id binance_read

    # 4. Check what you have stored (labels, status, public-key fingerprints; no secret is read).
    trader-vault key list

    # 5. Public ping: server time, clock offset, exchange info checked against the live order
    #    books. Sends no key, signs nothing. About 12 GET requests: 1 time, a clock round of 1
    #    warm-up and 8 time probes (one kept connection, the warm-up is never a sample), 1
    #    exchangeInfo (about 1.1 MB) and 1 bookTicker for all symbols (weight 5). The listing is
    #    judged by the book, not by the stamp inside it (check PING.exchange_info).
    #    "--clock-samples N" lowers the probes of the clock round.
    trader-ctl exchange ping

    # 6. Read-only status with your stored key: clock, account modes, balances, positions, working
    #    orders of both stores, margin type (information only, CROSSED or ISOLATED, nothing to
    #    change: the program sets it itself in Phase 5) and leverage, key restrictions, the
    #    SQLite grade, whether the exchange has locked trading on the account (apiTradingStatus),
    #    whether the COIN-M side is flat (two reads on the COIN-M host, dapi: position mode is
    #    shared with USD-M), and the list of what could NOT be verified. Name the symbols you will
    #    trade. It costs about 177 of the 2400 request weight per minute, one pool for USD-M and
    #    COIN-M (a warm-up and 8 time probes, then accountConfig 5, balance 5, account 5,
    #    positionRisk 5, openOrders 40 and openAlgoOrders 40 without a symbol, symbolConfig 5,
    #    apiTradingStatus 10, apiRestrictions 1, then the public listing check: time 1,
    #    exchangeInfo 1, bookTicker 5, then the COIN-M side: openOrders 40 and positionRisk 5); run
    #    it by hand, not in a loop.
    trader-ctl exchange status --symbols BTCUSDT,ETHUSDT

``exchange status`` reads the key ``binance_read`` unless ``--key LABEL`` names another. The key
model in force is printed at the top of the report and decides how the permission flags are judged
(under a single-key model the report also carries ``BX-DC-14.key_model``, a WARN that no option
removes). It prints each check with PASS, WARN, FAIL or UNKNOWN, what was observed, what is
required and the fix. It sends GET requests only: it places no order and changes no setting. If
Binance refuses the signature (for example ``-1022`` or ``-2015``) the report says so under the
probe BX-PROBE-14; that answer is the point of the first signed read. If the exchange limits or
bans the IP address (HTTP 429 or 418) the report ends with the time before which not to run any
command again; a new run starts with no memory of the ban, so only you can hold off (SAFE-03).

WHO MAY RUN IT. ``exchange status`` signs with your key and calls the real exchange, so it runs
only at an interactive console: standard input and output must both be a terminal, or it exits 4
before it looks at the key. The typed confirmations of ``key delete`` and ``secret delete`` need the
same. This is a guard against an accidental run (an agent's shell, a script, a pipe), NOT a
security boundary: anything with a pseudo-terminal passes the test (SAFE-01). The boundary is the
account: the vault key reaches only root and the core account, and the trader account, where the
AI tools run, can run neither wrapper. ``exchange ping`` sends no key and needs no console. To keep
a report, copy it from the terminal window.

Exit codes (``trader.admin.ctl.exit_codes``): 0 only when every check is PASS or WARN; 1 a check
FAILED; 2 usage; 3 nothing failed but a check is UNKNOWN; 4 the command could not run (key not
ready, Vault unavailable, adapter not buildable, no interactive console). The leverage cap
(``BX-DC-13.leverage_cap``, Phase 4 plan R13) judges OPEN positions only, against the caps of the
limit set (``effective_leverage_caps``): a FAIL (exit 1) only for an open position above the cap of
its family; the leverage of a flat symbol is information, never a verdict, and nothing asks you to
change it (the program sets it itself, Phase 5). ``--max-leverage N`` replaces the limit set's
caps with one cap for every family. ``apiTradingStatus`` is read and judged: a lock or a planned
recovery time ahead is a FAIL (exit 1), an unreadable answer is UNKNOWN. So is the COIN-M side
(``BX-DC-13.coinm_flat``): two signed reads on the COIN-M host, PASS when it holds no position and
no working order, FAIL (exit 1) when it holds either, UNKNOWN when the host refuses the key or the
read fails; the probe BX-PROBE-23 records whether that host answered a signed read made with your
key (that your key may read COIN-M is answered by this very read). A WARN passes (it does not
change the exit code), and the result names every WARN. The margin type is information: a CROSSED
account does not produce exit 1 by itself (``BX-DC-13.margin_type`` is UNKNOWN, exit 3, only when
a type was not read).

The commands are written against ``ExchangeWiring`` and the ``ExchangeAdapter`` Protocol only; the
adapter they use is wrapped in ``ReadOnlyAdapterView``, which has no method that writes.
"""

import asyncio
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Final

from pydantic import ValidationError

from trader.adapters.base.readonly import ReadOnlyAdapterView
from trader.admin.ctl.exit_codes import EXIT_NOT_RUN, EXIT_USAGE, exit_code_for
from trader.admin.ctl.preflight import StatusOptions, run_exchange_status, run_public_probe
from trader.admin.ctl.preflight.checks import LeverageCaps
from trader.admin.ctl.preflight.report import ConfiguredStatusOptions
from trader.admin.ctl.real_wiring import ConfigValues, RegistryDefaults
from trader.admin.ctl.render import ping_report_lines, safe_text, status_report_lines
from trader.admin.ctl.wiring import ExchangeWiring, KeyNotReadyError
from trader.admin.vault.commands import CommandContext, UsageError
from trader.admin.vault.errors import VaultError
from trader.admin.vault.keypairs import validate_label
from trader.config.keys import (
    FAMILY_MAX_LEVERAGE_KEYS,
    RISK_FAMILIES,
    RISK_MAX_LEVERAGE,
    family_limit_name,
)
from trader_domain.clock import MAX_SAMPLE_COUNT
from trader_domain.guard_wire import CeilingKey, CeilingView
from trader_domain.risk_ports import CeilingSource, GuardUnavailable

GROUP: Final = "exchange"
COMMAND_PING: Final = "ping"
COMMAND_STATUS: Final = "status"
DEFAULT_KEY_LABEL: Final = "binance_read"
"""The label the Phase 2 instructions use for the key (``key generate binance_read``)."""
STATUS_ACTION: Final = (
    "exchange status signs requests with your key and sends them to the real exchange"
)
"""Starts the refusal printed when ``exchange status`` is not run at an interactive console."""

FLAG_KEY: Final = "--key"
FLAG_SYMBOLS: Final = "--symbols"
FLAG_MAX_LEVERAGE: Final = "--max-leverage"
FLAG_CLOCK_SAMPLES: Final = "--clock-samples"
_STATUS_FLAGS: Final = frozenset({FLAG_KEY, FLAG_SYMBOLS, FLAG_MAX_LEVERAGE})
_PING_FLAGS: Final = frozenset({FLAG_CLOCK_SAMPLES})
_CLOCK_SAMPLES_PATTERN: Final = r"[0-9]{1,3}"
# Upper case ASCII letters, digits, underscore and the CJK ideographs U+3400-U+4DBF and
# U+4E00-U+9FFF: Binance lists USD-M perpetuals named in Chinese (BX-ENV-07; the multi-venue
# plan's ADDENDUM on non-ASCII symbols, task MV0: accepted, never silently refused).
_SYMBOL_PATTERN: Final = r"[A-Z0-9_\u3400-\u4DBF\u4E00-\u9FFF]{2,40}"
_LEVERAGE_PATTERN: Final = r"[0-9]{1,4}"
_SYMBOL_SEPARATOR: Final = ","
USAGE_COLUMN: Final = 28
OFFLINE_CEILING_LEVERAGE: Final = 50
"""His LEVERAGE ceiling as the core's offline copy holds it: the value of the offline ceiling view
of ``trader.risk.paper_guard``. ``exchange status`` judges with it while no mirror of the safe box
can be read (SI9 builds that client); ``mirrored_leverage_caps`` reads the mirror (Phase 4 plan R13
under AMENDMENT 8: "the leverage ceiling value comes from the mirror"). A test pins it to that
view."""
LIMIT_SET_SOURCE: Final = "the limit set, offline ceiling copy"
"""How the report names the caps of ``effective_leverage_caps``."""
MIRROR_SOURCE: Final = "the limit set, safe-box ceiling version {version}"
"""How the report names the caps of ``mirrored_leverage_caps``, with the version of the view."""
_FAMILY_LEVERAGE_LIMIT: Final = "max_leverage"


@dataclass(frozen=True, slots=True)
class PingArguments:
    """The parsed arguments of ``exchange ping``. ``clock_samples`` None keeps the default."""

    clock_samples: int | None


@dataclass(frozen=True, slots=True)
class StatusArguments:
    """The parsed arguments of ``exchange status``."""

    label: str
    options: StatusOptions


def usage_lines() -> tuple[str, ...]:
    """The ``exchange`` commands, for a usage message."""
    pad = " " * USAGE_COLUMN
    status = (
        f"  {GROUP} {COMMAND_STATUS} [{FLAG_KEY} LABEL] [{FLAG_SYMBOLS} S1,S2] "
        f"[{FLAG_MAX_LEVERAGE} N]"
    )
    return (
        f"  {GROUP} {COMMAND_PING} [{FLAG_CLOCK_SAMPLES} N]",
        pad + "public server time, clock offset, exchange info against the live book (no key)",
        status,
        pad + "read-only status with the stored key (it only reads); needs an interactive console;",
        pad + "exit 0 only if every check passes; open positions are judged against the limit",
        pad + "set's leverage caps, or against N for every family with --max-leverage N",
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


def _symbols(text: str) -> tuple[str, ...]:
    names = tuple(part.strip().upper() for part in text.split(_SYMBOL_SEPARATOR))
    if not names or any(re.fullmatch(_SYMBOL_PATTERN, name) is None for name in names):
        raise UsageError
    return names


def _leverage(text: str) -> int:
    if re.fullmatch(_LEVERAGE_PATTERN, text.strip()) is None:
        raise UsageError
    return int(text.strip())


def _leverage_caps(config: ConfigValues | None, ceiling: int, source: str) -> LeverageCaps:
    values = RegistryDefaults() if config is None else config
    by_name = {key.name: key for key in FAMILY_MAX_LEVERAGE_KEYS}
    return LeverageCaps(
        global_cap=min(values.get(RISK_MAX_LEVERAGE), ceiling),
        family_caps={
            family: values.get(by_name[family_limit_name(family, _FAMILY_LEVERAGE_LIMIT)])
            for family in RISK_FAMILIES
        },
        source=source,
    )


def effective_leverage_caps(config: ConfigValues | None = None) -> LeverageCaps:
    """The leverage caps of the effective limit set (Phase 4 plan R13; lead decision D11).

    A family's cap is min(``risk.limits.family.<family>.max_leverage``, the global cap), and the
    global cap is min(``risk.limits.max_leverage``, his LEVERAGE ceiling): a ceiling only bounds,
    it never raises a core number. The numbers come from ``config`` (default: the registry, the
    values in force until Phase 5 stores rows) and the offline ceiling copy
    (``OFFLINE_CEILING_LEVERAGE``), labelled ``LIMIT_SET_SOURCE``.

    Raises:
        ConfigError: a key has no value.
    """
    return _leverage_caps(config, OFFLINE_CEILING_LEVERAGE, LIMIT_SET_SOURCE)


def mirrored_leverage_caps(
    ceilings: CeilingSource, config: ConfigValues | None = None
) -> LeverageCaps | None:
    """The caps of ``effective_leverage_caps`` with his LEVERAGE ceiling read from the mirror.

    Phase 4 plan R13 under AMENDMENT 8 (M1): the leverage ceiling value comes from the mirror of
    his safe box, read through ``CeilingSource``, the port the risk engine reads LIVE ceilings
    with. None when the mirror cannot be read (``GuardUnavailable``, an answer that is not a
    ``CeilingView``, a LEVERAGE that is not a whole number of at least 1): the cap is then not
    known, the caller hands no caps and the check is UNKNOWN, because M1 keeps the offline copy
    for BACKTEST, SIMULATION, dry runs, fixtures and PAPER, never for the real account.
    ``exchange status`` has no mirror to hand in before SI9's client exists, so it judges with
    ``effective_leverage_caps``.

    Raises:
        ConfigError: a key has no value.
    """
    try:
        view = ceilings.ceilings()
    except GuardUnavailable:
        return None
    if type(view) is not CeilingView:
        return None
    leverage = view.values[CeilingKey.LEVERAGE]
    if (
        type(leverage) is not Decimal
        or not leverage.is_finite()
        or leverage != leverage.to_integral_value()
        or leverage < 1
    ):
        return None
    return _leverage_caps(config, int(leverage), MIRROR_SOURCE.format(version=view.version))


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


def parse_status_arguments(args: Sequence[str]) -> StatusArguments:
    """Parse the arguments of ``exchange status``. Nothing typed is ever echoed back.

    Raises:
        UsageError: unknown or repeated flag, missing value, or a value of the wrong shape.
    """
    values = _flag_values(args, _STATUS_FLAGS)
    try:
        label = validate_label(values.get(FLAG_KEY, DEFAULT_KEY_LABEL))
        symbols = _symbols(values[FLAG_SYMBOLS]) if FLAG_SYMBOLS in values else ()
        leverage = _leverage(values[FLAG_MAX_LEVERAGE]) if FLAG_MAX_LEVERAGE in values else None
        options = StatusOptions(symbols=symbols, max_leverage=leverage)
    except (ValueError, ValidationError):
        # InvalidNameError (a bad label) is a ValueError; so is a pydantic ValidationError.
        raise UsageError from None
    return StatusArguments(label=label, options=options)


# --- the two commands -------------------------------------------------------------------------


def _ping(ctx: CommandContext, wiring: ExchangeWiring, arguments: PingArguments) -> int:
    async def go() -> int:
        adapter = ReadOnlyAdapterView(wiring.public_adapter(clock_samples=arguments.clock_samples))
        run = await run_public_probe(adapter, ctx.clock)
        code = exit_code_for(run.report)
        for line in ping_report_lines(run):
            ctx.out.line(line)
        return code

    return asyncio.run(go())


def _status(ctx: CommandContext, wiring: ExchangeWiring, arguments: StatusArguments) -> int:
    # First of all, before the key is even looked at: this command signs with the user's key and
    # sends the requests to the real exchange, so a person must be at the console (SAFE-01).
    ctx.console.require_interactive(STATUS_ACTION)
    key = wiring.read_key(arguments.label)
    ctx.masker.add(key.api_key_id)
    key_model = wiring.key_model()
    options = arguments.options
    if options.max_leverage is None:
        # Without the flag the caps come from the effective limit set (R13); the flag still wins.
        options = ConfiguredStatusOptions(
            symbols=options.symbols, leverage_caps=effective_leverage_caps()
        )

    async def go() -> int:
        adapter = ReadOnlyAdapterView(wiring.read_adapter(arguments.label))
        run = await run_exchange_status(adapter, ctx.clock, options, wiring.sqlite_grade, key_model)
        code = exit_code_for(run.report)
        for line in status_report_lines(run, key):
            ctx.out.line(line)
        return code

    return asyncio.run(go())


# --- dispatch ---------------------------------------------------------------------------------


def _not_run(ctx: CommandContext, text: str) -> int:
    ctx.err.line(f"error: {safe_text(text)}")
    return EXIT_NOT_RUN


def _guarded(ctx: CommandContext, action: Callable[[], int]) -> int:
    """Run ``action``; turn every ordinary failure into a message and an exit code."""
    try:
        return action()
    except (KeyNotReadyError, VaultError) as error:
        # Both families write their messages to be printed (no value, no library text).
        return _not_run(ctx, str(error))
    except KeyboardInterrupt:
        return _not_run(ctx, "interrupted; nothing was changed")
    except Exception as error:  # noqa: BLE001
        # The boundary of the command: the text of an unexpected exception could carry a URL or
        # a value, so only its type name is shown.
        return _not_run(ctx, f"unexpected {type(error).__name__}; no detail is shown")


def _plan(ctx: CommandContext, wiring: ExchangeWiring, args: Sequence[str]) -> Callable[[], int]:
    """The action that ``args`` ask for, with its arguments already checked.

    Raises:
        UsageError: no such command, or the arguments do not fit it.
    """
    command, rest = (args[0], args[1:]) if args else ("", ())
    if command == COMMAND_PING:
        ping_arguments = parse_ping_arguments(rest)
        return lambda: _ping(ctx, wiring, ping_arguments)
    if command == COMMAND_STATUS:
        arguments = parse_status_arguments(rest)
        return lambda: _status(ctx, wiring, arguments)
    raise UsageError


def run_exchange(ctx: CommandContext, wiring: ExchangeWiring, args: Sequence[str]) -> int:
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
