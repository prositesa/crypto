"""The Bybit IP pool (task MV7 ``budget.py``): the share, the pool, the 403 stop, the throttle.

No answer of the captures shows a rate limit (README of ``data``): the numbers are the plan's and
the document's (600 requests per 5 s per IP, a product share of 0.5, a 403 stops every call for
600 s), and the clock is a ``ManualClock``.
"""

import pytest

from tests.unit.adapters.bybit.support import response
from trader.adapters.bybit.budget import (
    BAN_MAXIMUM_S,
    IP_BAN_S,
    IP_POOL_REQUESTS,
    IP_POOL_WINDOW_S,
    PRODUCT_SHARE_DEFAULT,
    THROTTLE_DEFAULT_S,
    BudgetRefusal,
    Lane,
    RefusalReason,
    RequestBudget,
    read_rate_headers,
    share_cap,
)
from trader_domain.clock import NS_PER_S, ManualClock

START_NS = 1_000 * NS_PER_S


def budget() -> tuple[RequestBudget, ManualClock]:
    clock = ManualClock(start_utc_ns=START_NS, start_monotonic_ns=START_NS)
    return RequestBudget(clock), clock


def refusal(action: RequestBudget, lane: Lane = Lane.DATA) -> BudgetRefusal:
    with pytest.raises(BudgetRefusal) as caught:
        action.admit(lane)
    return caught.value


def test_the_documented_pool_and_the_plan_share() -> None:
    assert (IP_POOL_REQUESTS, IP_POOL_WINDOW_S, IP_BAN_S) == (600, 5, 600)
    assert PRODUCT_SHARE_DEFAULT == 0.5
    assert share_cap(IP_POOL_REQUESTS, PRODUCT_SHARE_DEFAULT) == 300
    assert THROTTLE_DEFAULT_S == IP_POOL_WINDOW_S


@pytest.mark.parametrize(("pool", "share"), [(0, 0.5), (600, 0.0), (600, 1.5), (-1, 0.5)])
def test_a_pool_or_share_out_of_range_is_refused(pool: int, share: float) -> None:
    with pytest.raises(ValueError, match="pool"):
        share_cap(pool, share)


def test_a_ban_shorter_than_the_documented_ten_minutes_cannot_be_configured() -> None:
    clock = ManualClock(start_utc_ns=START_NS)
    with pytest.raises(ValueError, match="600"):
        RequestBudget(clock, ban_s=IP_BAN_S - 1)


def test_the_lanes_other_than_protect_use_their_share_of_the_window_only() -> None:
    pool, clock = budget()
    for _ in range(300):
        pool.admit(Lane.DATA)
    refused = refusal(pool)
    assert refused.reason is RefusalReason.SHARE_SPENT
    assert refused.retry_after_ns == IP_POOL_WINDOW_S * NS_PER_S
    # PROTECT still gets the rest of the pool
    pool.admit(Lane.PROTECT)
    clock.advance_ns(IP_POOL_WINDOW_S * NS_PER_S)
    pool.admit(Lane.DATA)


def test_no_lane_may_send_the_request_that_would_overrun_the_venue_pool() -> None:
    pool, clock = budget()
    for _ in range(600):
        pool.admit(Lane.PROTECT)
    assert refusal(pool, Lane.PROTECT).reason is RefusalReason.POOL_FULL
    # the share counts the other lanes only (none used), the pool counts every lane
    assert refusal(pool, Lane.DATA).reason is RefusalReason.POOL_FULL
    clock.advance_ns(IP_POOL_WINDOW_S * NS_PER_S - 1)
    assert refusal(pool, Lane.PROTECT).reason is RefusalReason.POOL_FULL
    clock.advance_ns(1)
    pool.admit(Lane.PROTECT)


def test_a_refund_gives_the_request_back() -> None:
    pool, _ = budget()
    ticket = pool.admit(Lane.DATA)
    assert pool.snapshot().used_in_window == 1
    pool.refund(ticket)
    assert pool.snapshot().used_in_window == 0


def test_a_403_stops_every_lane_for_600_seconds_venue_down() -> None:
    """Mutation M7-4: a 403 that does not stop the pool goes RED here."""
    pool, clock = budget()
    assert pool.record_ip_ban(None) == IP_BAN_S
    assert pool.venue_down
    for lane in Lane:
        refused = refusal(pool, lane)
        assert refused.reason is RefusalReason.VENUE_DOWN
        assert refused.retry_after_ns == IP_BAN_S * NS_PER_S
    clock.advance_ns(IP_BAN_S * NS_PER_S - 1)
    assert refusal(pool, Lane.PROTECT).reason is RefusalReason.VENUE_DOWN
    clock.advance_ns(1)
    assert not pool.snapshot().venue_down
    pool.admit(Lane.DATA)
    snapshot = pool.snapshot()
    assert (snapshot.ip_bans, snapshot.venue_down) == (1, False)


def test_a_longer_retry_after_is_kept_and_a_shorter_one_never_shortens_the_ban() -> None:
    pool, clock = budget()
    assert pool.record_ip_ban(900) == 900
    clock.advance_ns(100 * NS_PER_S)
    assert pool.record_ip_ban(1) == IP_BAN_S  # never below 600 s
    clock.advance_ns(799 * NS_PER_S)
    assert refusal(pool, Lane.PROTECT).reason is RefusalReason.VENUE_DOWN
    clock.advance_ns(NS_PER_S)
    pool.admit(Lane.PROTECT)
    assert pool.record_ip_ban(10**9) == BAN_MAXIMUM_S


def test_a_throttle_holds_the_lanes_other_than_protect() -> None:
    pool, clock = budget()
    assert pool.record_throttle(None) == THROTTLE_DEFAULT_S
    assert refusal(pool).reason is RefusalReason.THROTTLE_ACTIVE
    pool.admit(Lane.PROTECT)
    clock.advance_ns(THROTTLE_DEFAULT_S * NS_PER_S)
    pool.admit(Lane.DATA)
    assert pool.record_throttle(0) == 1
    assert pool.record_throttle(10**9) == BAN_MAXIMUM_S


def test_the_rate_headers_are_read_and_kept_but_decide_nothing() -> None:
    pool, _ = budget()
    ticket = pool.admit(Lane.DATA)
    headers = read_rate_headers(
        response(
            b"{}",
            headers=(
                ("X-Bapi-Limit", "50"),
                ("X-Bapi-Limit-Status", "0"),
                ("X-Bapi-Limit-Reset-Timestamp", "1792105620057"),
            ),
        )
    )
    assert (headers.limit, headers.remaining, headers.reset_ms) == (50, 0, 1_792_105_620_057)
    pool.record_response(ticket, headers)
    assert pool.snapshot().last_rate_headers == headers
    pool.admit(Lane.DATA)  # a remaining of 0 on a public read throttles nothing


def test_an_unreadable_rate_header_is_counted_and_never_converted() -> None:
    pool, _ = budget()
    headers = read_rate_headers(
        response(b"{}", headers=(("x-bapi-limit-status", "-1"), ("x-bapi-limit", "9" * 16)))
    )
    assert headers.malformed == ("x-bapi-limit", "x-bapi-limit-status")
    assert not headers.present
    pool.record_response(pool.admit(Lane.DATA), headers)
    snapshot = pool.snapshot()
    assert (snapshot.unreadable_rate_headers, snapshot.last_rate_headers) == (1, None)


def test_a_public_answer_has_no_rate_headers() -> None:
    headers = read_rate_headers(response(b"{}", headers=(("Traceid", "x"), ("Timenow", "1"))))
    assert not headers.present
    assert headers.malformed == ()
