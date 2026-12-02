"""The link policy (task T11): failures, backoff, host budget, watchdog decisions, resume guard.

Everything here is pure: the tests pass the moment as a number and fix the jitter, so each boundary
is tested at the nanosecond. The numbers come from the registry defaults (``support.make_settings``
and ``make_policy``), never typed here, except where a test says what it moves.
"""

from dataclasses import replace
from typing import Any

import pytest

from tests.unit.marketdata.hubkit import FixedJitter
from tests.unit.marketdata.support import make_policy, make_settings
from trader.marketdata.link import (
    BACKOFF_RESET_AFTER_NS,
    BAN_DEFAULT_WAIT_NS,
    HARD_FAULT_WAIT_NS,
    HOUR_NS,
    LATE_TICK_ALLOWANCE_NS,
    MAX_RECONNECT_LOG,
    MAX_RETRY_AFTER_S,
    THROTTLE_DEFAULT_WAIT_NS,
    WATCHDOG_TICK_NS,
    ConnectionWatch,
    HealthFlag,
    LinkFailure,
    LinkFailureKind,
    LinkPolicy,
    LinkSettings,
    ReconnectBudget,
    ResumeGuard,
    ResumeKind,
    RetryClass,
    failure_from_fault,
)
from trader_domain.clock import NS_PER_MS, NS_PER_S, WALL_CLOCK_ALLOWANCE_NS
from trader_domain.market_models import StreamHost
from trader_domain.market_quality import DataState, LinkPhase, evaluate_connection
from trader_domain.stream_seam import (
    StreamFault,
    StreamFaultClass,
    StreamFaultPhase,
    StreamFaultReason,
)

S = NS_PER_S
T0 = 1_000 * S


def settings(**overrides: Any) -> LinkSettings:
    base = LinkSettings.from_settings(make_settings(), make_policy())
    return replace(base, **overrides)


def policy(jitter: float = 1.0, **overrides: Any) -> tuple[LinkPolicy, FixedJitter]:
    source = FixedJitter(jitter)
    return LinkPolicy(settings(**overrides), source), source


def failure(kind: LinkFailureKind = LinkFailureKind.NETWORK, **extra: Any) -> LinkFailure:
    return LinkFailure(kind, "test", **extra)


def fault(
    reason: StreamFaultReason,
    fault_class: StreamFaultClass,
    phase: StreamFaultPhase = StreamFaultPhase.LIVE,
    **extra: Any,
) -> StreamFault:
    return StreamFault(phase, fault_class, reason, "t", **extra)


# --- the settings ------------------------------------------------------------------------------


def test_the_link_numbers_come_from_the_settings_and_the_policy() -> None:
    link = LinkSettings.from_settings(make_settings(), make_policy())
    assert link.backoff_initial_ns == 1 * S
    assert link.backoff_max_ns == 60 * S
    assert link.conn_silence_ns == 3 * S
    assert link.silence_abort_ns == 15 * S
    assert link.first_msg_deadline_ns == 10 * S
    assert link.rotate_after_ns == 23 * HOUR_NS
    assert link.reconnect_max_per_hour == 30


@pytest.mark.parametrize(
    "overrides",
    [
        {"silence_abort_ns": 3 * S},  # equal to the silence limit of the verdicts
        {"silence_abort_ns": 2 * S},
        {"backoff_initial_ns": 61 * S},
        {"backoff_initial_ns": 0},
        {"rotate_after_ns": -1},
        {"reconnect_max_per_hour": 0},
        {"first_msg_deadline_ns": True},
    ],
)
def test_numbers_that_contradict_each_other_or_are_not_positive_are_refused(
    overrides: dict[str, Any],
) -> None:
    with pytest.raises(ValueError, match="must"):
        settings(**overrides)


# --- failures from the faults of the seam ------------------------------------------------------

HTTP = StreamFaultReason.HTTP_STATUS
REFUSED = StreamFaultClass.REFUSED
HANDSHAKE = StreamFaultPhase.HANDSHAKE


@pytest.mark.parametrize(
    ("stream_fault", "kind", "retry"),
    [
        (fault(HTTP, REFUSED, HANDSHAKE, http_status=429), LinkFailureKind.THROTTLED, "THROTTLED"),
        (fault(HTTP, REFUSED, HANDSHAKE, http_status=418), LinkFailureKind.BANNED, "BANNED"),
        (fault(HTTP, REFUSED, HANDSHAKE, http_status=403), LinkFailureKind.REFUSED, "HARD"),
        (fault(HTTP, REFUSED, HANDSHAKE, http_status=404), LinkFailureKind.REFUSED, "HARD"),
        (fault(HTTP, REFUSED, HANDSHAKE, http_status=400), LinkFailureKind.REFUSED, "HARD"),
        (fault(HTTP, REFUSED, HANDSHAKE, http_status=500), LinkFailureKind.SERVER_ERROR, "NORMAL"),
        (fault(HTTP, REFUSED, HANDSHAKE, http_status=503), LinkFailureKind.SERVER_ERROR, "NORMAL"),
        (
            fault(StreamFaultReason.REDIRECT_REFUSED, REFUSED, HANDSHAKE, http_status=301),
            LinkFailureKind.REFUSED,
            "HARD",
        ),
        (
            fault(
                StreamFaultReason.TLS_VERIFY,
                StreamFaultClass.TLS,
                StreamFaultPhase.CONNECT,
            ),
            LinkFailureKind.TLS,
            "HARD",
        ),
        (
            fault(
                StreamFaultReason.OPEN_TIMEOUT,
                StreamFaultClass.TIMEOUT,
                StreamFaultPhase.CONNECT,
            ),
            LinkFailureKind.TIMEOUT,
            "NORMAL",
        ),
        (
            fault(StreamFaultReason.TCP_REFUSED, StreamFaultClass.RESET, StreamFaultPhase.CONNECT),
            LinkFailureKind.NETWORK,
            "NORMAL",
        ),
        (
            fault(StreamFaultReason.PEER_EOF, StreamFaultClass.RESET, close_code=1006),
            LinkFailureKind.NETWORK,
            "NORMAL",
        ),
        (
            fault(StreamFaultReason.PEER_RESET, StreamFaultClass.RESET, close_code=1006),
            LinkFailureKind.NETWORK,
            "NORMAL",
        ),
        (
            fault(
                StreamFaultReason.SERVER_CLOSE_CODE,
                StreamFaultClass.SERVER_CLOSE,
                close_code=1008,
            ),
            LinkFailureKind.SERVER_CLOSE,
            "NORMAL",
        ),
        (
            fault(StreamFaultReason.BAD_FRAME, StreamFaultClass.PROTOCOL),
            LinkFailureKind.PROTOCOL,
            "NORMAL",
        ),
        (
            fault(StreamFaultReason.FRAME_TOO_LARGE, StreamFaultClass.PROTOCOL),
            LinkFailureKind.PROTOCOL,
            "NORMAL",
        ),
        (
            fault(StreamFaultReason.PROTOCOL_ERROR, StreamFaultClass.PROTOCOL),
            LinkFailureKind.PROTOCOL,
            "NORMAL",
        ),
        (
            fault(StreamFaultReason.LOCAL_CLOSE, StreamFaultClass.RESET, StreamFaultPhase.CLOSE),
            LinkFailureKind.LOCAL_CLOSE,
            "NORMAL",
        ),
    ],
)
def test_a_fault_of_the_seam_becomes_the_failure_that_sets_its_wait(
    stream_fault: StreamFault, kind: LinkFailureKind, retry: str
) -> None:
    result = failure_from_fault(stream_fault)
    assert result.kind is kind
    assert result.retry_class is RetryClass(retry)
    assert result.http_status == stream_fault.http_status
    assert result.retry_after_s == stream_fault.retry_after_s
    assert result.close_code == stream_fault.close_code


def test_retry_after_and_the_status_travel_with_the_failure() -> None:
    result = failure_from_fault(fault(HTTP, REFUSED, HANDSHAKE, http_status=429, retry_after_s=45))
    assert (result.kind, result.http_status, result.retry_after_s) == (
        LinkFailureKind.THROTTLED,
        429,
        45,
    )


def test_a_detail_is_short_and_printable() -> None:
    result = LinkFailure(LinkFailureKind.INTERNAL, "x" * 500 + "\n\x00")
    assert len(result.detail) <= 80
    assert result.detail.isprintable()


# --- the backoff -------------------------------------------------------------------------------


def delays(count: int, jitter: float = 1.0, **overrides: Any) -> list[int]:
    link, _ = policy(jitter, **overrides)
    found: list[int] = []
    now = T0
    for _ in range(count):
        link.begin_attempt(now)
        found.append(link.fail(now, failure()).delay_ns)
        now += 1
    return found


def test_the_backoff_doubles_from_one_second_to_sixty_and_stays() -> None:
    assert [d // S for d in delays(9)] == [1, 2, 4, 8, 16, 32, 60, 60, 60]


def test_the_jitter_takes_between_half_and_all_of_the_wait() -> None:
    assert [d // NS_PER_MS for d in delays(4, jitter=0.0)] == [500, 1000, 2000, 4000]
    assert [d // NS_PER_MS for d in delays(3, jitter=0.5)] == [750, 1500, 3000]
    for value in (0.0, 0.1, 0.5, 0.9, 1.0):
        for count, wait in enumerate(delays(8, jitter=value)):
            raw = min(2**count, 60) * S
            assert raw // 2 <= wait <= raw


def test_a_jitter_source_outside_zero_to_one_is_clamped_not_trusted() -> None:
    assert delays(2, jitter=-5.0) == delays(2, jitter=0.0)
    assert delays(2, jitter=7.0) == delays(2, jitter=1.0)
    assert delays(2, jitter=float("nan")) == delays(2, jitter=1.0)  # no NaN reaches a wait
    assert delays(2, jitter=float("inf")) == delays(2, jitter=1.0)


def test_every_failure_draws_a_fresh_jitter() -> None:
    link, source = policy()
    for index in range(4):
        link.begin_attempt(T0 + index)
        link.fail(T0 + index, failure())
    assert source.calls == 4


def test_the_longest_wait_follows_the_setting() -> None:
    assert delays(8, backoff_max_ns=5 * S) == [
        1 * S,
        2 * S,
        4 * S,
        5 * S,
        5 * S,
        5 * S,
        5 * S,
        5 * S,
    ]
    assert max(delays(60)) == 60 * S


def test_the_backoff_starts_over_only_after_the_link_stayed_up_for_60_seconds() -> None:
    link, _ = policy()
    link.begin_attempt(T0)
    link.fail(T0, failure())  # failures: 1
    link.fail(T0 + 1, failure())  # failures: 2 (a second failure with no connection)
    assert link.failures == 2
    watch = link.begin_attempt(T0 + 2)
    watch.connected()
    assert link.listed(T0 + 10 * S)
    just_short = T0 + 10 * S + BACKOFF_RESET_AFTER_NS - 1
    decision = link.fail(just_short, failure())
    assert decision.delay_ns == 4 * S  # the third wait of the climb, not a fresh start


def test_a_link_that_stayed_up_for_60_seconds_starts_from_one_second_again() -> None:
    link, _ = policy()
    for index in range(3):
        link.begin_attempt(T0 + index)
        link.fail(T0 + index, failure())
    watch = link.begin_attempt(T0 + 10)
    watch.connected()
    link.listed(T0 + 20 * S)
    decision = link.fail(T0 + 20 * S + BACKOFF_RESET_AFTER_NS, failure())
    assert decision.delay_ns == 1 * S
    assert link.failures == 1


def test_the_backoff_reset_time_is_sixty_seconds_and_a_link_that_flaps_keeps_climbing() -> None:
    """Review B-02: the test above builds its edge from the constant, so it pins only the ``>=``."""
    assert BACKOFF_RESET_AFTER_NS == 60 * S
    link, _ = policy()  # the jitter is fixed at 1.0
    link.begin_attempt(T0)
    assert link.fail(T0, failure()).delay_ns == 1 * S
    watch = link.begin_attempt(T0 + 10 * S)
    watch.connected()
    assert link.listed(T0 + 100 * S)
    assert link.fail(T0 + 159 * S, failure()).delay_ns == 2 * S  # up for 59 s: no fresh start
    assert link.failures == 2


def test_unplanned_reconnects_are_remembered_up_to_the_log_bound() -> None:
    """Review T11-27: a storm of more than a few reconnects must not be under-counted."""
    assert MAX_RECONNECT_LOG == 512
    link, _ = policy()
    for index in range(20):
        link.begin_attempt(T0 + index * S)
        link.fail(T0 + index * S, failure())
    assert link.reconnect_times(T0 + 30 * S) == tuple(T0 + index * S for index in range(20))
    for index in range(20, 600):
        link.begin_attempt(T0 + index * S)
        link.fail(T0 + index * S, failure())
    kept = link.reconnect_times(T0 + 700 * S)
    assert len(kept) == MAX_RECONNECT_LOG  # the oldest are dropped, the newest are kept
    assert kept[-1] == T0 + 599 * S


def test_connecting_does_not_reset_the_backoff() -> None:
    link, _ = policy()
    waits = []
    now = T0
    for _ in range(4):  # connect, subscribe, die after five seconds, again and again
        watch = link.begin_attempt(now)
        watch.connected()
        link.listed(now + 1 * S)
        waits.append(link.fail(now + 5 * S, failure()).delay_ns // S)
        now += 10 * S
    assert waits == [1, 2, 4, 8]


def test_a_planned_stop_counts_as_nothing() -> None:
    link, source = policy()
    link.begin_attempt(T0)
    link.stop()
    assert link.phase is LinkPhase.CLOSED
    assert link.reconnect_times(T0 + S) == ()
    assert link.failures == 0
    assert source.calls == 0


# --- the waits that depend on the kind of failure ------------------------------------------------


def decide(kind: LinkFailureKind, jitter: float = 1.0, **extra: Any) -> Any:
    link, _ = policy(jitter)
    link.begin_attempt(T0)
    return link, link.fail(T0, failure(kind, **extra))


def test_a_429_without_retry_after_waits_30_seconds() -> None:
    _, decision = decide(LinkFailureKind.THROTTLED, http_status=429)
    assert decision.delay_ns == THROTTLE_DEFAULT_WAIT_NS == 30 * S
    assert decision.retry_class is RetryClass.THROTTLED
    assert (decision.report_status, decision.report_retry_after_s) == (429, None)
    assert decision.ban_all_hosts is False
    assert decision.flag is HealthFlag.RATE_LIMITED


def test_a_418_without_retry_after_waits_120_seconds_and_bans_every_host() -> None:
    _, decision = decide(LinkFailureKind.BANNED, http_status=418)
    assert decision.delay_ns == BAN_DEFAULT_WAIT_NS == 120 * S
    assert decision.ban_all_hosts is True
    assert decision.report_status == 418


def test_the_retry_after_header_is_honoured_when_it_is_longer() -> None:
    _, decision = decide(LinkFailureKind.THROTTLED, http_status=429, retry_after_s=45)
    assert decision.delay_ns == 45 * S
    assert decision.report_retry_after_s == 45
    _, decision = decide(LinkFailureKind.BANNED, http_status=418, retry_after_s=300)
    assert decision.delay_ns == 300 * S


def test_the_wait_is_never_shorter_than_the_backoff() -> None:
    link, _ = policy()
    for index in range(7):  # the backoff has climbed to 60 seconds
        link.begin_attempt(T0 + index)
        link.fail(T0 + index, failure())
    link.begin_attempt(T0 + 10)
    decision = link.fail(
        T0 + 10, failure(LinkFailureKind.THROTTLED, http_status=429, retry_after_s=5)
    )
    assert decision.delay_ns == 60 * S  # max(5 s, backoff), not the header alone


def test_a_retry_after_of_zero_or_less_is_no_header() -> None:
    for header in (0, -3):
        _, decision = decide(LinkFailureKind.THROTTLED, http_status=429, retry_after_s=header)
        assert decision.delay_ns == THROTTLE_DEFAULT_WAIT_NS


def test_a_retry_after_beyond_three_days_is_clamped_to_three_days() -> None:
    _, decision = decide(
        LinkFailureKind.BANNED, http_status=418, retry_after_s=MAX_RETRY_AFTER_S + 1000
    )
    assert decision.delay_ns == MAX_RETRY_AFTER_S * S == 3 * 86_400 * S


@pytest.mark.parametrize(
    ("kind", "flag"),
    [
        (LinkFailureKind.REFUSED, HealthFlag.HANDSHAKE_REFUSED),
        (LinkFailureKind.TLS, HealthFlag.TLS_FAILED),
        (LinkFailureKind.LOCAL_REFUSAL, HealthFlag.LOCAL_REFUSAL),
    ],
)
def test_a_fault_that_no_retry_repairs_waits_300_seconds_and_raises_a_flag(
    kind: LinkFailureKind, flag: HealthFlag
) -> None:
    link, decision = decide(kind, http_status=403 if kind is LinkFailureKind.REFUSED else None)
    assert decision.delay_ns == HARD_FAULT_WAIT_NS == 300 * S
    assert decision.flag is flag
    assert decision.report_status is None
    assert link.flags == {flag}


@pytest.mark.parametrize(
    "kind",
    [
        LinkFailureKind.SERVER_ERROR,
        LinkFailureKind.TIMEOUT,
        LinkFailureKind.NETWORK,
        LinkFailureKind.SERVER_CLOSE,
        LinkFailureKind.PROTOCOL,
        LinkFailureKind.ERROR_REPLY,
        LinkFailureKind.SILENT,
        LinkFailureKind.RESUME,
    ],
)
def test_every_other_failure_uses_the_ordinary_backoff(kind: LinkFailureKind) -> None:
    link, decision = decide(kind, jitter=1.0)
    assert decision.delay_ns == 1 * S
    assert decision.retry_class is RetryClass.NORMAL
    assert (decision.flag, decision.report_status, decision.ban_all_hosts) == (None, None, False)
    assert link.flags == frozenset()


def test_the_flags_of_a_link_are_cleared_when_it_is_live_again() -> None:
    link, _ = decide(LinkFailureKind.REFUSED, http_status=403)
    assert link.flags == {HealthFlag.HANDSHAKE_REFUSED}
    watch = link.begin_attempt(T0 + 400 * S)
    watch.connected()
    assert link.flags == {HealthFlag.HANDSHAKE_REFUSED}  # connecting is not enough
    link.listed(T0 + 401 * S)
    assert link.flags == frozenset()


def test_a_flag_can_be_raised_by_the_supervisor() -> None:
    link, _ = policy()
    link.raise_flag(HealthFlag.RECONNECT_CAP)
    assert link.flags == {HealthFlag.RECONNECT_CAP}


# --- the phase the verdicts see ------------------------------------------------------------------


def phase_of(link: LinkPolicy) -> LinkPhase:
    return link.phase


def test_the_phase_follows_the_life_of_the_link() -> None:
    link, _ = policy()
    assert phase_of(link) is LinkPhase.CLOSED
    assert not link.ever_live
    watch = link.begin_attempt(T0)
    assert phase_of(link) is LinkPhase.CONNECTING
    watch.connected()
    assert phase_of(link) is LinkPhase.SUBSCRIBING
    assert link.listed(T0 + S) is True
    assert (phase_of(link), link.ever_live) == (LinkPhase.LIVE, True)
    assert link.listed(T0 + 2 * S) is False  # already live
    link.fail(T0 + 3 * S, failure())
    assert phase_of(link) is LinkPhase.RECONNECTING
    assert link.active is None
    link.begin_attempt(T0 + 4 * S)
    assert (phase_of(link), link.ever_live) == (LinkPhase.CONNECTING, True)
    link.stop()
    assert phase_of(link) is LinkPhase.CLOSED


def test_a_link_never_live_is_unknown_and_after_a_loss_disconnected() -> None:
    link, _ = policy()
    verdict_policy = make_policy()
    link.begin_attempt(T0)
    first = evaluate_connection(link.facts(), verdict_policy, T0)
    assert first.state is DataState.UNKNOWN
    watch = link.active
    assert watch is not None
    watch.connected()
    link.listed(T0 + S)
    link.fail(T0 + 5 * S, failure())
    assert evaluate_connection(link.facts(), verdict_policy, T0 + 5 * S).state is (
        DataState.DISCONNECTED
    )
    link.begin_attempt(T0 + 9 * S)
    assert evaluate_connection(link.facts(), verdict_policy, T0 + 9 * S).state is (
        DataState.DISCONNECTED
    )


def test_a_listing_alone_leaves_the_link_unknown_and_only_a_canary_frame_makes_it_fresh() -> None:
    link, _ = policy()
    verdict_policy = make_policy()
    watch = link.begin_attempt(T0)
    watch.connected()
    watch.acknowledged(T0 + S)
    link.listed(T0 + S)
    waiting = evaluate_connection(link.facts(), verdict_policy, T0 + 2 * S)
    assert waiting.state is DataState.UNKNOWN
    watch.frame_seen(T0 + 2 * S)  # a frame of some other stream is not proof
    assert evaluate_connection(link.facts(), verdict_policy, T0 + 2 * S).state is DataState.UNKNOWN
    watch.canary_seen(T0 + 2 * S)
    assert evaluate_connection(link.facts(), verdict_policy, T0 + 2 * S).state is DataState.FRESH


def test_the_silence_verdict_is_strict_at_exactly_three_seconds() -> None:
    link, _ = policy()
    verdict_policy = make_policy()
    watch = link.begin_attempt(T0)
    watch.connected()
    link.listed(T0)
    watch.canary_seen(T0 + 10 * S)
    last = T0 + 10 * S
    limit = verdict_policy.conn_silence_ms * NS_PER_MS
    assert evaluate_connection(link.facts(), verdict_policy, last + limit).state is DataState.FRESH
    one_more = evaluate_connection(link.facts(), verdict_policy, last + limit + 1)
    assert one_more.state is DataState.DISCONNECTED


# --- the watchdog --------------------------------------------------------------------------------


def live_watch(**overrides: Any) -> ConnectionWatch:
    watch = ConnectionWatch(settings(**overrides), T0)
    watch.connected()
    return watch


def test_a_connection_that_is_not_subscribing_or_live_is_never_judged() -> None:
    watch = ConnectionWatch(settings(), T0)  # CONNECTING
    assert watch.check(T0 + 1000 * S, T0) is None
    live = live_watch()
    live.listed(T0)
    live.ended()
    assert live.check(T0 + 1000 * S, T0) is None


def test_a_reply_is_overdue_only_after_the_first_message_deadline() -> None:
    watch = live_watch()
    deadline = make_policy().first_msg_deadline_ms * NS_PER_MS
    assert watch.check(T0 + deadline, T0) is None
    overdue = watch.check(T0 + deadline + 1, T0)
    assert overdue is not None
    assert overdue.kind is LinkFailureKind.NO_REPLY
    assert watch.check(T0 + 10_000 * S, None) is None  # nothing pending: nothing overdue


def test_a_live_link_without_a_canary_frame_is_silent_after_the_deadline_from_the_ack() -> None:
    watch = live_watch()
    deadline = make_policy().first_msg_deadline_ms * NS_PER_MS
    watch.acknowledged(T0 + 2 * S)
    watch.listed(T0 + 2 * S)
    assert watch.check(T0 + 2 * S + deadline, None) is None
    silent = watch.check(T0 + 2 * S + deadline + 1, None)
    assert silent is not None
    assert silent.kind is LinkFailureKind.SUBSCRIPTION_SILENT


def test_other_frames_do_not_end_the_wait_for_the_first_canary_frame() -> None:
    watch = live_watch()
    watch.acknowledged(T0)
    watch.listed(T0)
    for second in range(1, 12):
        watch.frame_seen(T0 + second * S)  # a misrouted name is acknowledged; data of others flows
    failure_ = watch.check(T0 + 11 * S, None)
    assert failure_ is not None
    assert failure_.kind is LinkFailureKind.SUBSCRIPTION_SILENT


def test_a_canary_silence_is_aborted_only_after_fifteen_seconds() -> None:
    watch = live_watch()
    watch.listed(T0)
    watch.canary_seen(T0 + S)
    last = T0 + S
    abort = 15 * S
    assert watch.check(last + abort, None) is None  # exactly the limit is still alive
    gone = watch.check(last + abort + 1, None)
    assert gone is not None
    assert gone.kind is LinkFailureKind.SILENT


def test_a_canary_frame_resets_the_silence() -> None:
    watch = live_watch()
    watch.listed(T0)
    watch.canary_seen(T0)
    watch.canary_seen(T0 + 14 * S)
    assert watch.check(T0 + 28 * S, None) is None
    assert watch.check(T0 + 30 * S, None) is not None


def test_the_silence_limit_follows_the_setting() -> None:
    watch = live_watch(silence_abort_ns=20 * S)
    watch.listed(T0)
    watch.canary_seen(T0)
    assert watch.check(T0 + 20 * S, None) is None
    assert watch.check(T0 + 20 * S + 1, None) is not None


def test_a_connection_is_due_for_rotation_after_23_hours_of_being_live() -> None:
    watch = live_watch()
    assert watch.rotation_due(T0 + 100 * HOUR_NS) is False  # not live yet
    watch.listed(T0)
    due = 23 * HOUR_NS
    assert watch.rotation_due(T0 + due - 1) is False
    assert watch.rotation_due(T0 + due) is True
    watch.ended()
    assert watch.rotation_due(T0 + due) is False


def test_the_rotation_age_follows_the_setting() -> None:
    watch = live_watch(rotate_after_ns=HOUR_NS)
    watch.listed(T0)
    assert watch.rotation_due(T0 + HOUR_NS - 1) is False
    assert watch.rotation_due(T0 + HOUR_NS) is True


def test_the_watch_facts_carry_the_canary_time_and_not_the_time_of_other_frames() -> None:
    watch = live_watch()
    watch.acknowledged(T0 + 1)
    watch.frame_seen(T0 + 2)
    facts = watch.facts(ever_live=False)
    assert (facts.last_frame_mono_ns, facts.acked_mono_ns) == (None, T0 + 1)
    watch.canary_seen(T0 + 3)
    assert watch.facts(ever_live=True).last_frame_mono_ns == T0 + 3
    assert watch.last_frame_mono_ns == T0 + 3


def test_a_replacement_watch_does_not_touch_the_state_of_the_link() -> None:
    link, _ = policy()
    old = link.begin_attempt(T0)
    old.connected()
    link.listed(T0)
    replacement = link.replacement(T0 + HOUR_NS)
    replacement.connected()
    replacement.listed(T0 + HOUR_NS + 1)
    assert link.active is old
    assert (link.phase, link.failures, link.reconnect_times(T0 + 2 * HOUR_NS)) == (
        LinkPhase.LIVE,
        0,
        (),
    )
    link.adopt(replacement)
    assert link.active is replacement
    assert link.reconnect_times(T0 + 2 * HOUR_NS) == ()  # a rotation is not a reconnect
    assert link.phase is LinkPhase.LIVE


@pytest.mark.parametrize(
    ("kind", "status", "retry_after_s", "delay_ns", "flag", "report", "ban"),
    [
        (LinkFailureKind.BANNED, 418, 7200, 7200 * S, HealthFlag.RATE_LIMITED, 418, True),
        (
            LinkFailureKind.BANNED,
            418,
            None,
            BAN_DEFAULT_WAIT_NS,
            HealthFlag.RATE_LIMITED,
            418,
            True,
        ),
        (LinkFailureKind.THROTTLED, 429, 300, 300 * S, HealthFlag.RATE_LIMITED, 429, False),
        (
            LinkFailureKind.REFUSED,
            403,
            None,
            HARD_FAULT_WAIT_NS,
            HealthFlag.HANDSHAKE_REFUSED,
            None,
            False,
        ),
        (LinkFailureKind.TLS, None, None, HARD_FAULT_WAIT_NS, HealthFlag.TLS_FAILED, None, False),
        (LinkFailureKind.TIMEOUT, None, None, 0, None, None, False),
    ],
)
def test_a_failed_replacement_is_judged_but_counts_nothing(
    kind: LinkFailureKind,
    status: int | None,
    retry_after_s: int | None,
    delay_ns: int,
    flag: HealthFlag | None,
    report: int | None,
    ban: bool,
) -> None:
    """Hardening finding H3-F1: the failure of a rotation's replacement used to be dropped. It is
    judged like ``fail`` (the wait, the flag, the report, the ban of every host) without counting a
    reconnect, without touching the backoff and without leaving LIVE: the old connection serves."""
    link, _ = policy(jitter=1.0)
    old = link.begin_attempt(T0)
    old.connected()
    link.listed(T0)
    link.replacement(T0 + HOUR_NS)
    decision = link.replacement_failed(
        failure(kind, http_status=status, retry_after_s=retry_after_s)
    )
    assert decision.delay_ns == delay_ns
    assert (decision.flag, decision.report_status, decision.ban_all_hosts) == (flag, report, ban)
    assert decision.report_retry_after_s == (retry_after_s if report is not None else None)
    assert link.flags == (frozenset() if flag is None else {flag})
    assert (link.phase, link.failures, link.active) == (LinkPhase.LIVE, 0, old)
    assert link.reconnect_times(T0 + 2 * HOUR_NS) == ()
    assert link.last_failure is None
    link.begin_attempt(T0 + 2 * HOUR_NS)  # the backoff was not touched: the first wait is 1 s
    assert link.fail(T0 + 2 * HOUR_NS, failure()).delay_ns == 1 * S


def test_the_unplanned_reconnects_of_the_last_hour_are_listed() -> None:
    link, _ = policy()
    for index in range(3):
        link.begin_attempt(T0 + index * S)
        link.fail(T0 + index * S, failure())
    assert link.reconnect_times(T0 + 10 * S) == (T0, T0 + S, T0 + 2 * S)
    assert link.reconnect_times(T0 + HOUR_NS + 1 * S) == (T0 + 2 * S,)
    assert link.reconnect_times(T0 + 10 * S, window_ns=S) == ()
    assert link.last_failure is not None


# --- the attempts a host may see -----------------------------------------------------------------


def test_one_attempt_per_second_per_host() -> None:
    budget = ReconnectBudget(30)
    host = StreamHost.FSTREAM
    assert budget.earliest(host, T0).at_mono_ns == T0
    budget.record(host, T0)
    assert budget.earliest(host, T0).at_mono_ns == T0 + S
    assert budget.earliest(host, T0 + S - 1).at_mono_ns == T0 + S
    assert budget.earliest(host, T0 + S).at_mono_ns == T0 + S
    assert budget.earliest(StreamHost.DSTREAM, T0).at_mono_ns == T0  # the other host is free


def test_the_hourly_cap_makes_the_next_attempt_wait_until_the_window_slides() -> None:
    budget = ReconnectBudget(3)
    host = StreamHost.FSTREAM
    for index in range(3):
        budget.record(host, T0 + index * 2 * S)
    slot = budget.earliest(host, T0 + 10 * S)
    assert slot.capped is True
    assert slot.at_mono_ns == T0 + HOUR_NS  # the first attempt leaves the window after one hour
    after = budget.earliest(host, T0 + HOUR_NS)
    assert after.capped is False
    assert after.at_mono_ns == T0 + HOUR_NS
    assert budget.attempts_in_hour(host, T0 + 10 * S) == 3
    assert budget.attempts_in_hour(host, T0 + HOUR_NS) == 2


def test_the_cap_counts_per_host_and_by_the_hour() -> None:
    budget = ReconnectBudget(2)
    budget.record(StreamHost.FSTREAM, T0)
    budget.record(StreamHost.FSTREAM, T0 + 2 * S)
    assert budget.earliest(StreamHost.DSTREAM, T0 + 3 * S).capped is False
    assert budget.earliest(StreamHost.FSTREAM, T0 + 3 * S).capped is True
    assert budget.cap_waits == 0
    budget.note_cap_wait()
    assert budget.cap_waits == 1


def test_an_ip_ban_blocks_every_host_and_is_never_shortened() -> None:
    budget = ReconnectBudget(30)
    budget.block_all_until(T0 + 120 * S)
    budget.block_all_until(T0 + 60 * S)  # a shorter one does not shorten the ban
    for host in StreamHost:
        assert budget.earliest(host, T0).at_mono_ns == T0 + 120 * S


def test_the_budget_refuses_numbers_that_make_no_sense() -> None:
    with pytest.raises(ValueError, match="max_per_hour"):
        ReconnectBudget(0)
    with pytest.raises(ValueError, match="spacing"):
        ReconnectBudget(5, spacing_ns=-1)


# --- the resume guard ----------------------------------------------------------------------------


def test_the_first_tick_only_primes_the_guard_and_an_ordinary_tick_finds_nothing() -> None:
    guard = ResumeGuard()
    assert guard.tick(T0, 5 * T0) is None
    for index in range(1, 20):
        assert guard.tick(T0 + index * S, 5 * T0 + index * S) is None


def test_a_tick_later_than_period_plus_five_seconds_is_a_late_tick() -> None:
    guard = ResumeGuard()
    guard.prime(T0, 5 * T0)
    limit = WATCHDOG_TICK_NS + LATE_TICK_ALLOWANCE_NS
    assert guard.tick(T0 + limit, 5 * T0 + limit) is None
    finding = guard.tick(T0 + limit + limit + 1, 5 * T0 + limit + limit + 1)
    assert finding is not None
    assert finding.kind is ResumeKind.LATE_TICK
    assert finding.mono_delta_ns == limit + 1


def test_the_late_tick_allowance_is_five_seconds_so_a_busy_loop_is_not_a_resume() -> None:
    """Review B-03: the test above builds its limit from the constants, so it pins only the edge."""
    assert LATE_TICK_ALLOWANCE_NS == 5 * S
    assert WATCHDOG_TICK_NS == 1 * S
    guard = ResumeGuard()
    guard.prime(0, 0)
    assert guard.tick(2 * S, 2 * S) is None  # a busy loop: one second later than the period
    assert guard.tick(8 * S, 8 * S) is None  # exactly period plus allowance (6 s): ordinary
    finding = guard.tick(14 * S + 1, 14 * S + 1)  # one nanosecond more
    assert finding is not None
    assert finding.kind is ResumeKind.LATE_TICK


def test_a_wall_clock_step_with_an_untouched_monotonic_clock_is_a_clock_step() -> None:
    guard = ResumeGuard()
    guard.prime(T0, 5 * T0)
    finding = guard.tick(T0 + S, 5 * T0 + S + 3600 * S)
    assert finding is not None
    assert finding.kind is ResumeKind.CLOCK_STEP
    assert finding.wall_delta_ns == S + 3600 * S
    assert guard.tick(T0 + 2 * S, 5 * T0 + S + 3600 * S + S) is None  # the next tick is ordinary


def test_a_sleep_that_the_monotonic_clock_did_not_count_is_found_by_the_wall_clock() -> None:
    guard = ResumeGuard()
    guard.prime(T0, 5 * T0)
    finding = guard.tick(T0 + S, 5 * T0 + S + 8 * 3600 * S)  # eight hours asleep
    assert finding is not None
    assert finding.kind is ResumeKind.CLOCK_STEP


def test_a_wall_clock_that_wanders_inside_the_allowance_is_not_a_step() -> None:
    guard = ResumeGuard()
    guard.prime(T0, 5 * T0)
    allowance = WALL_CLOCK_ALLOWANCE_NS + S * 100 // 1_000_000
    assert guard.tick(T0 + S, 5 * T0 + S + allowance) is None
    guard.prime(T0 + 2 * S, 5 * T0)
    assert guard.tick(T0 + 3 * S, 5 * T0 + S - allowance - 1) is not None


def test_a_late_tick_wins_when_both_clocks_moved_together() -> None:
    guard = ResumeGuard()
    guard.prime(T0, 5 * T0)
    finding = guard.tick(T0 + 600 * S, 5 * T0 + 600 * S)  # a stalled loop: both clocks agree
    assert finding is not None
    assert finding.kind is ResumeKind.LATE_TICK


def test_the_guard_refuses_a_period_that_makes_no_sense() -> None:
    with pytest.raises(ValueError, match="tick_ns"):
        ResumeGuard(tick_ns=0)
    with pytest.raises(ValueError, match="late_allowance_ns"):
        ResumeGuard(late_allowance_ns=-1)


def test_t11_17_the_first_canary_deadline_runs_from_the_newest_reply() -> None:
    """Chunk B mutant T11-17: a later control reply (the echo of the last chunk) restarts the wait
    for the first canary frame; measuring from the moment the link went LIVE would fail it early."""
    watch = live_watch()
    deadline = make_policy().first_msg_deadline_ms * NS_PER_MS
    watch.acknowledged(T0 + 1 * S)
    watch.listed(T0 + 1 * S)
    watch.acknowledged(T0 + 8 * S)  # the listing of the last chunk
    assert watch.check(T0 + 8 * S + deadline, None) is None  # 18 s after LIVE, 10 s after the reply
    silent = watch.check(T0 + 8 * S + deadline + 1, None)
    assert silent is not None
    assert silent.kind is LinkFailureKind.SUBSCRIPTION_SILENT
