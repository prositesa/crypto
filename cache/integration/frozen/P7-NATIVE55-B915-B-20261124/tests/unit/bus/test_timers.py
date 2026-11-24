"""P5 E11 Timers: one monotonic deadline heap over the injected clock (AR-E-01)."""

from typing import cast

import pytest
from hypothesis import given
from hypothesis import strategies as st

from trader.bus.timers import Due, Timers, TimersError
from trader_domain.clock import Clock, ManualClock

START = 5_000


def timers() -> tuple[Timers, ManualClock]:
    clock = ManualClock(1_800_000_000_000_000_000, START)
    return Timers(clock), clock


def test_due_timers_come_out_in_deadline_then_arm_order_exactly_once() -> None:
    heap, clock = timers()
    heap.schedule("late", START + 30)
    heap.schedule("tie-first", START + 10)
    heap.schedule("tie-second", START + 10)
    heap.schedule("early", START + 5)
    assert heap.next_deadline_ns() == START + 5
    assert heap.pop_due() == ()
    clock.advance_ns(10)
    assert heap.pop_due() == (
        Due("early", START + 5),
        Due("tie-first", START + 10),
        Due("tie-second", START + 10),
    )
    assert heap.pop_due() == ()
    assert len(heap) == 1
    clock.advance_ns(20)
    assert heap.pop_due() == (Due("late", START + 30),)
    assert heap.next_deadline_ns() is None
    assert len(heap) == 0


def test_rearm_replaces_and_cancel_disarms_without_an_early_or_stale_fire() -> None:
    heap, clock = timers()
    heap.schedule("report", START + 10)
    heap.schedule("report", START + 50)  # re-armed later: the first deadline is gone
    heap.schedule("settle", START + 20)
    assert heap.deadline_ns("report") == START + 50
    assert heap.cancel("settle") is True
    assert heap.cancel("settle") is False
    assert heap.deadline_ns("settle") is None
    clock.advance_ns(49)
    assert heap.pop_due() == ()
    assert heap.next_deadline_ns() == START + 50
    clock.advance_ns(1)
    assert heap.pop_due() == (Due("report", START + 50),)
    assert heap.cancel("report") is False


def test_a_deadline_already_passed_is_due_at_the_next_poll() -> None:
    heap, clock = timers()
    clock.advance_ns(100)
    heap.schedule("missed", START)
    assert heap.pop_due() == (Due("missed", START),)


@pytest.mark.parametrize("deadline", [-1, 1.5, True, "1"])
def test_deadline_must_be_a_native_non_negative_integer(deadline: object) -> None:
    heap, _ = timers()
    with pytest.raises(TimersError, match="TIMERS_DEADLINE_REFUSED"):
        heap.schedule("x", cast("int", deadline))
    assert len(heap) == 0


@pytest.mark.parametrize("name", ["", 1, None])
def test_name_must_be_a_non_empty_string(name: object) -> None:
    heap, _ = timers()
    with pytest.raises(TimersError, match="TIMERS_NAME_REQUIRED"):
        heap.schedule(cast("str", name), START)


def test_a_rewound_monotonic_clock_is_refused_and_nothing_fires() -> None:
    class Rewinding:
        def __init__(self) -> None:
            self.values = [START, START + 10, START + 9]

        def monotonic_ns(self) -> int:
            return self.values.pop(0)

    heap = Timers(cast("Clock", Rewinding()))
    heap.schedule("x", START)
    assert heap.pop_due() == (Due("x", START),)
    heap.schedule("y", START)
    with pytest.raises(TimersError, match="TIMERS_CLOCK_REWOUND"):
        heap.pop_due()
    assert heap.deadline_ns("y") == START


@pytest.mark.parametrize("value", [-1, 1.0])
def test_a_non_native_clock_reading_is_refused(value: object) -> None:
    class Bad:
        def monotonic_ns(self) -> object:
            return value

    with pytest.raises(TimersError, match="TIMERS_CLOCK_REFUSED"):
        Timers(cast("Clock", Bad()))


_OPS = st.lists(
    st.one_of(
        st.tuples(st.just("arm"), st.sampled_from("abcde"), st.integers(0, 60)),
        st.tuples(st.just("cancel"), st.sampled_from("abcde"), st.just(0)),
        st.tuples(st.just("tick"), st.just(""), st.integers(0, 15)),
    ),
    max_size=40,
)


@given(_OPS)
def test_heap_matches_a_plain_reference_model(ops: list[tuple[str, str, int]]) -> None:
    """Against a dict of name -> (deadline, arm order): same due set, same order, no repeat."""
    heap, clock = timers()
    model: dict[str, tuple[int, int]] = {}
    order = 0
    for op, name, value in ops:
        if op == "arm":
            order += 1
            model[name] = (START + value, order)
            heap.schedule(name, START + value)
        elif op == "cancel":
            assert heap.cancel(name) is (model.pop(name, None) is not None)
        else:
            clock.advance_ns(value)
            now = clock.monotonic_ns()
            expected = sorted(
                (item for item in model.items() if item[1][0] <= now), key=lambda item: item[1]
            )
            assert heap.pop_due() == tuple(Due(name, armed[0]) for name, armed in expected)
            for name_due, _ in expected:
                del model[name_due]
        assert len(heap) == len(model)
        earliest = min((armed[0] for armed in model.values()), default=None)
        assert heap.next_deadline_ns() == earliest
