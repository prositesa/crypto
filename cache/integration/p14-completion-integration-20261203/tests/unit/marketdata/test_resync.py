"""The resync policy (task T12): the hourly allowance, the backoff, the cool-off, the common cause.

Never a retry loop and never a silent book: the seventh rebuild in an hour is refused and the
refusal says until when; a second rebuild waits, a third waits longer; and breaks that hit most
of the books of one link in the same few seconds are the connection's fault, so they are given
back to the allowance and reported once.
"""

from typing import Final

import pytest

from tests.unit.marketdata.support import S
from trader.marketdata.resync import (
    BACKOFF_INITIAL_NS,
    BACKOFF_MAX_NS,
    COMMON_CAUSE_WINDOW_NS,
    HOUR_NS,
    MAX_TRACKED_SYMBOLS,
    ResyncDecision,
    ResyncPolicy,
    ResyncSettings,
    ResyncVerdict,
)

LINK: Final = "fstream/public"
COOLOFF: Final = 600 * S


def make(max_per_hour: int = 6, fraction: float = 0.5) -> ResyncPolicy:
    return ResyncPolicy(
        ResyncSettings(max_per_hour=max_per_hour, cooloff_ns=COOLOFF, common_fraction=fraction)
    )


def ask(policy: ResyncPolicy, symbol: str, now: int, books: int = 25) -> ResyncDecision:
    return policy.request(symbol, LINK, now, books)


# --- the allowance and the backoff ----------------------------------------------------------------


def test_the_first_rebuild_is_immediate_and_each_further_one_waits_twice_as_long() -> None:
    policy = make()
    delays: list[int] = []
    now = 1_000 * S
    for _ in range(6):
        decision = ask(policy, "BTCUSDT", now)
        delays.append(decision.start_at_ns - now)
        now += 100 * S
    assert delays == [0, 1 * S, 2 * S, 4 * S, 8 * S, 16 * S]
    assert BACKOFF_INITIAL_NS == 1 * S


def test_the_wait_never_exceeds_the_longest_wait() -> None:
    policy = make(max_per_hour=40)
    now = 1_000 * S
    longest = 0
    for _ in range(30):
        decision = ask(policy, "BTCUSDT", now)
        longest = max(longest, decision.start_at_ns - now)
        now += 100 * S
        policy.in_window("BTCUSDT", now)
    assert longest == BACKOFF_MAX_NS


def test_the_seventh_rebuild_in_an_hour_is_refused_not_counted_and_says_until_when() -> None:
    policy = make()
    start = 1_000 * S
    for index in range(6):
        decision = ask(policy, "BTCUSDT", start + index * 60 * S)
        assert decision.verdict is not ResyncVerdict.LIMITED
    now = start + 400 * S
    refused = ask(policy, "BTCUSDT", now)
    assert refused.verdict is ResyncVerdict.LIMITED
    assert refused.resyncs_in_window == 6  # the refusal is not counted
    # the oldest counted rebuild leaves the hour at start + 1 h: later than the cool-off
    assert refused.start_at_ns == start + HOUR_NS
    assert policy.limited_until("BTCUSDT", now) == start + HOUR_NS
    assert policy.counters.limited == 1


def test_the_cooloff_is_the_floor_of_a_refusal() -> None:
    policy = make(max_per_hour=2)
    start = 1_000 * S
    ask(policy, "BTCUSDT", start)
    ask(policy, "BTCUSDT", start + 3000 * S)  # 50 minutes later
    now = start + 3300 * S
    refused = ask(policy, "BTCUSDT", now)
    assert refused.verdict is ResyncVerdict.LIMITED
    # the first rebuild leaves the hour in 300 s, but the cool-off is 600 s
    assert refused.start_at_ns == now + COOLOFF


def test_a_refused_symbol_stays_refused_until_the_time_and_is_allowed_after() -> None:
    policy = make(max_per_hour=1)
    start = 1_000 * S
    ask(policy, "BTCUSDT", start)
    first = ask(policy, "BTCUSDT", start + 10 * S)
    assert first.verdict is ResyncVerdict.LIMITED
    again = ask(policy, "BTCUSDT", start + 20 * S)
    assert again.verdict is ResyncVerdict.LIMITED
    assert again.start_at_ns == first.start_at_ns
    later = ask(policy, "BTCUSDT", first.start_at_ns)
    assert later.verdict is ResyncVerdict.START
    assert policy.limited_until("BTCUSDT", first.start_at_ns) is None


def test_the_window_slides_so_old_rebuilds_stop_counting() -> None:
    policy = make()
    start = 1_000 * S
    for index in range(6):
        ask(policy, "BTCUSDT", start + index * 10 * S)
    assert policy.in_window("BTCUSDT", start + 60 * S) == 6
    assert policy.in_window("BTCUSDT", start + HOUR_NS) == 5  # the first one is exactly an hour old
    assert policy.in_window("BTCUSDT", start + HOUR_NS + 100 * S) == 0
    assert ask(policy, "BTCUSDT", start + HOUR_NS + 100 * S).verdict is ResyncVerdict.START


def test_symbols_are_rationed_independently() -> None:
    policy = make(max_per_hour=1)
    ask(policy, "BTCUSDT", 1_000 * S)
    assert ask(policy, "BTCUSDT", 1_001 * S).verdict is ResyncVerdict.LIMITED
    other = ask(policy, "ETHUSDT", 1_200 * S, books=25)
    assert other.verdict is ResyncVerdict.START


def test_forget_drops_the_window_and_the_refusal() -> None:
    policy = make(max_per_hour=1)
    ask(policy, "BTCUSDT", 1_000 * S)
    ask(policy, "BTCUSDT", 1_001 * S)
    policy.forget("BTCUSDT")
    assert policy.in_window("BTCUSDT", 1_002 * S) == 0
    assert policy.limited_until("BTCUSDT", 1_002 * S) is None


def test_the_table_of_windows_is_bounded() -> None:
    policy = make()
    now = 1_000 * S
    for index in range(MAX_TRACKED_SYMBOLS + 50):
        ask(policy, f"SYM{index}", now + index * 10 * S, books=1000)
    assert len(policy._windows) <= MAX_TRACKED_SYMBOLS


# --- the common cause -----------------------------------------------------------------------------


def test_half_of_the_books_of_a_link_breaking_together_is_the_connections_fault() -> None:
    policy = make()
    now = 1_000 * S
    books = 10
    found = None
    for index in range(5):
        decision = ask(policy, f"S{index}", now + index * S, books)
        if index < 4:
            assert not decision.common_cause
        found = decision
    assert found is not None
    assert found.common_cause is True
    assert found.verdict is ResyncVerdict.START
    assert found.common_symbols == ("S0", "S1", "S2", "S3", "S4")
    assert policy.counters.common_cause_events == 1


def test_a_common_cause_gives_the_counted_rebuilds_back() -> None:
    policy = make()
    now = 1_000 * S
    for index in range(5):
        ask(policy, f"S{index}", now + index * S, 10)
    for index in range(5):
        assert policy.in_window(f"S{index}", now + 5 * S) == 0
    assert policy.counters.refunded == 4  # the first four were counted before the pattern showed


def test_breaks_that_are_far_apart_in_time_are_not_a_common_cause() -> None:
    policy = make()
    now = 1_000 * S
    for index in range(10):
        decision = ask(policy, f"S{index}", now + index * (COMMON_CAUSE_WINDOW_NS + S), 10)
        assert not decision.common_cause


def test_breaks_on_different_links_are_not_pooled() -> None:
    policy = make()
    now = 1_000 * S
    for index in range(3):
        policy.request(f"A{index}", "fstream/public", now, 4)
        decision = policy.request(f"B{index}", "dstream/public", now, 100)
        assert not decision.common_cause


def test_one_book_alone_cannot_be_a_common_cause() -> None:
    policy = make(fraction=0.1)
    decision = policy.request("BTCUSDT", LINK, 1_000 * S, 1)
    assert decision.common_cause is False


def test_two_books_on_a_link_both_breaking_are_a_common_cause() -> None:
    policy = make()
    policy.request("A", LINK, 1_000 * S, 2)
    decision = policy.request("B", LINK, 1_001 * S, 2)
    assert decision.common_cause is True


def test_the_same_book_breaking_twice_is_one_book() -> None:
    policy = make()
    now = 1_000 * S
    policy.request("A", LINK, now, 10)
    decision = policy.request("A", LINK, now + S, 10)
    assert not decision.common_cause


def test_the_table_of_windows_holds_a_thousand_symbols_so_no_hourly_count_is_lost() -> None:
    """Review B-06 (T12-12): a small table forgets the oldest window and its count starts over."""
    assert MAX_TRACKED_SYMBOLS == 1024
    policy = make()
    for index in range(6):  # six symbols, ten seconds apart, on a link with many books
        ask(policy, f"S{index}", 1_000 * S + index * 10 * S, books=100)
    assert policy.in_window("S0", 1_060 * S) == 1  # the first symbol's window is still there
    assert policy.in_window("S5", 1_060 * S) == 1


def test_a_common_cause_needs_the_share_of_the_books_rounded_up() -> None:
    """Review B-06 (T12-14): of five books at one half, two broken books are not a pattern."""
    policy = make(fraction=0.5)
    now = 1_000 * S
    assert not ask(policy, "A", now, books=5).common_cause
    assert not ask(policy, "B", now + 1 * S, books=5).common_cause  # 2 of 5: below ceil(2.5) = 3
    third = ask(policy, "C", now + 2 * S, books=5)
    assert third.common_cause  # 3 of 5
    assert third.common_symbols == ("A", "B", "C")


# --- the numbers ----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "kwargs",
    [
        {"max_per_hour": 0, "cooloff_ns": 1, "common_fraction": 0.5},
        {"max_per_hour": True, "cooloff_ns": 1, "common_fraction": 0.5},
        {"max_per_hour": 1, "cooloff_ns": 0, "common_fraction": 0.5},
        {"max_per_hour": 1, "cooloff_ns": 1, "common_fraction": 0.0},
        {"max_per_hour": 1, "cooloff_ns": 1, "common_fraction": 1.5},
        {"max_per_hour": 1, "cooloff_ns": 1, "common_fraction": 1},
        {"max_per_hour": 1, "cooloff_ns": 1, "common_fraction": float("nan")},
    ],
)
def test_the_settings_refuse_numbers_no_configuration_could_hold(kwargs: dict[str, object]) -> None:
    with pytest.raises(ValueError, match="must be"):
        ResyncSettings(**kwargs)  # type: ignore[arg-type]


def test_a_common_cause_gives_back_every_rebuild_of_the_burst_not_only_one() -> None:
    policy = make()
    now = 1_000 * S
    ask(policy, "S0", now, 10)
    ask(policy, "S0", now + S, 10)  # the same book broke twice inside the burst
    assert policy.in_window("S0", now + S) == 2
    for index in range(1, 5):
        ask(policy, f"S{index}", now + (index + 1) * S, 10)
    assert policy.in_window("S0", now + 6 * S) == 0


def test_the_burst_needs_at_least_two_broken_books_however_small_the_fraction() -> None:
    policy = make(fraction=0.5)
    first = policy.request("A", LINK, 1_000 * S, 2)  # one of two is exactly half: still one book
    assert first.common_cause is False
    second = policy.request("B", LINK, 1_001 * S, 2)
    assert second.common_cause is True
    tiny = make(fraction=0.01)
    assert tiny.request("A", LINK, 1_000 * S, 100).common_cause is False


def test_a_break_on_another_link_does_not_make_a_common_cause_of_the_first() -> None:
    policy = make()
    policy.request("A0", "fstream/public", 1_000 * S, 2)
    other = policy.request("B0", "dstream/public", 1_001 * S, 2)
    assert other.common_cause is False  # one book of each link is not half of anything
    again = policy.request("A1", "fstream/public", 1_002 * S, 2)
    assert again.common_cause is True
    assert again.common_symbols == ("A0", "A1")
