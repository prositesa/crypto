"""The data checks: mark price, book top, price sanity, local books, candles and breadth.

"Is the market data itself good?" Every check here reads the verdicts that the hub's data quality
model (``trader_domain.market_quality``) published for the symbols, and turns the states of one
input over all scored symbols into one status. FRESH is PASS, LAGGING is WARN, QUIET is a WARN with
a reason (a symbol silent for longer than its adaptive timeout that a REST read proved unchanged is
healthy and worth saying so, it is never a FAIL), every state between LAGGING and UNKNOWN is a FAIL,
UNKNOWN is UNKNOWN. EXCLUDED symbols (status not TRADING) are shown, never scored.

Owner document: MARKET_INTELLIGENCE.md section 11 (MI-Q01 feed age, MI-Q02 price sanity, MI-Q03
    book integrity, MI-Q05 candle integrity, MI-Q08 breadth) and MD-10, MD-11, MD-20 to MD-24,
    MD-30 to MD-35, MD-41, MD-52; master-prompt.md M§55 (stale market data, invalid price, missing
    order book mean no trade); the Phase 3 design of 2026-10-10 (decisions D10, D14, D18 and task
    T15).
Filled in: Phase 3 (AR-P-03), READ SIDE ONLY.

The checks never recompute a verdict: they count and name what the model decided. A symbol name
appears in the sentences (ASCII-escaped) and never in a check id; the book checks are numbered
``MI-Q03.book.<n>`` by the position of the symbol in the watch set.
"""

from collections import Counter
from dataclasses import dataclass, field
from typing import Final

from trader.admin.ctl.marketcheck.common import (
    Finding,
    check_status_of,
    conclude,
    fail,
    finding_of_input,
    input_of,
    name_list,
    passed,
    plural,
    seconds_text,
    unknown,
    warn,
)
from trader.admin.ctl.marketcheck.facts import MarketFacts
from trader.admin.ctl.preflight.model import CheckResult, CheckStatus
from trader.marketdata.book_sync import BookHealth, SyncReason
from trader_domain.market_quality import (
    DataState,
    InputKind,
    InputVerdict,
    Reason,
    SymbolVerdict,
    status_of,
)
from trader_domain.order_book import BookState

CHECK_MARK: Final = "MI-Q01.mark"
CHECK_BOOK_TOP: Final = "MI-Q01.book-top"
CHECK_PRICE: Final = "MI-Q02.price"
CHECK_BOOK_PREFIX: Final = "MI-Q03.book"
CHECK_PU_CHAIN: Final = "MI-Q03.pu-chain"
CHECK_TOP_CROSS: Final = "MI-Q03.top-crosscheck"
CHECK_CANDLES: Final = "MI-Q05.candles"
CHECK_BREADTH: Final = "MD.breadth"

MAX_REASONS_SHOWN: Final = 3
"""Engineering bound, no document id: rule ids a sentence lists for one state."""

_SOURCES_MARK: Final = ("MI-Q01", "MD-10", "D9")
_SOURCES_TOP: Final = ("MI-Q01", "MD-11", "D10", "D12", "D18")
_SOURCES_PRICE: Final = ("MI-Q02", "MD-20", "MD-24", "D14")
_SOURCES_BOOK: Final = ("MI-Q03", "MD-30", "MD-35", "D2")
_SOURCES_CANDLES: Final = ("MI-Q05", "MD-13", "MD-41", "MD-42")
_SOURCES_BREADTH: Final = ("MI-Q08", "MD-52")
_BROKEN_BOOKS: Final = frozenset({BookState.DESYNC, BookState.RESYNC_LIMITED})


# --- one input over all scored symbols ------------------------------------------------------------


@dataclass(slots=True)
class _Tally:
    """How many scored symbols are in each state of one input, with names and rule ids."""

    counts: Counter[DataState] = field(default_factory=Counter)
    names: dict[DataState, list[str]] = field(default_factory=dict)
    reasons: dict[DataState, list[Reason]] = field(default_factory=dict)
    session_closed: int = 0

    def add(self, symbol: str, verdict: InputVerdict | None) -> None:
        """Count one symbol; an input that is missing counts as UNKNOWN (fail closed)."""
        state = DataState.UNKNOWN if verdict is None else verdict.state
        self.counts[state] += 1
        self.names.setdefault(state, []).append(symbol)
        if verdict is None:
            return
        bucket = self.reasons.setdefault(state, [])
        bucket.extend(reason for reason in verdict.reasons if reason not in bucket)
        if Reason.SESSION_CLOSED in verdict.reasons:
            self.session_closed += 1

    @property
    def total(self) -> int:
        """Symbols counted."""
        return sum(self.counts.values())

    def ordered(self) -> list[DataState]:
        """The states that occur, from the best to the worst."""
        return sorted(self.counts, key=lambda state: state.rank)

    def rules(self, state: DataState) -> str:
        """The first rule ids behind ``state`` (empty if the verdicts gave none)."""
        found = self.reasons.get(state, [])
        return ", ".join(reason.value for reason in found[:MAX_REASONS_SHOWN])


def _tally(facts: MarketFacts, kind: InputKind, *, every_symbol: bool) -> _Tally:
    """Count ``kind`` over the scored symbols; ``every_symbol`` False skips symbols without it."""
    tally = _Tally()
    for item in facts.scored:
        found = input_of(item.inputs, kind)
        if found is None and not every_symbol:
            continue
        tally.add(item.symbol, found)
    return tally


def _states_text(tally: _Tally, facts: MarketFacts) -> str:
    parts = [f"{state.value} {tally.counts[state]}" for state in tally.ordered()]
    excluded = len(facts.verdicts) - len(facts.scored)
    body = ", ".join(parts) if parts else "none"
    return f"{plural(tally.total, 'scored symbol')}: {body}; EXCLUDED {excluded} (not scored)"


def _state_finding(tally: _Tally, state: DataState, subject: str, *, quiet_warns: bool) -> Finding:
    count = tally.counts[state]
    rules = tally.rules(state)
    suffix = f"; rules {rules}" if rules else ""
    if state is DataState.QUIET:
        if not quiet_warns:
            return passed()
        return warn(
            f"{plural(count, 'symbol')} QUIET: silent beyond the adaptive timeout and proven "
            f"unchanged by a REST read ({tally.session_closed} of them with the TradFi session "
            "closed); healthy, shown for the record."
        )
    status = check_status_of(status_of(state))
    if status is CheckStatus.PASS:
        return passed()
    names = name_list(tally.names[state])
    return Finding(status, f"{subject}: {plural(count, 'symbol')} {state.value} ({names}){suffix}.")


@dataclass(frozen=True, slots=True, kw_only=True)
class _InputSpec:
    """What a check of one input says about itself: its id, texts, the input and how to count."""

    check_id: str
    title: str
    required: str
    kind: InputKind
    subject: str
    sources: tuple[str, ...]
    quiet_warns: bool = False
    every_symbol: bool = True
    empty: str = "no scored symbol was judged"


def _input_check(facts: MarketFacts, spec: _InputSpec) -> CheckResult:
    """The check of one input: the worst state over the scored symbols decides."""
    tally = _tally(facts, spec.kind, every_symbol=spec.every_symbol)
    if tally.total == 0:
        findings = [unknown(f"{spec.subject}: {spec.empty}, so it is not verified.")]
    else:
        findings = [
            _state_finding(tally, state, spec.subject, quiet_warns=spec.quiet_warns)
            for state in tally.ordered()
        ]
    return conclude(
        check_id=spec.check_id,
        title=spec.title,
        required=spec.required,
        observed=_states_text(tally, facts),
        findings=findings,
        sources=spec.sources,
    )


def check_mark(facts: MarketFacts) -> CheckResult:
    """MI-Q01.mark: every scored symbol has a mark price row newer than its limit."""
    return _input_check(
        facts,
        _InputSpec(
            check_id=CHECK_MARK,
            title="Mark price rows are fresh",
            required="each TRADING symbol: a mark price row newer than data.max_age_ms.mark, or a "
            "proven dead connection (the symbol is then DISCONNECTED)",
            kind=InputKind.MARK,
            subject="mark price",
            sources=_SOURCES_MARK,
        ),
    )


def check_book_top(facts: MarketFacts) -> CheckResult:
    """MI-Q01.book-top: a silent top is FRESH, QUIET (REST-proven) or a fault; QUIET is a WARN."""
    return _input_check(
        facts,
        _InputSpec(
            check_id=CHECK_BOOK_TOP,
            title="Book tops are fresh or proven quiet",
            required="each TRADING symbol: a top that changed within its adaptive silence timeout, "
            "or a REST read that proves it unchanged; silence without a proof is STALE",
            kind=InputKind.BOOK_TOP,
            subject="book top",
            sources=_SOURCES_TOP,
            quiet_warns=True,
        ),
    )


def check_price(facts: MarketFacts) -> CheckResult:
    """MI-Q02.price: the prices are positive, on the tick, inside the bands and not crossed."""
    return _input_check(
        facts,
        _InputSpec(
            check_id=CHECK_PRICE,
            title="Prices are sane",
            required="each TRADING symbol: positive finite prices, bid below ask, on the tick, "
            "inside the percent band, within data.max_dev_bps of the mark",
            kind=InputKind.PRICE,
            subject="price",
            sources=_SOURCES_PRICE,
        ),
    )


def check_candles(facts: MarketFacts) -> CheckResult:
    """MI-Q05.candles: the closed bars of the decision frames are complete and on time."""
    if facts.diagnostics.candles is None:
        empty = "the hub keeps no candles (candle history is off)"
    else:
        empty = "no symbol has a candle series yet"
    return _input_check(
        facts,
        _InputSpec(
            check_id=CHECK_CANDLES,
            title="Closed bars of the decision frames are complete",
            required="each symbol with candles: the newest closed bar of 15m, 1h and 4h is not "
            "overdue and no hole is unresolved",
            kind=InputKind.CANDLES,
            subject="closed bars",
            sources=_SOURCES_CANDLES,
            every_symbol=False,
            empty=empty,
        ),
    )


# --- the local books ------------------------------------------------------------------------------


def book_check_id(index: int) -> str:
    """``MI-Q03.book.0``: the index is the position in the watch set, never the symbol."""
    return f"{CHECK_BOOK_PREFIX}.{index}"


def _live_books(facts: MarketFacts) -> list[BookHealth]:
    """The books in service (a standby generation of a rotation is not one)."""
    return [book for book in facts.diagnostics.books if not book.standby]


def _book_of(books: list[BookHealth], symbol: str) -> BookHealth | None:
    return next((book for book in books if book.symbol == symbol), None)


def _book_observed(symbol: str, book: BookHealth | None) -> str:
    name = name_list([symbol])
    if book is None:
        return f"{name}: no local book is kept"
    age = "never verified" if book.verified_age_ms is None else seconds_text(book.verified_age_ms)
    return (
        f"{name}: {book.state.value}, verified {age} ago, {book.resyncs_in_window} resyncs in the "
        f"last hour, {book.buffered_events} buffered events, top check {book.top_matched} matched "
        f"and {book.top_mismatched} mismatched"
    )


def _book_findings(
    symbol: str, book: BookHealth | None, verdict: SymbolVerdict | None
) -> list[Finding]:
    name = name_list([symbol])
    judged = None if verdict is None else input_of(verdict.inputs, InputKind.BOOK)
    findings: list[Finding] = []
    if judged is None:
        findings.append(unknown(f"no BOOK verdict exists for {name}; the book was not judged."))
    else:
        findings.append(finding_of_input(judged, f"the local book of {name}"))
    if book is None:
        findings.append(unknown(f"the hub keeps no local book for {name}."))
    elif book.last_anomaly:
        findings.append(passed(f"last anomaly: {book.last_anomaly}."))
    return findings


def book_checks(facts: MarketFacts) -> tuple[CheckResult, ...]:
    """MI-Q03.book.<n>: one check per watched symbol (one UNKNOWN check if none is watched)."""
    title = "Local order book is synchronised and verified"
    required = (
        "the book is SEEDED or SYNCED, verified within book.verify_max_age_s, with no top "
        "mismatch and no resync storm"
    )
    watched = facts.watch.watched
    if not watched:
        return (
            conclude(
                check_id=book_check_id(0),
                title=title,
                required=required,
                observed="no symbol is watched",
                findings=[unknown("no symbol is watched, so no local book was judged.")],
                sources=_SOURCES_BOOK,
            ),
        )
    verdicts = {item.symbol: item for item in facts.verdicts}
    books = _live_books(facts)
    results: list[CheckResult] = []
    for index, symbol in enumerate(watched):
        book = _book_of(books, symbol)
        results.append(
            conclude(
                check_id=book_check_id(index),
                title=title,
                required=required,
                observed=_book_observed(symbol, book),
                findings=_book_findings(symbol, book, verdicts.get(symbol)),
                sources=_SOURCES_BOOK,
            )
        )
    return tuple(results)


def check_pu_chain(facts: MarketFacts) -> CheckResult:
    """MI-Q03.pu-chain: the update id chain of the depth events held; a break was repaired."""
    books = _live_books(facts)
    sync = facts.diagnostics.sync
    breaks = sync.desyncs.get(SyncReason.GAP.value, 0)
    broken_now = [book.symbol for book in books if book.state in _BROKEN_BOOKS]
    observed = (
        f"{plural(len(books), 'book')}, {sync.events_applied} depth events applied, "
        f"{sync.events_ignored_old} ignored as old, {breaks} chain breaks, "
        f"{sync.resyncs_scheduled} resyncs scheduled"
    )
    if not books:
        findings = [unknown("no local book is kept, so no update id chain was exercised.")]
    elif broken_now:
        findings = [
            fail(
                f"{plural(len(broken_now), 'book')} still broken ({name_list(broken_now)}); "
                f"{breaks} chain breaks were seen."
            )
        ]
    elif breaks:
        findings = [warn(f"{breaks} update id chain breaks were seen; each book was rebuilt.")]
    elif sync.events_applied == 0:
        findings = [
            unknown("no depth event was applied in the window: the chain was not exercised.")
        ]
    else:
        findings = [passed()]
    return conclude(
        check_id=CHECK_PU_CHAIN,
        title="Depth events chain without a break",
        required="every depth event has pu equal to the previous u (D2); a break rebuilds the book",
        observed=observed,
        findings=findings,
        sources=_SOURCES_BOOK,
    )


def check_top_crosscheck(facts: MarketFacts) -> CheckResult:
    """MI-Q03.top-crosscheck: the top of each book equals the bookTicker stream at the same id."""
    books = _live_books(facts)
    matched = sum(book.top_matched for book in books)
    mismatched = sum(book.top_mismatched for book in books)
    desyncs = facts.diagnostics.sync.desyncs.get(SyncReason.TOP_MISMATCH.value, 0)
    broken_now = [book.symbol for book in books if book.state in _BROKEN_BOOKS]
    observed = (
        f"{matched} comparisons matched, {mismatched} mismatched, {desyncs} books withdrawn for "
        "two mismatches in a row"
    )
    if not books:
        findings = [unknown("no local book is kept, so no top was compared.")]
    elif not matched and not mismatched:
        findings = [
            unknown("no top was compared in the window (no bookTicker followed a depth event).")
        ]
    elif desyncs and broken_now:
        findings = [
            fail(
                "two mismatches in a row withdrew a book that is still broken "
                f"({name_list(broken_now)})."
            )
        ]
    elif desyncs:
        findings = [warn(f"{desyncs} books diverged from the bookTicker stream and were rebuilt.")]
    elif mismatched:
        findings = [warn(f"{mismatched} single mismatches (two in a row would withdraw the book).")]
    else:
        findings = [passed()]
    return conclude(
        check_id=CHECK_TOP_CROSS,
        title="Book tops equal the bookTicker stream",
        required="at the update id of each depth event the local top equals the bookTicker row "
        "(price and quantity); two mismatches in a row withdraw the book",
        observed=observed,
        findings=findings,
        sources=_SOURCES_BOOK,
    )


# --- breadth --------------------------------------------------------------------------------------


def check_breadth(facts: MarketFacts) -> CheckResult:
    """MD.breadth: the share of scored symbols that are STALE, DISCONNECTED or UNKNOWN."""
    judged = input_of(facts.global_verdict.inputs, InputKind.BREADTH)
    if judged is None:
        findings = [unknown("the hub published no breadth verdict.")]
        observed = "no breadth verdict"
    else:
        findings = [finding_of_input(judged, "the feed")]
        observed = (
            ", ".join(f"{name} {value}" for name, value in judged.evidence) or judged.state.value
        )
    states = Counter(item.state for item in facts.scored)
    shown = ", ".join(
        f"{state.value} {states[state]}" for state in sorted(states, key=lambda s: s.rank)
    )
    return conclude(
        check_id=CHECK_BREADTH,
        title="Few symbols are stale at once",
        required="stale, disconnected or unknown symbols stay below data.global_warn_frac of the "
        "scored symbols that are not QUIET (data.global_stale_frac is a feed fault)",
        observed=f"{observed}; states: {shown or 'none'}",
        findings=findings,
        sources=_SOURCES_BREADTH,
    )
