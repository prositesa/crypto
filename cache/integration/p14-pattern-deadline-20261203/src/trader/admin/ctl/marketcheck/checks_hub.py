"""The hub checks: readiness, the watch set, the clock, the latencies, REST proofs and the counters.

"Is the machine that feeds the data healthy, and is it quietly losing something?" The checks here
judge the PIPE rather than the prices: whether the hub came up (``MD.hub.ready``), whether it
watches
what was asked (``MD.watch``), the clock estimate (``MD.clock``), the stream lag
(``MI-Q06.latency``), the REST round trip (``MI-Q06.rest-rtt``), the event loop (``MD.loop-lag``),
the reconnects and the resume guard (``MD.reconnects``, ``MD.resume``), the REST proofs of the
streams (``MD.rest.reconcile``) and the counters of everything the hub dropped, filtered or could
not read (``MD.hub.counters``).

Owner document: MARKET_INTELLIGENCE.md section 11 (MI-Q01, MI-Q06 stream lag, MI-Q09 reconnects)
    and MD-03 to MD-08; research/binance.md BX-RL-03 (429 and 418), BX-DC-10 and DP-HC05 (the
    clock); master-prompt.md M§66 (never assume what happened while disconnected); the Phase 3
    design of 2026-10-10 (decisions D11, D12, D13, D23 and task T15, rule G13).
Filled in: Phase 3 (AR-P-03), READ SIDE ONLY.

The latency verdicts are the hub's own (``evaluate_latency`` and its siblings); this module adds the
numbers a person needs to read them (percentiles, uncertainty, round trips). An unusable clock
estimate makes the latency UNKNOWN, never PASS (decision D13). Ghost rows (symbols the stream sends
and the listing does not hold) are a WARN, never a FAIL: the mark array carries eight of them all
day long (LIVE 2026-10-10, decision D23).
"""

from typing import Final

from trader.admin.ctl.marketcheck.common import (
    Finding,
    conclude,
    fail,
    finding_of_input,
    input_of,
    name_list,
    passed,
    plural,
    unknown,
    warn,
)
from trader.admin.ctl.marketcheck.facts import MarketFacts
from trader.admin.ctl.preflight import checks as preflight_checks
from trader.admin.ctl.preflight.model import CheckResult
from trader.marketdata.health import StoreCounters
from trader.marketdata.link import HealthFlag
from trader_domain.clock import NS_PER_MS
from trader_domain.market_ports import MarketRestFault
from trader_domain.market_quality import InputKind
from trader_domain.venues import BINANCE_SEGMENTS

CHECK_READY: Final = "MD.hub.ready"
CHECK_WATCH: Final = "MD.watch"
CHECK_CLOCK: Final = "MD.clock"
CHECK_LATENCY: Final = "MI-Q06.latency"
CHECK_REST_RTT: Final = "MI-Q06.rest-rtt"
CHECK_LOOP_LAG: Final = "MD.loop-lag"
CHECK_RECONNECTS: Final = "MD.reconnects"
CHECK_RESUME: Final = "MD.resume"
CHECK_RECONCILE: Final = "MD.rest.reconcile"
CHECK_COUNTERS: Final = "MD.hub.counters"

PERCENT_FULL: Final = 100
PARSE_ERROR_FAIL_PERCENT: Final = 1
"""Engineering bound, no document id: frames and array elements the decoder could not read, at or
above this share of all frames, mean the decoder does not understand the wire (FAIL); fewer are a
WARN with the kept samples (G13)."""

_SOURCES_READY: Final = ("MD-02", "plan section 1.3")
_SOURCES_WATCH: Final = ("MI-D15", "T10", "D7")
_SOURCES_CLOCK: Final = ("DP-HC05", "BX-DC-10", "D13")
_SOURCES_LATENCY: Final = ("MI-Q06", "MD-05", "MD-06", "D13")
_SOURCES_RTT: Final = ("MI-Q06", "MD-07")
_SOURCES_LOOP: Final = ("MD-08",)
_SOURCES_RECONNECT: Final = ("MI-Q09", "MD-03", "MD-04", "BX-RL-06")
_SOURCES_RECONCILE: Final = ("MI-Q01", "D11", "D12", "BX-RL-03")
_SOURCES_COUNTERS: Final = ("G13", "D23", "T10")
_LIMITING_FAULTS: Final = frozenset({MarketRestFault.THROTTLED.value, MarketRestFault.BANNED.value})


def _ms(value: float | None) -> str:
    return "n/a" if value is None else f"{round(value)} ms"


# --- readiness and the watch set ------------------------------------------------------------------


def check_ready(facts: MarketFacts) -> CheckResult:
    """MD.hub.ready: the hub has its listings, a heartbeat, REST proofs and first verdicts."""
    if facts.ready:
        findings = [passed()]
        observed = "ready"
    else:
        findings = [
            unknown(
                "the hub still waited for " + ", ".join(facts.ready_missing) + " when the "
                "run ended; what depends on it is not verified."
            )
        ]
        observed = "missing: " + ", ".join(facts.ready_missing)
    return conclude(
        check_id=CHECK_READY,
        title="The hub came up",
        required="both listings read, a mark price heartbeat, a REST proof per host, first "
        "verdicts",
        observed=observed,
        findings=findings,
        sources=_SOURCES_READY,
    )


def check_watch(facts: MarketFacts) -> CheckResult:
    """MD.watch: the symbols asked for are watched (or the default reference set is complete)."""
    watch = facts.watch
    findings: list[Finding] = []
    if watch.refused:
        reasons = []
        for label, names in (
            ("not listed", watch.unknown),
            ("not TRADING", watch.not_trading),
            ("beyond book.max_symbols", watch.over_limit),
        ):
            if names:
                reasons.append(f"{label}: {name_list(names)}")
        findings.append(
            fail("symbols that were asked for and refused: " + "; ".join(reasons) + ".")
        )
    if watch.unread:
        venues = [venue.value for venue in BINANCE_SEGMENTS if facts.listing_of(venue) is None]
        findings.append(
            unknown(
                f"the {' and '.join(venues) or 'a'} listing was not read, so whether "
                f"{name_list(watch.unread)} is listed is not known."
            )
        )
    if not watch.requested and (watch.missing_roles or watch.ambiguous_roles):
        roles = [*watch.missing_roles, *watch.ambiguous_roles]
        findings.append(
            warn(f"the default watch set is incomplete: no unique symbol for {', '.join(roles)}.")
        )
    if not watch.watched:
        findings.append(
            unknown("no symbol is watched, so no book, kline or per-symbol stream ran.")
        )
    if not findings:
        findings.append(passed())
    kind = "requested" if watch.requested else "default reference set"
    return conclude(
        check_id=CHECK_WATCH,
        title="The watch set is what was asked for",
        required="every requested symbol is a listed TRADING symbol inside book.max_symbols; the "
        "default set finds every reference role",
        observed=f"{plural(len(watch.watched), 'symbol')} watched ({kind}): "
        f"{name_list(watch.watched, 8)}",
        findings=findings,
        sources=_SOURCES_WATCH,
    )


# --- clock and latency ----------------------------------------------------------------------------


def check_clock(facts: MarketFacts) -> CheckResult:
    """MD.clock: the clock estimate against the exchange is usable and below the alarm."""
    if facts.clock is None:
        return conclude(
            check_id=CHECK_CLOCK,
            title="Clock offset against the exchange",
            required="state OK (state NO_TRADE blocks new entries)",
            observed="no clock estimate",
            findings=[
                unknown("the hub reported no clock estimate, so the lag cannot be corrected.")
            ],
            sources=_SOURCES_CLOCK,
        )
    inner = preflight_checks.check_clock(facts.clock, None)
    return CheckResult(
        check_id=CHECK_CLOCK,
        title=inner.title,
        status=inner.status,
        observed=inner.observed,
        required=inner.required,
        detail=inner.detail,
        sources=_SOURCES_CLOCK,
    )


def _latency_observed(facts: MarketFacts) -> str:
    lag = facts.health.lag
    clock = facts.clock
    uncertainty = (
        "n/a"
        if clock is None or clock.uncertainty_ns is None
        else f"+/-{round(clock.uncertainty_ns / NS_PER_MS)} ms"
    )
    if lag is None:
        return f"no lag sample; clock uncertainty {uncertainty}"
    return (
        f"lag p50 {_ms(lag.p50)}, p95 {_ms(lag.p95)} over {lag.n} frames; excess over the baseline "
        f"minimum {_ms(lag.excess_p50)}; clock uncertainty {uncertainty}"
    )


def check_latency(facts: MarketFacts) -> CheckResult:
    """MI-Q06.latency: the corrected lag (with its uncertainty) and its excess over the minimum."""
    judged = input_of(facts.global_verdict.inputs, InputKind.LATENCY)
    findings = (
        [unknown("the hub published no latency verdict.")]
        if judged is None
        else [finding_of_input(judged, "the stream lag")]
    )
    return conclude(
        check_id=CHECK_LATENCY,
        title="Stream lag is normal",
        required="p95 of (lag + clock uncertainty) below data.lag_warn_ms, and the excess of the "
        "window median over its baseline minimum below data.lag_excess_warn_ms",
        observed=_latency_observed(facts),
        findings=findings,
        sources=_SOURCES_LATENCY,
    )


def check_rest_rtt(facts: MarketFacts) -> CheckResult:
    """MI-Q06.rest-rtt: the median round trip of the small REST reads, per host."""
    judged = input_of(facts.global_verdict.inputs, InputKind.REST_RTT)
    if judged is None:
        findings = [unknown("the hub published no REST round trip verdict.")]
        observed = "no verdict"
    else:
        findings = [finding_of_input(judged, "the REST round trip")]
        observed = (
            ", ".join(
                f"{name.removeprefix('rtt_').removesuffix('_ms')} {value} ms"
                for name, value in judged.evidence
            )
            or "not measured"
        )
    return conclude(
        check_id=CHECK_REST_RTT,
        title="REST round trip is normal",
        required="the median of the last 8 small public reads, per host, below "
        "data.rest_rtt_warn_ms",
        observed=observed,
        findings=findings,
        sources=_SOURCES_RTT,
    )


def check_loop_lag(facts: MarketFacts) -> CheckResult:
    """MD.loop-lag: the scheduling delay of the 100 ms ticker task of the event loop."""
    judged = input_of(facts.global_verdict.inputs, InputKind.LOOP_LAG)
    stats = facts.health.loop_lag
    observed = "no sample" if stats is None else f"p99 {_ms(stats.p99)} over {stats.n} ticks"
    findings = (
        [unknown("the hub published no event loop verdict.")]
        if judged is None
        else [finding_of_input(judged, "the event loop")]
    )
    return conclude(
        check_id=CHECK_LOOP_LAG,
        title="The event loop is not blocked",
        required="p99 scheduling delay of the 100 ms ticker below data.loop_lag_warn_ms",
        observed=observed,
        findings=findings,
        sources=_SOURCES_LOOP,
    )


def _global_check(
    facts: MarketFacts, *, check_id: str, title: str, required: str, kind: InputKind, subject: str
) -> CheckResult:
    judged = input_of(facts.global_verdict.inputs, kind)
    if judged is None:
        findings = [unknown(f"the hub published no {subject} verdict.")]
        observed = "no verdict"
    else:
        findings = [finding_of_input(judged, subject)]
        observed = (
            ", ".join(f"{name} {value}" for name, value in judged.evidence) or judged.state.value
        )
    return conclude(
        check_id=check_id,
        title=title,
        required=required,
        observed=observed,
        findings=findings,
        sources=_SOURCES_RECONNECT,
    )


def check_reconnects(facts: MarketFacts) -> CheckResult:
    """MD.reconnects: unplanned reconnects in the storm window (a rotation is not one)."""
    return _global_check(
        facts,
        check_id=CHECK_RECONNECTS,
        title="No reconnect storm",
        required="fewer than data.reconnect_storm_n unplanned reconnects in "
        "data.reconnect_storm_window_s",
        kind=InputKind.RECONNECTS,
        subject="the reconnects",
    )


def check_resume(facts: MarketFacts) -> CheckResult:
    """MD.resume: no clock step and no resume from sleep is waiting to be repaired."""
    return _global_check(
        facts,
        check_id=CHECK_RESUME,
        title="No clock step or resume is pending",
        required="the wall clock moved with the monotonic clock; nothing waits to be proven again",
        kind=InputKind.RESUME,
        subject="the resume guard",
    )


# --- REST proofs ----------------------------------------------------------------------------------


def _reconcile_findings(facts: MarketFacts) -> list[Finding]:
    rec = facts.diagnostics.reconcile
    pool = facts.health.rest_pool
    limited = sum(count for name, count in rec.failures.items() if name in _LIMITING_FAULTS)
    findings: list[Finding] = []
    if pool is not None and pool.banned:
        findings.append(fail("the exchange banned this IP address (HTTP 418): REST reads stop."))
    if (pool is not None and pool.throttled) or rec.throttled or limited:
        findings.append(
            unknown(
                "REST was limited by the exchange (HTTP 429): proofs wait, so nothing is proven."
            )
        )
    if rec.passes == 0:
        findings.append(unknown("no reconcile pass completed, so no stream was proven by REST."))
    missing = [item for item in facts.ready_missing if item.startswith("proof:")]
    if missing:
        findings.append(unknown(f"no REST proof yet for {', '.join(missing)}."))
    if rec.mismatches:
        findings.append(
            fail(f"{rec.mismatches} rows had the same update id as the stream and a different top.")
        )
    if rec.passes_failed:
        findings.append(
            warn(
                f"{rec.passes_failed} reconcile passes failed; proofs age out and QUIET becomes "
                "STALE."
            )
        )
    if rec.gaps or rec.books_behind:
        findings.append(
            warn(
                f"{rec.gaps} streams were behind REST and {rec.books_behind} books; each was "
                "repaired."
            )
        )
    return findings or [passed()]


def check_reconcile(facts: MarketFacts) -> CheckResult:
    """MD.rest.reconcile: the all-symbol bookTicker proves the streams every verify interval."""
    rec = facts.diagnostics.reconcile
    pool = facts.health.rest_pool
    weight = (
        "pool not reported"
        if pool is None
        else f"weight used about {pool.used_estimate} of "
        f"{pool.limit_per_minute or 'unknown'} a minute"
    )
    observed = (
        f"{rec.passes} passes ({rec.passes_failed} failed); {rec.rows} rows compared, "
        f"{rec.rows_unlisted} unlisted, {rec.rows_not_trading} not TRADING, {rec.rows_rejected} "
        f"unreadable; {rec.current} current, {rec.gaps} behind, {rec.mismatches} mismatches; "
        f"{weight}"
    )
    return conclude(
        check_id=CHECK_RECONCILE,
        title="REST proves the streams",
        required="a reconcile pass per host every data.verify_interval_s, no mismatch at an equal "
        "update id, no 429",
        observed=observed,
        findings=_reconcile_findings(facts),
        sources=_SOURCES_RECONCILE,
    )


# --- counters -------------------------------------------------------------------------------------


def _counter_findings(facts: MarketFacts, counters: StoreCounters) -> list[Finding]:
    health = facts.health
    findings: list[Finding] = []
    frames = sum(link.frames for link in facts.connections)
    errors = health.parse_errors
    if errors * PERCENT_FULL >= frames * PARSE_ERROR_FAIL_PERCENT and errors:
        findings.append(
            fail(
                f"{errors} of {frames} frames or elements could not be read (the decoder does not "
                f"understand the wire): {'; '.join(counters.malformed_samples)}."
            )
        )
    elif errors:
        findings.append(
            warn(
                f"{errors} frames or elements could not be read: "
                f"{'; '.join(counters.malformed_samples)}."
            )
        )
    if counters.ghost_rows:
        findings.append(
            warn(
                f"{counters.ghost_rows} rows of symbols that are not in the listing were dropped "
                f"(first: {name_list(counters.ghost_samples, 10)}); the mark array carries such "
                "ghost symbols all day."
            )
        )
    findings.extend(_loss_findings(facts, counters))
    return findings


def _loss_findings(facts: MarketFacts, counters: StoreCounters) -> list[Finding]:
    health = facts.health
    findings: list[Finding] = []
    for count, text in (
        (counters.st_mismatches, "rows named the other host family (st) and were dropped"),
        (counters.overage_dropped, "elements were older than data.max_msg_age_ms at receipt"),
        (counters.nonpositive_quotes, "tops had a zero price or quantity (judged by MI-Q02)"),
        (counters.id_regressions, "tops went back in update id and were dropped"),
        (counters.mark_regressions, "mark prices went back in event time"),
        (counters.overflow_resyncs, "depth buffers overflowed and were rebuilt"),
        (health.feeds.dropped + health.feeds.rejected, "event feed items were dropped or refused"),
    ):
        if count:
            findings.append(warn(f"{count} {text}."))
    return findings


def check_counters(facts: MarketFacts) -> CheckResult:
    """MD.hub.counters: what the hub dropped, filtered or could not read, and whether it crashed."""
    counters = facts.health.counters
    diagnostics = facts.diagnostics
    findings: list[Finding] = []
    if (
        diagnostics.crash_count
        or diagnostics.leaked_tasks
        or HealthFlag.TASK_CRASHED in diagnostics.flags
    ):
        findings.append(
            fail(
                f"{diagnostics.crash_count} hub tasks crashed and {diagnostics.leaked_tasks} did "
                f"not end ({'; '.join(diagnostics.crash_samples)})."
            )
        )
    if counters.tops_applied + counters.marks_applied == 0:
        findings.append(
            unknown("no top and no mark price was applied: the pipe delivered nothing.")
        )
    findings.extend(_counter_findings(facts, counters))
    if not findings:
        findings.append(passed())
    observed = (
        f"{counters.tops_applied} tops and {counters.marks_applied} marks applied; ghost "
        f"{counters.ghost_rows}; st mismatches {counters.st_mismatches}; parse errors "
        f"{facts.health.parse_errors}; dropped {facts.health.feeds.dropped}; conflated "
        f"{facts.health.conflated}; overflow resyncs {counters.overflow_resyncs}; unread kinds "
        f"{counters.unknown_events}"
    )
    return conclude(
        check_id=CHECK_COUNTERS,
        title="The hub loses nothing it cannot account for",
        required="every drop, filter and parse failure is counted; none of them is a flood",
        observed=observed,
        findings=findings,
        sources=_SOURCES_COUNTERS,
    )
