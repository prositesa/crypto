"""The market check report: the checks, and what this run cannot prove.

"How does a list of checks become the report the person reads?" ``evaluate_market_check`` is pure:
it takes the facts of one run and returns a ``PreflightReport`` (the model of Phase 2: a report
passes only if every check is PASS or WARN, UNKNOWN stops it like FAIL, the exit code is the one of
``exit_code_for``). Beside the checks it lists, as ``NotVerified`` notes that never change the
verdict, what no check of a short run can settle.

Owner document: MARKET_INTELLIGENCE.md section 11 and 13 (what is judged, what the built program
    probes); DEPLOYMENT_DESKTOP.md 8.3 (DP-HC07: every failure prints the check name, the measured
    value and the fix); the Phase 3 design of 2026-10-10 (decisions D6, D18 and task T15; the
    weekend caveat of section 2).
Filled in: Phase 3 (AR-P-03), READ SIDE ONLY.

The weekend caveat. Every rate and threshold of the Phase 3 design was measured on a quiet Saturday
(2026-10-10): crypto flow is low and every US, HK, KR and CN equity, commodity and FX session
reports NO_TRADING. When the exchange day of the run is a Saturday or a Sunday (UTC) the report says
so, as a note: "rates and TradFi sessions are weekend values". The exchange day is that of the
exchange time the run read, or of the host clock when that read failed.
"""

from typing import Final

from trader.admin.ctl.marketcheck.checks import all_checks
from trader.admin.ctl.marketcheck.facts import MarketFacts
from trader.admin.ctl.preflight.model import NotVerified, PreflightReport
from trader_domain.clock import NS_PER_MS, utc_datetime_from_ns

SUBJECT_MARKET: Final = "Binance futures public market data (no key, read only)"

SATURDAY: Final = 5
SUNDAY: Final = 6
WEEKEND_DAYS: Final = frozenset({SATURDAY, SUNDAY})
"""``datetime.weekday()`` of Saturday and Sunday (Monday is 0)."""
_DAY_NAMES: Final = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")

NV_WEEKEND: Final = "MD.weekend"
NV_WINDOW: Final = "MD.window"
NV_DEEP_BOOK: Final = "MD.deep-book"


def exchange_weekday(facts: MarketFacts) -> int | None:
    """The UTC weekday (Monday 0) of the exchange time of the run (the host clock without it).

    None when neither moment is inside the calendar: the day is then unknown, and the caller must
    not assume it is a weekday.
    """
    candidates = []
    if facts.exchange_ms is not None:
        candidates.append(facts.exchange_ms * NS_PER_MS)
    candidates.append(facts.created_utc_ns)
    for moment_ns in candidates:
        try:
            return utc_datetime_from_ns(moment_ns).weekday()
        except (OverflowError, ValueError, OSError):
            continue
    return None


def weekend_note(facts: MarketFacts) -> NotVerified | None:
    """The weekend caveat, or None when the exchange day of the run is known to be a weekday."""
    weekday = exchange_weekday(facts)
    if weekday is not None and weekday not in WEEKEND_DAYS:
        return None
    day = (
        "The exchange day could not be determined, so it may be a weekend day"
        if weekday is None
        else f"The exchange day is {_DAY_NAMES[weekday]} (UTC)"
    )
    return NotVerified(
        item_id=NV_WEEKEND,
        statement="The rates and thresholds seen in this run hold on a weekday.",
        reason=(
            f"{day}: rates and TradFi sessions are weekend values (crypto flow is quiet, the "
            "equity, commodity and FX sessions are NO_TRADING), the baseline of the Phase 3 "
            "design measured on Saturday 2026-10-10."
        ),
        to_close="Repeat the check on a weekday during the US session and compare.",
    )


def not_verified_items(facts: MarketFacts) -> tuple[NotVerified, ...]:
    """What this run cannot prove, in the order the person should care (the weekend note first)."""
    notes: list[NotVerified] = []
    weekend = weekend_note(facts)
    if weekend is not None:
        notes.append(weekend)
    notes.append(
        NotVerified(
            item_id=NV_WINDOW,
            statement="The feed stays healthy for longer than this run lasted.",
            reason=(
                f"Only {facts.observed_s:.0f} s were observed. The 23 h rotation of a connection "
                "and the server's 24 h connection cut are not exercised by a short run (UNVERIFIED "
                "live, plan decision D6), and slow degradations do not show."
            ),
            to_close="Run the hub for a day under the application supervisor and read its health.",
        )
    )
    notes.append(
        NotVerified(
            item_id=NV_DEEP_BOOK,
            statement="A deep level of a local order book is right.",
            reason=(
                "The update id chain and the top cross-check guard the touch. A wrong deep level "
                "with an intact chain is found only by a periodic re-snapshot compare, which "
                "Phase 3 does not make."
            ),
            to_close="Phase 4 may add the compare for the books that size orders.",
        )
    )
    return tuple(notes)


def evaluate_market_check(facts: MarketFacts) -> PreflightReport:
    """The report of one market check run: every check, then the notes (pure)."""
    return PreflightReport(
        subject=SUBJECT_MARKET,
        created_utc_ns=facts.created_utc_ns,
        checks=all_checks(facts),
        not_verified=not_verified_items(facts),
    )
