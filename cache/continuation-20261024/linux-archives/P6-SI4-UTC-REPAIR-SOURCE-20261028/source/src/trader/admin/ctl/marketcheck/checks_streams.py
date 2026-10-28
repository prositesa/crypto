"""The stream checks: the route probes, the control channel, and the health of each feed.

"Do the streams the hub asked for really deliver, and can the connections be trusted?" Three groups.
``MD.route.<host>.<route>.<kind>``: a first-frame probe for every cell (host, route, kind of stream)
of the links in play. A subscription that was only ACKNOWLEDGED proves nothing, because the exchange
acknowledges any string, a stream on the wrong route is acknowledged and silent (LIVE 2026-10-10,
decision D17), so the probe counts DATA frames of the kind and nothing else. A DENSE cell (the
universe streams and the canary of the link) that stays silent on a LIVE link after the first-frame
deadline is a FAIL; a SPARSE cell (per-symbol streams of a quiet market) that stays silent is
UNKNOWN, never PASS and never FAIL. ``MD.stream.control``: the exchange's ``LIST_SUBSCRIPTIONS``
echo equals what was asked for (the hub declares a link LIVE only then) and no control message was
refused. ``MD.feed.<host>-<route>``: one check per link: alive, no frame lost between the seam and
the hub, no unplanned reconnect, compression negotiated.

Owner document: MARKET_INTELLIGENCE.md section 11 (MI-Q01 feed age, MI-Q09 reconnects) and MD-01,
    MD-02; research/binance.md BX-RL-06 (repeated disconnects can lead to an IP ban); the Phase 3
    design of 2026-10-10 (decisions D5, D7, D17, D18, section 1.2 and task T15).
Filled in: Phase 3 (AR-P-03), READ SIDE ONLY.

A check id contains the host, the route and the kind of stream and never a symbol.
"""

from typing import Final

from trader.admin.ctl.marketcheck.common import (
    Finding,
    conclude,
    fail,
    finding_of_input,
    passed,
    seconds_text,
    unknown,
    warn,
)
from trader.admin.ctl.marketcheck.facts import (
    ConnectionFacts,
    MarketFacts,
    ProbeCell,
    link_names,
)
from trader.admin.ctl.preflight.model import CheckResult
from trader.marketdata.link import HealthFlag, LinkFailureKind
from trader_domain.market_quality import LinkPhase

CHECK_ROUTE_PREFIX: Final = "MD.route"
CHECK_STREAM_CONTROL: Final = "MD.stream.control"
CHECK_FEED_PREFIX: Final = "MD.feed"

MS_PER_SECOND: Final = 1000
_SOURCES_ROUTE: Final = ("MD-02", "D17", "plan section 1.2")
_SOURCES_CONTROL: Final = ("MD-02", "D17")
_SOURCES_FEED: Final = ("MI-Q01", "MD-01", "BX-RL-06", "D5")

CONTROL_FAILURES: Final = frozenset(
    {
        LinkFailureKind.ERROR_REPLY,
        LinkFailureKind.CONTROL_MISMATCH,
        LinkFailureKind.LIST_MISMATCH,
        LinkFailureKind.NO_REPLY,
        LinkFailureKind.SEND_FAILED,
    }
)
"""The ends of a connection that mean the control channel did not do what was asked: an error
reply (always fatal), a reply no request explains, a ``LIST_SUBSCRIPTIONS`` that did not echo the
streams asked for, a control message that was never answered, or could not be sent in time."""

BLOCKING_FLAGS: Final = frozenset(
    {
        HealthFlag.HANDSHAKE_REFUSED,
        HealthFlag.TLS_FAILED,
        HealthFlag.RATE_LIMITED,
        HealthFlag.LOCAL_REFUSAL,
        HealthFlag.RECONNECT_CAP,
        HealthFlag.PLAN_REJECTED,
        HealthFlag.TASK_CRASHED,
    }
)
"""Health flags of a link that mean it is not delivering and will not by itself soon."""


# --- MD.route.* -----------------------------------------------------------------------------------


def route_check_id(cell: ProbeCell) -> str:
    """``MD.route.fstream.public.book_top``: host, route and kind, never a symbol."""
    return f"{CHECK_ROUTE_PREFIX}.{cell.check_suffix}"


def _rate_text(frames: int, seconds: float) -> str:
    return f"{frames / seconds:.1f}/s" if seconds > 0 else "n/a"


def _cell_finding(facts: MarketFacts, link: ConnectionFacts, cell: ProbeCell) -> Finding:
    """The finding of one cell: frames in the window, or why their absence is (not) a fault."""
    if cell.window_frames > 0:
        return passed()
    if link.phase is not LinkPhase.LIVE:
        return unknown(
            f"the link {link.link} is {link.phase.value}, so the {cell.kind.value} stream was not "
            "probed."
        )
    acknowledged = f"the exchange sent {link.control_replies} control replies, which prove nothing"
    deadline_ms = facts.first_message_deadline_ms
    if facts.observed_s * MS_PER_SECOND < deadline_ms:
        return unknown(
            f"only {facts.observed_s:.1f} s were observed, less than the first-frame deadline of "
            f"{deadline_ms} ms ({acknowledged})."
        )
    earlier = (
        "frames came before the window but none in it" if cell.frames else "no frame ever came"
    )
    if cell.dense:
        return fail(
            f"the {cell.kind.value} stream of {link.link} is silent: {earlier} ({acknowledged}); "
            "a stream on the wrong route, a dead stream or a dead link."
        )
    return unknown(
        f"the {cell.kind.value} stream of {link.link} was silent: {earlier}; a quiet market can "
        "silence per-symbol streams, so silence proves nothing."
    )


def check_route(facts: MarketFacts, link: ConnectionFacts, cell: ProbeCell) -> CheckResult:
    """MD.route.<host>.<route>.<kind>: did a data frame of this kind arrive on this link?"""
    seconds = facts.observed_s
    nature = "dense" if cell.dense else "sparse"
    canary = ", the canary of the link" if cell.carries_canary else ""
    return conclude(
        check_id=route_check_id(cell),
        title=f"First frame on {link.link}: {cell.kind.value} ({nature}{canary})",
        required="at least one data frame of this kind in the window (an acknowledgement or a "
        "LIST_SUBSCRIPTIONS echo is not a frame)",
        observed=f"{cell.window_frames} frames in {seconds:.0f} s "
        f"({_rate_text(cell.window_frames, seconds)}), {cell.frames} since the hub started",
        findings=[_cell_finding(facts, link, cell)],
        sources=_SOURCES_ROUTE,
    )


def route_checks(facts: MarketFacts) -> tuple[CheckResult, ...]:
    """One route probe for every cell of every link in play."""
    return tuple(
        check_route(facts, link, cell) for link in facts.connections for cell in link.cells
    )


# --- MD.stream.control ----------------------------------------------------------------------------


def _control_finding(link: ConnectionFacts) -> Finding:
    """What one link says about its control channel."""
    failed = link.failure in CONTROL_FAILURES
    reason = f"{link.failure.value}: {link.failure_detail}" if link.failure else ""
    if HealthFlag.PLAN_REJECTED in link.flags:
        return fail(f"{link.link}: the subscription plan was rejected, no stream is asked for.")
    if link.phase is LinkPhase.LIVE:
        if failed:
            return warn(f"{link.link}: a control message failed once ({reason}) and recovered.")
        return passed()
    if failed:
        return fail(f"{link.link} is {link.phase.value} after a control fault ({reason}).")
    return unknown(
        f"{link.link} is {link.phase.value}: LIST_SUBSCRIPTIONS has not echoed the streams yet."
    )


def check_stream_control(facts: MarketFacts) -> CheckResult:
    """MD.stream.control: every link is LIVE, so LIST_SUBSCRIPTIONS equalled what was asked for."""
    findings = [_control_finding(link) for link in facts.connections]
    observed = (
        "; ".join(f"{link.link} {link.phase.value}" for link in facts.connections)
        or "no connection exists"
    )
    return conclude(
        check_id=CHECK_STREAM_CONTROL,
        title="The subscription echo equals the subscription asked for",
        required="every link reaches LIVE only after LIST_SUBSCRIPTIONS echoes exactly the streams "
        "asked for; no error reply, no unexplained reply, no unsent message",
        observed=observed,
        findings=findings,
        sources=_SOURCES_CONTROL,
    )


# --- MD.feed.* ------------------------------------------------------------------------------------


def feed_check_id(name: str) -> str:
    """``MD.feed.fstream-public`` for the link ``fstream/public``."""
    return f"{CHECK_FEED_PREFIX}.{name.replace('/', '-')}"


def _feed_observed(facts: MarketFacts, link: ConnectionFacts) -> str:
    seconds = facts.observed_s
    return (
        f"{link.phase.value}; {link.window_frames} frames in {seconds:.0f} s "
        f"({_rate_text(link.window_frames, seconds)}); last frame "
        f"{seconds_text(link.last_frame_age_ms)} ago; canary {link.canary} last seen "
        f"{seconds_text(link.last_canary_age_ms)} ago; {link.sequence_gaps} frame gaps; "
        f"{link.reconnects_1h} reconnects; deflate {'on' if link.compression else 'off'}"
    )


def _feed_findings(link: ConnectionFacts) -> list[Finding]:
    findings: list[Finding] = []
    if link.verdict is None:
        findings.append(unknown(f"the hub published no verdict for {link.link}."))
    else:
        findings.append(finding_of_input(link.verdict, f"the connection {link.link}"))
    if link.sequence_gaps:
        findings.append(
            fail(f"{link.sequence_gaps} frames were lost between the transport and the hub.")
        )
    blocking = sorted(flag.value for flag in link.flags if flag in BLOCKING_FLAGS)
    if blocking:
        findings.append(fail(f"the link carries the health flags {', '.join(blocking)}."))
    if link.reconnects_1h:
        findings.append(
            warn(
                f"{link.reconnects_1h} unplanned reconnects in the last hour "
                "(data may have been missed)."
            )
        )
    if link.phase is LinkPhase.LIVE and not link.compression:
        findings.append(
            warn("permessage-deflate was not negotiated; the traffic is several times larger.")
        )
    return findings


def check_feed(facts: MarketFacts, name: str) -> CheckResult:
    """MD.feed.<host>-<route>: one link is alive, loses nothing, and does not keep reconnecting."""
    link = facts.connection(name)
    title = f"Feed {name} is alive and loses nothing"
    required = (
        "the canary stream flows (hub verdict FRESH), no frame lost, no unplanned reconnect, "
        "compression negotiated"
    )
    if link is None:
        return conclude(
            check_id=feed_check_id(name),
            title=title,
            required=required,
            observed="no such connection",
            findings=[unknown(f"the hub has no connection {name}, so its feed was not observed.")],
            sources=_SOURCES_FEED,
        )
    return conclude(
        check_id=feed_check_id(name),
        title=title,
        required=required,
        observed=_feed_observed(facts, link),
        findings=_feed_findings(link),
        sources=_SOURCES_FEED,
    )


def feed_checks(facts: MarketFacts) -> tuple[CheckResult, ...]:
    """A feed check for each always-on link and for every other link that exists."""
    return tuple(check_feed(facts, name) for name in link_names(facts.connections))
