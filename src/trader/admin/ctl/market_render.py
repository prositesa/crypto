"""Plain-text rendering of the ``market`` commands: the universe and the market check.

Owner document: DEPLOYMENT_DESKTOP.md 8.3 (every failure prints the check name, the measured value
    and the fix), MARKET_INTELLIGENCE.md section 11 (what is judged), research/binance.md BX-RL-03
    (a 429 or a 418 asks for a wait); the Phase 3 design of 2026-10-10 (task T16: ASCII only, width
    100, at most 25 rows, "not read" for unread facts).
Filled in: Phase 3 (AR-P-03), READ SIDE ONLY.

Rules of this module (the rules of ``render``, which it uses):

* Pure: it takes finished facts and reports and returns lines. It reads no clock, no file, no
  network and no Vault, and holds no secret (there is none in public market data).
* ASCII only. The console of this PC uses a legacy code page and five TRADING symbols are Chinese
  (BX-ENV-07): every line goes through ``render.finish`` (``safe_text``), which turns a character
  outside ASCII into a backslash escape and a control character into ``?``.
* A table shows at most ``MAX_ROWS`` rows and then "... and N more" (``--all`` lifts the limit of
  the symbol table). A fact that was not read is "not read", never "none" or zero.
* A line is at most ``LINE_WIDTH`` characters: a long sentence is wrapped, a long table row loses
  the end of its note.
"""

import textwrap
from collections import Counter
from collections.abc import Iterable, Sequence
from types import MappingProxyType
from typing import Any, Final

from trader.adapters.binance.budget import BAN_MAXIMUM_S, BAN_MINIMUM_S, THROTTLE_DEFAULT_S
from trader.admin.ctl.exit_codes import EXIT_OK, EXIT_UNVERIFIED, exit_code_for
from trader.admin.ctl.marketcheck.checks_listing import (
    FAMILY_GROUPS,
    book_tickers_of,
    exchange_info_of,
)
from trader.admin.ctl.marketcheck.common import input_of
from trader.admin.ctl.marketcheck.facts import ConnectionFacts, MarketFacts, RestRead
from trader.admin.ctl.preflight.checks import cross_check_listing
from trader.admin.ctl.preflight.model import CheckStatus, PreflightReport
from trader.admin.ctl.render import (
    INDENT,
    LINE_WIDTH,
    MAX_ROWS,
    NOT_READ,
    TIME_FORMAT,
    check_lines,
    finish,
    not_verified_lines,
    safe_text,
)
from trader.marketdata.health import RestPoolHealth
from trader.marketdata.session import HubDiagnostics
from trader_domain.clock import NS_PER_MS, NS_PER_S, OffsetEstimate, utc_datetime_from_ns
from trader_domain.contract_family import ContractFamily, ContractRecord, ContractVenue
from trader_domain.market_models import BookTopBatch, Listing
from trader_domain.market_ports import MarketRestFault
from trader_domain.market_quality import (
    DataState,
    GlobalVerdict,
    InputKind,
    InputVerdict,
    SymbolVerdict,
)

LABEL_WIDTH: Final = 8
"""Width of the label column of the block heads (``CLOCK``, ``FEEDS``, ...)."""
LINK_WIDTH: Final = 16
PHASE_WIDTH: Final = 12
FRAME_AGE_WIDTH: Final = 10
SYMBOL_WIDTH: Final = 18
STATE_WIDTH: Final = 12
AGE_WIDTH: Final = 8
FAMILY_WIDTH: Final = 4
BOOK_WIDTH: Final = 14
CANDLE_WIDTH: Final = 8
DEVIATION_WIDTH: Final = 7
NOTE_REASONS: Final = 2
"""Rule ids shown in the note of a symbol row."""
CENTI_PER_UNIT: Final = 100
"""``deviation_cbps`` is in hundredths of a basis point."""
MS_PER_S: Final = 1000
BYTES_PER_KB: Final = 1000
NAMES_SHOWN: Final = 12
"""Symbol names a one-line list shows before "and N more"."""
POOL_PERCENT: Final = 100
HTTP_THROTTLED: Final = 429
HTTP_BANNED: Final = 418
NONE_TEXT: Final = "-"
_FAMILY_SHORT: Final = MappingProxyType(
    {
        ContractFamily.CRYPTO_PERPETUAL: "PERP",
        ContractFamily.QUARTERLY_DELIVERY: "QRT",
        ContractFamily.TRADIFI_PERPETUAL: "TFI",
        ContractFamily.COIN_M_PERPETUAL: "CM",
        ContractFamily.COIN_M_DELIVERY: "CMQ",
        ContractFamily.UNKNOWN: "?",
    }
)
_PASSING: Final = frozenset({DataState.FRESH, DataState.QUIET})
_COIN_M_FAMILIES: Final = frozenset(
    {ContractFamily.COIN_M_PERPETUAL, ContractFamily.COIN_M_DELIVERY}
)
_VENUES: Final = (ContractVenue.USD_M, ContractVenue.COIN_M)


# --- small helpers -------------------------------------------------------------------------------


def wrapped(text: str, *, indent: str = INDENT, hanging: str | None = None) -> list[str]:
    """``text`` wrapped to the line width, the first line after ``indent``."""
    lines = textwrap.wrap(
        text,
        width=LINE_WIDTH,
        initial_indent=indent,
        subsequent_indent=indent if hanging is None else hanging,
        break_long_words=True,
        break_on_hyphens=False,
    )
    return lines or [indent.rstrip()]


def labelled(label: str, text: str) -> list[str]:
    """A block head: ``LABEL   text``, wrapped under the text."""
    return wrapped(text, indent=label.ljust(LABEL_WIDTH), hanging=" " * LABEL_WIDTH)


def more_rows(shown: int, total: int) -> list[str]:
    extra = total - shown
    return [f"{INDENT}... and {extra} more"] if extra > 0 else []


def names_text(names: Sequence[str], limit: int = NAMES_SHOWN) -> str:
    """Comma-joined names as ASCII, at most ``limit``, then "and N more"; "none" for no name.

    The escapes are made HERE, before a line is wrapped or cut, so that the width of a line is the
    width it is printed with.
    """
    if not names:
        return "none"
    text = ", ".join(safe_text(name) for name in names[:limit])
    return text if len(names) <= limit else f"{text} and {len(names) - limit} more"


def seconds_text(milliseconds: int | None) -> str:
    """An age in milliseconds as seconds with two decimals, or ``-`` when it was not seen."""
    if milliseconds is None:
        return NONE_TEXT
    return f"{milliseconds / MS_PER_S:.2f} s"


def utc_text(utc_ns: int) -> str:
    return utc_datetime_from_ns(utc_ns).strftime(TIME_FORMAT)


def fit_line(line: str) -> str:
    """``line`` cut to the line width (the end of a note is the part that may be lost)."""
    return line if len(line) <= LINE_WIDTH else line[: LINE_WIDTH - 3] + "..."


def _counts_text(counts: Counter[str]) -> str:
    return ", ".join(f"{name} {count}" for name, count in sorted(counts.items()))


# --- the market check: the blocks ----------------------------------------------------------------


def _offset_text(estimate: OffsetEstimate | None) -> str:
    if estimate is None:
        return f"offset {NOT_READ}"
    if estimate.offset_ns is None or estimate.uncertainty_ns is None:
        reasons = ", ".join(reason.value for reason in estimate.reasons) or "no sample"
        return f"offset not usable ({reasons})  {estimate.state.value}"
    offset_ms = round(estimate.offset_ns / NS_PER_MS)
    bound_ms = round(estimate.uncertainty_ns / NS_PER_MS)
    return f"offset {offset_ms:+d} ms +/-{bound_ms} ms  {estimate.state.value}"


def _rest_rtt_text(verdict: GlobalVerdict) -> str:
    rtt = input_of(verdict.inputs, InputKind.REST_RTT)
    if rtt is None:
        return f"REST rtt {NOT_READ}"
    measured = [
        f"{name.removeprefix('rtt_').removesuffix('_ms')} {value} ms"
        for name, value in rtt.evidence
        if name.startswith("rtt_")
    ]
    return "REST rtt " + ("  ".join(measured) if measured else NOT_READ)


def clock_block(facts: MarketFacts) -> list[str]:
    """The clock offset and the REST round trips."""
    text = f"{_offset_text(facts.clock)}   {_rest_rtt_text(facts.global_verdict)}"
    return labelled("CLOCK", text)


def latency_block(facts: MarketFacts) -> list[str]:
    """The event lag of the stream and the lag of this program's own event loop."""
    lag, loop = facts.health.lag, facts.health.loop_lag
    if lag is None or lag.p50 is None or lag.p95 is None:
        lag_text = f"lag {NOT_READ}"
    else:
        lag_text = f"lag p50 {lag.p50:.0f} ms  p95 {lag.p95:.0f} ms  (n {lag.n})"
    if loop is None or loop.p99 is None:
        loop_text = f"loop lag {NOT_READ}"
    else:
        loop_text = f"loop lag p99 {loop.p99:.0f} ms"
    return labelled("LATENCY", f"{lag_text}   {loop_text}")


def global_block(facts: MarketFacts) -> list[str]:
    """The verdict of the feed as a whole and whether the entry gate is open."""
    verdict = facts.global_verdict
    gate = "OPEN" if verdict.allows_entries else "CLOSED"
    parts = [f"{verdict.state.value}  entry gate {gate}"]
    if verdict.reasons:
        parts.append("reasons: " + ", ".join(reason.value for reason in verdict.reasons))
    if verdict.ntc_codes:
        parts.append("codes: " + ", ".join(code.value for code in verdict.ntc_codes))
    return labelled("GLOBAL", "   ".join(parts))


def watch_block(facts: MarketFacts) -> list[str]:
    """The watch set, every symbol the hub refused and every reference role it could not fill."""
    watch = facts.watch
    lines = labelled("WATCH", f"{len(watch.watched)} symbols: {names_text(watch.watched)}")
    refusals = (
        ("refused, not listed", watch.unknown),
        ("not watched, listing not read", watch.unread),
        ("refused, not TRADING", watch.not_trading),
        ("refused, over the limit", watch.over_limit),
        ("no symbol found for", watch.missing_roles),
        ("ambiguous roles", watch.ambiguous_roles),
    )
    for reason, names in refusals:
        if names:
            lines += labelled("", f"{reason}: {names_text(names)}")
    return lines


def _feed_row(item: ConnectionFacts, observed_s: float) -> str:
    seconds = observed_s if observed_s > 0 else 1.0
    rate = item.window_frames / seconds
    kilobytes = item.window_bytes / seconds / BYTES_PER_KB
    return (
        f"{item.link:<{LINK_WIDTH}} {item.phase.value:<{PHASE_WIDTH}}"
        f" {rate:>8.1f} {kilobytes:>8.1f}"
        f"  {seconds_text(item.last_frame_age_ms):<{FRAME_AGE_WIDTH}}"
        f" {item.canary}"
    )


def _link_problem(item: ConnectionFacts) -> str:
    """A sentence for a link that is not healthy (empty for a link that is)."""
    notes: list[str] = []
    if item.failure is not None:
        notes.append(f"last failure {item.failure.value}: {item.failure_detail}")
    if item.reconnects_1h:
        notes.append(f"{item.reconnects_1h} reconnects in the last hour")
    if item.sequence_gaps:
        notes.append(f"{item.sequence_gaps} frames lost between the seam and the hub")
    if not item.compression:
        notes.append("deflate not negotiated")
    return "; ".join(notes)


def _rest_text(facts: MarketFacts) -> str:
    reconcile = facts.diagnostics.reconcile
    parts = [
        f"reconcile passes {reconcile.passes} (failed {reconcile.passes_failed})",
        f"gaps {reconcile.gaps}  mismatches {reconcile.mismatches}",
    ]
    pool = facts.health.rest_pool
    if pool is None:
        parts.append(f"weight {NOT_READ}")
    elif pool.limit_per_minute:
        percent = pool.used_estimate * POOL_PERCENT / pool.limit_per_minute
        parts.append(
            f"weight {pool.used_estimate} of {pool.limit_per_minute} per minute ({percent:.1f}%)"
        )
    else:
        parts.append(f"weight {pool.used_estimate} per minute")
    return "   ".join(parts)


def feeds_block(facts: MarketFacts) -> list[str]:
    """One row per WebSocket link, then the REST proofs and the weight pool."""
    head = (
        f"{'link':<{LINK_WIDTH}} {'phase':<{PHASE_WIDTH}} {'msgs/s':>8} {'KB/s':>8}"
        f"  {'last frame':<{FRAME_AGE_WIDTH}} canary"
    )
    lines = labelled("FEEDS", head)
    margin = " " * LABEL_WIDTH
    for item in facts.connections:
        lines.append(fit_line(margin + _feed_row(item, facts.observed_s)))
        problem = _link_problem(item)
        if problem:
            lines += wrapped(problem, indent=margin + INDENT)
    if not facts.connections:
        lines.append(f"{margin}no WebSocket link exists")
    return lines + labelled("REST", _rest_text(facts))


def _scored_counts(verdicts: Iterable[SymbolVerdict]) -> Counter[DataState]:
    return Counter(item.state for item in verdicts)


def states_block(facts: MarketFacts) -> list[str]:
    """How many scored symbols are in each state, and how many are EXCLUDED (never scored)."""
    counts = _scored_counts(facts.scored)
    shown = "  ".join(f"{state.value} {counts[state]}" for state in DataState)
    excluded = len(facts.verdicts) - len(facts.scored)
    return labelled("STATES", f"{shown} | EXCLUDED {excluded}")


def family_block(facts: MarketFacts) -> list[str]:
    """Per contract family: how many symbols are scored and how many are FRESH, QUIET or worse."""
    width = LABEL_WIDTH + 12
    lines = [f"{'FAMILY':<{width}} {'scored':>6} {'FRESH':>6} {'QUIET':>6} {'other':>6}"]
    for group in FAMILY_GROUPS:
        scored = [item for item in facts.scored if item.family.user_group == group]
        counts = _scored_counts(scored)
        other = len(scored) - counts[DataState.FRESH] - counts[DataState.QUIET]
        lines.append(
            f"{INDENT}{group:<{width - len(INDENT)}} {len(scored):>6}"
            f" {counts[DataState.FRESH]:>6} {counts[DataState.QUIET]:>6} {other:>6}"
        )
    return lines


def _evidence(verdict: SymbolVerdict, kind: InputKind, name: str) -> int | None:
    found = input_of(verdict.inputs, kind)
    return None if found is None else found.number(name)


def _input_state(verdict: SymbolVerdict, kind: InputKind) -> str:
    found: InputVerdict | None = input_of(verdict.inputs, kind)
    if found is None:
        return NONE_TEXT
    return "ok" if found.state in _PASSING else found.state.value.lower()


def _deviation_text(verdict: SymbolVerdict) -> str:
    centi = _evidence(verdict, InputKind.PRICE, "deviation_cbps")
    return NONE_TEXT if centi is None else f"{centi / CENTI_PER_UNIT:.1f}"


def _book_text(verdict: SymbolVerdict, diagnostics: HubDiagnostics) -> str:
    for book in diagnostics.books:
        if book.symbol == verdict.symbol and not book.standby:
            return book.state.value.lower()
    return NONE_TEXT


def _note(verdict: SymbolVerdict, *, watched: bool) -> str:
    parts = ["reference"] if watched else []
    parts.extend(reason.value for reason in verdict.reasons[:NOTE_REASONS])
    return "; ".join(parts)


def _symbol_row(verdict: SymbolVerdict, facts: MarketFacts, *, watched: bool) -> list[str]:
    """One row of the symbol table; a note that does not fit goes on a line of its own."""
    silent = seconds_text(_evidence(verdict, InputKind.BOOK_TOP, "silence_ms"))
    mark = seconds_text(_evidence(verdict, InputKind.MARK, "age_ms"))
    row = fit_line(
        f"{INDENT}{safe_text(verdict.symbol):<{SYMBOL_WIDTH}}"
        f" {_FAMILY_SHORT[verdict.family]:<{FAMILY_WIDTH}}"
        f" {verdict.state.value:<{STATE_WIDTH}} {silent:>{AGE_WIDTH}} {mark:>{AGE_WIDTH}}"
        f" {_deviation_text(verdict):>{DEVIATION_WIDTH}}"
        f" {_book_text(verdict, facts.diagnostics):<{BOOK_WIDTH}}"
        f" {_input_state(verdict, InputKind.CANDLES):<{CANDLE_WIDTH}}"
    ).rstrip()
    note = _note(verdict, watched=watched)
    if not note:
        return [row]
    if len(row) + 1 + len(note) <= LINE_WIDTH:
        return [f"{row} {note}"]
    return [row, *wrapped(note, indent=INDENT * 3)]


def symbol_rows(facts: MarketFacts, *, show_all: bool) -> list[SymbolVerdict]:
    """The rows of the symbol table: the watched symbols, then the worst of the others.

    A symbol is listed when it is watched (a reference symbol) or its state is LAGGING or worse;
    with ``show_all`` every scored symbol is listed. EXCLUDED symbols are counted in the STATES
    block and never listed. The watched ones come in watch order, the others worst first.
    """
    by_symbol = {item.symbol: item for item in facts.scored}
    watched = [by_symbol[name] for name in facts.watch.watched if name in by_symbol]
    watched_names = {item.symbol for item in watched}
    others = [
        item
        for item in facts.scored
        if item.symbol not in watched_names
        and (show_all or item.state.rank >= DataState.LAGGING.rank)
    ]
    others.sort(key=lambda item: (-item.state.rank, item.symbol))
    return [*watched, *others]


def symbols_block(facts: MarketFacts, *, show_all: bool) -> list[str]:
    """The symbol table: a header, then at most ``MAX_ROWS`` rows (all of them with ``--all``)."""
    head = (
        f"{INDENT}{'SYMBOL':<{SYMBOL_WIDTH}} {'FAM':<{FAMILY_WIDTH}} {'STATE':<{STATE_WIDTH}}"
        f" {'SILENT':>{AGE_WIDTH}} {'MARK-AGE':>{AGE_WIDTH}} {'DEV bps':>{DEVIATION_WIDTH}}"
        f" {'BOOK':<{BOOK_WIDTH}} {'CANDLE':<{CANDLE_WIDTH}} NOTE"
    )
    watched = set(facts.watch.watched)
    chosen = symbol_rows(facts, show_all=show_all)
    shown = chosen if show_all else chosen[:MAX_ROWS]
    lines = [head]
    for item in shown:
        lines += _symbol_row(item, facts, watched=item.symbol in watched)
    return lines + more_rows(len(shown), len(chosen))


def hold_off_lines(
    facts: MarketFacts, reads: Sequence[RestRead[Any]] = (), *, limited: bool = False
) -> list[str]:
    """Tell the person how long to hold off when the exchange limited or banned this IP (SAFE-03).

    A new run starts with no memory of a ban, so the only protection is this notice. It appears when
    a read of the command (``reads`` are its failed reads, beside the two books of ``facts``) or of
    the hub was answered 429 or 418, when a read was not made because of that (``limited``, or a
    book that was not attempted), or when the shared pool says it is throttled or banned.
    """
    sentences = [
        *facts.diagnostics.universe.failures,
        *facts.diagnostics.reconcile.failures,
    ]
    skipped = limited or not (facts.usdm_book.attempted and facts.coinm_book.attempted)
    return limit_notice_lines(
        sentences,
        pool=facts.health.rest_pool,
        skipped=skipped,
        created_utc_ns=facts.created_utc_ns,
        reads=(*reads, facts.usdm_book, facts.coinm_book),
    )


def _is_limit(sentence: str) -> bool:
    """True for the failure sentence of a read the exchange answered 429 or 418."""
    return sentence.startswith((MarketRestFault.BANNED.value, MarketRestFault.THROTTLED.value))


def _hold_off_s(
    reads: Sequence[RestRead[Any]], pool: RestPoolHealth | None, minimum: int
) -> tuple[int, int | None]:
    """The wait to print (seconds) and the wait the exchange's own ``Retry-After`` asked for.

    The longest of: the ``Retry-After`` of a limited read (else the documented ``minimum``), the
    wait the budget applied to such a read, and what the shared pool still holds. Bounded to the
    longest documented ban (BX-RL-03), like the Phase 2 notice.
    """
    limiting = [read for read in reads if _is_limit(read.failure)]
    asked = max((r.asked_wait_s for r in limiting if r.asked_wait_s is not None), default=None)
    known = [-(-r.retry_after_ns // NS_PER_S) for r in limiting if r.retry_after_ns is not None]
    if pool is not None:
        known += [w for w in (pool.ban_remaining_s, pool.throttle_remaining_s) if w is not None]
    seconds = max([minimum if asked is None else asked, *known])
    return min(seconds, BAN_MAXIMUM_S), asked


def limit_notice_lines(
    sentences: Sequence[str],
    *,
    pool: RestPoolHealth | None,
    skipped: bool,
    created_utc_ns: int,
    reads: Sequence[RestRead[Any]] = (),
) -> list[str]:
    """The notice of ``hold_off_lines`` from the failures of the reads of a run.

    A sentence (of ``sentences`` or of a failed read of ``reads``) that starts with ``THROTTLED``
    or ``BANNED`` means the exchange limited this IP address; ``skipped`` says that a read was not
    made because of that; ``pool`` is the shared weight pool as the hub shows it (None: not
    reported). Empty when nothing was limited. Like the Phase 2 notice (``render.wait_lines``) it
    names a UTC moment, the exchange's ``Retry-After`` when one came, and the documented minimum
    only when none did (hardening finding H6-F2: the wait used to be the minimum always). The
    moment is ``created_utc_ns`` (the report's own, never earlier than the answers) plus the wait,
    so it is never too early.
    """
    every = [*sentences, *(read.failure for read in reads)]
    banned = bool(pool and pool.banned) or any(
        text.startswith(MarketRestFault.BANNED.value) for text in every
    )
    throttled = bool(pool and pool.throttled) or any(
        text.startswith(MarketRestFault.THROTTLED.value) for text in every
    )
    if not (banned or throttled or skipped):
        return []
    if banned:
        what, status = "banned", f"HTTP {HTTP_BANNED}"
    elif throttled:
        what, status = "limited", f"HTTP {HTTP_THROTTLED}"
    else:
        what, status = "limited or banned", f"HTTP {HTTP_THROTTLED} or {HTTP_BANNED}"
    window = throttled and not banned
    minimum = THROTTLE_DEFAULT_S if window else BAN_MINIMUM_S
    seconds, asked = _hold_off_s(reads, pool, minimum)
    until = utc_datetime_from_ns(created_utc_ns + seconds * NS_PER_S).strftime(TIME_FORMAT)
    lines = ["", "WAIT BEFORE RUNNING AGAIN"]
    lines += wrapped(
        f"The exchange {what} this IP address ({status}). Do not run any command that contacts "
        f"the exchange again before {until} (a wait of {seconds} s)."
    )
    if asked is not None:
        lines += wrapped(f"The exchange asked for a wait of {asked} s (its Retry-After).")
    elif seconds > minimum:
        lines += wrapped(
            "The shared weight pool of this run still refuses every request for that long."
        )
    else:
        reason = (
            "the request-weight window is 60 s, BX-RL-01"
            if window
            else "a ban lasts from 2 minutes to 3 days, BX-RL-03"
        )
        lines += wrapped(
            f"No Retry-After of the exchange asks for longer, so {seconds} s is only a minimum "
            f"({reason}). If the next run is refused too, wait longer."
        )
    lines += wrapped(
        "This program does not remember the wait between runs: a new run starts with no ban in "
        "memory and would send requests into it."
    )
    return lines


def verdict_block(report: PreflightReport) -> list[str]:
    """The result, the exit code and the sentences that say how far the result reaches.

    A WARN passes, but a pass that hides one is not honest: the head says "PASSED with WARN" and
    names the WARN checks. UNKNOWN is never a pass.
    """
    code = exit_code_for(report)
    counts = report.counts()
    total = len(report.checks)
    summary = ", ".join(
        f"{counts[status]} {status.value}"
        for status in CheckStatus
        if counts[status] or status is CheckStatus.PASS
    )
    warned = [check.check_id for check in report.with_status(CheckStatus.WARN)]
    if code == EXIT_OK:
        passed = counts[CheckStatus.PASS] + counts[CheckStatus.WARN]
        label = "PASSED with WARN" if warned else "PASSED"
        head = f"{label}: {passed} of {total} checks passed ({summary})."
    elif code == EXIT_UNVERIFIED:
        head = (
            f"NOT VERIFIED: nothing failed, but {counts[CheckStatus.UNKNOWN]} of {total} checks "
            f"could not be verified ({summary}). UNKNOWN is never a pass."
        )
    else:
        head = f"FAILED: {counts[CheckStatus.FAIL]} of {total} checks failed ({summary})."
    lines = ["", "RESULT", *wrapped(head)]
    if warned:
        lines += wrapped(f"WARN (it passes; read its reason under CHECKS): {', '.join(warned)}.")
    lines += wrapped(f"exit code {code}")
    lines += wrapped(
        "This says only that the listed checks gave this result in this run, over this window. "
        "It is not a statement about any other moment."
    )
    if report.not_verified:
        lines += wrapped(
            f"{len(report.not_verified)} items are listed under NOT VERIFIED: this run did not "
            "establish them and they are not part of the result."
        )
    lines += wrapped(
        "This command only reads public data. It used no key, placed no order and changed "
        "nothing on the exchange or in your account."
    )
    return lines


def verdict_lines(report: PreflightReport, hold_off: Sequence[str] = ()) -> list[str]:
    """The checks, the notes of what was not verified, the hold-off notice and the result."""
    lines = ["", "CHECKS"]
    for check in report.checks:
        lines += check_lines(check)
    lines += not_verified_lines(report.not_verified)
    lines += hold_off
    lines += verdict_block(report)
    return lines


def check_report_lines(facts: MarketFacts, report: PreflightReport, *, show_all: bool) -> list[str]:
    """The full ``market check`` output after the request plan line: the blocks, then the checks."""
    moment = utc_text(report.created_utc_ns)
    lines = [
        f"MARKET CHECK {moment}  window {facts.observed_s:.0f} s  public data, no key, read only"
    ]
    lines += clock_block(facts)
    lines += latency_block(facts)
    lines += global_block(facts)
    lines += watch_block(facts)
    lines += feeds_block(facts)
    lines += states_block(facts)
    lines += family_block(facts)
    lines += symbols_block(facts, show_all=show_all)
    lines += verdict_lines(report, hold_off_lines(facts))
    return finish(lines)


# --- the universe ------------------------------------------------------------------------------


def _selected(record: ContractRecord, families: frozenset[ContractFamily]) -> bool:
    return not families or record.family in families


def _records(
    listings: Sequence[Listing], families: frozenset[ContractFamily]
) -> list[ContractRecord]:
    """The records of the listings that belong to the families asked for (all for none)."""
    return [
        record for listing in listings for record in listing.records if _selected(record, families)
    ]


def families_block(listings: Sequence[Listing], families: frozenset[ContractFamily]) -> list[str]:
    """The listed and TRADING contracts of each family, and the statuses of the others."""
    width = LABEL_WIDTH + 12
    lines = [f"{'FAMILY':<{width}} {'listed':>6} {'TRADING':>8}  other"]
    records = _records(listings, families)
    total_listed = total_trading = 0
    for group in FAMILY_GROUPS:
        members = [record for record in records if record.family.user_group == group]
        if not members:
            continue
        trading = sum(1 for record in members if record.is_trading)
        notes = []
        others = Counter(record.status_raw for record in members if not record.is_trading)
        if others:
            notes.append(_counts_text(others))
        if group == "COIN-M":
            notes.append("types: " + _counts_text(Counter(r.contract_type_raw for r in members)))
        total_listed += len(members)
        total_trading += trading
        lines.append(
            fit_line(
                f"{INDENT}{group:<{width - len(INDENT)}} {len(members):>6} {trading:>8}  "
                + "; ".join(notes)
            ).rstrip()
        )
    lines.append(f"{INDENT}{'total':<{width - len(INDENT)}} {total_listed:>6} {total_trading:>8}")
    return lines


def margin_block(listings: Sequence[Listing], families: frozenset[ContractFamily]) -> list[str]:
    """The margin asset of the TRADING contracts of each family (a few are not USDT or USDC)."""
    lines = ["MARGIN ASSETS of the TRADING contracts"]
    records = [record for record in _records(listings, families) if record.is_trading]
    for group in FAMILY_GROUPS:
        assets = Counter(
            record.margin_asset for record in records if record.family.user_group == group
        )
        if assets:
            ordered = sorted(assets.items(), key=lambda item: (-item[1], item[0]))
            lines += wrapped(f"{group}: " + ", ".join(f"{name} {count}" for name, count in ordered))
    return lines


def _expiry_text(record: ContractRecord) -> str:
    if record.delivery_ms is None:
        return f"{record.contract_type_raw}, no delivery date"
    day = utc_datetime_from_ns(record.delivery_ms * NS_PER_MS).strftime("%Y-%m-%d")
    return f"{record.contract_type_raw}, delivers {day}"


def quarterly_block(listings: Sequence[Listing], families: frozenset[ContractFamily]) -> list[str]:
    """The delivery contracts of both hosts with their expiry date."""
    records = [record for record in _records(listings, families) if record.family.is_delivery]
    if not records:
        return []
    shown = records[:MAX_ROWS]
    lines = ["QUARTERLY CONTRACTS"]
    lines += [
        f"{INDENT}{safe_text(item.symbol):<{SYMBOL_WIDTH + 4}} {_expiry_text(item)}"
        for item in shown
    ]
    return lines + more_rows(len(shown), len(records))


def coin_m_block(listing: Listing | None, families: frozenset[ContractFamily]) -> list[str]:
    """The COIN-M symbols (they are few) with their status and margin asset."""
    if listing is None or (families and not families & _COIN_M_FAMILIES):
        return []
    shown = listing.records[:MAX_ROWS]
    lines = [f"COIN-M CONTRACTS ({len(listing.records)})"]
    lines += [
        f"{INDENT}{safe_text(item.symbol):<{SYMBOL_WIDTH + 4}} {item.status_raw:<10}"
        f" margin {item.margin_asset}"
        for item in shown
    ]
    return lines + more_rows(len(shown), len(listing.records))


def non_ascii_block(listings: Sequence[Listing]) -> list[str]:
    """The symbols whose name is not ASCII (shown with escapes: the console may not print them)."""
    names = [
        record.symbol
        for listing in listings
        for record in listing.records
        if not record.symbol.isascii()
    ]
    if not names:
        return []
    text = (
        f"{len(names)} symbols have a name outside ASCII (shown with escapes): {names_text(names)}"
    )
    return wrapped(text, indent="", hanging=INDENT)


def _book_notes(
    venue: ContractVenue,
    listing: Listing | None,
    book: RestRead[BookTopBatch],
    exchange_ms: int | None,
) -> list[str]:
    """The notes of one host: rows of its book that are expired contracts or are not listed."""
    if listing is None or book.value is None:
        return []
    cross = cross_check_listing(
        exchange_info_of(listing),
        book_tickers_of(book.value),
        skipped=listing.skipped_symbols,
        exchange_ms=exchange_ms,
    )
    notes: list[str] = []
    if cross.expired:
        notes.append(
            f"{venue.value}: expired delivery rows in bookTicker: "
            f"{names_text(cross.expired)} (ignored)"
        )
    if cross.not_listed:
        notes.append(
            f"{venue.value}: rows in bookTicker that are not listed: {names_text(cross.not_listed)}"
        )
    return notes


def notes_block(facts: MarketFacts, failures: Sequence[tuple[str, str]] = ()) -> list[str]:
    """Rows that are not what they seem, and every read that failed with the reason."""
    notes = [f"{what} {NOT_READ}: {sentence}" for what, sentence in failures]
    for venue in _VENUES:
        listing, book = facts.listing_of(venue), facts.book_of(venue)
        if listing is not None and listing.skipped_symbols:
            notes.append(
                f"{venue.value}: {len(listing.skipped_symbols)} symbols are listed but cannot be "
                f"read: {names_text(listing.skipped_symbols)}"
            )
        notes += _book_notes(venue, listing, book, facts.exchange_ms)
    if facts.exchange_ms is None:
        notes.append("expired delivery rows cannot be told apart from unknown ones")
    if not notes:
        return []
    lines = ["NOTES"]
    for note in notes:
        lines += wrapped(f"- {note}", hanging=INDENT + "  ")
    return lines


def universe_report_lines(
    facts: MarketFacts,
    report: PreflightReport,
    *,
    families: frozenset[ContractFamily],
    failures: Sequence[tuple[str, str]] = (),
    limited: bool = False,
    reads: Sequence[RestRead[Any]] = (),
) -> list[str]:
    """The full ``market universe`` output after the request plan line.

    ``failures`` name the reads that failed (for the notes); ``reads`` are the same failed reads
    with their waits, for the notice of a 429 or a 418.
    """
    listing_usdm = facts.listing_of(ContractVenue.USD_M)
    listing_coinm = facts.listing_of(ContractVenue.COIN_M)
    listings = [item for item in (listing_usdm, listing_coinm) if item is not None]
    lines = [
        f"MARKET UNIVERSE {utc_text(report.created_utc_ns)}  public data, no key, read only",
        "",
        *families_block(listings, families),
        "",
        *margin_block(listings, families),
    ]
    for block in (
        quarterly_block(listings, families),
        coin_m_block(listing_coinm, families),
        non_ascii_block(listings),
        notes_block(facts, failures),
    ):
        if block:
            lines += ["", *block]
    lines += ["", "CHECKS"]
    for check in report.checks:
        lines += check_lines(check)
    named = [RestRead[Any](failure=sentence) for _, sentence in failures if sentence]
    lines += hold_off_lines(facts, [*reads, *named], limited=limited)
    lines += verdict_block(report)
    return finish(lines)
