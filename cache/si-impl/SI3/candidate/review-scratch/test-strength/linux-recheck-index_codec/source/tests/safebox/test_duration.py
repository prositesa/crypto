"""Operational duration only; recording Event controls do not wait five seconds."""

import threading
from typing import TYPE_CHECKING, Any

import pytest

from trader_safebox import _duration

if TYPE_CHECKING:
    from collections.abc import Callable


@pytest.mark.parametrize(
    ("duration", "seconds"),
    [(1, 0.000000001), (125_000_000, 0.125), (5_000_000_000, 5.0)],
)
def test_one_local_event_receives_the_exact_bounded_timeout(
    duration: int, seconds: float, monkeypatch: pytest.MonkeyPatch
) -> None:
    created: list[object] = []
    waits: list[float | None] = []

    class Event:
        def wait(self, timeout: float | None = None) -> bool:
            waits.append(timeout)
            return False

    def construct() -> Event:
        result = Event()
        created.append(result)
        return result

    monkeypatch.setattr(threading, "Event", construct)
    wait: Callable[[int], object] = _duration._wait_ns
    assert wait(duration) is None
    assert len(created) == 1
    assert waits == [seconds]
    assert _duration.VAULT_LOCK_WAIT_NS == 5_000_000_000


def test_zero_returns_without_constructing_an_event(monkeypatch: pytest.MonkeyPatch) -> None:
    called: list[bool] = []

    def construct() -> None:
        called.append(True)
        raise AssertionError("zero duration constructed an Event")

    monkeypatch.setattr(threading, "Event", construct)
    wait: Callable[[int], object] = _duration._wait_ns
    assert wait(0) is None
    assert called == []


@pytest.mark.parametrize("value", [-1, 5_000_000_001, True, False, 1.0, "1", None])
def test_invalid_duration_refuses_before_event_construction(
    value: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    called: list[bool] = []

    def construct() -> None:
        called.append(True)
        raise AssertionError("invalid duration constructed an Event")

    monkeypatch.setattr(threading, "Event", construct)
    with pytest.raises(
        ValueError, match=r"^vault duration must be native nanoseconds within five seconds$"
    ):
        _duration._wait_ns(value)
    assert called == []


def test_foreign_integer_protocols_are_not_called(monkeypatch: pytest.MonkeyPatch) -> None:
    called: list[str] = []

    class Donor(int):
        def __le__(self, other: object) -> bool:
            called.append("compare")
            raise AssertionError

        def __truediv__(self, other: object) -> float:
            called.append("divide")
            raise AssertionError

    def construct() -> None:
        called.append("event")
        raise AssertionError

    monkeypatch.setattr(threading, "Event", construct)
    with pytest.raises(
        ValueError, match=r"^vault duration must be native nanoseconds within five seconds$"
    ):
        _duration._wait_ns(Donor(1))
    assert called == []


@pytest.mark.parametrize(
    "original", [OSError("wait-fault"), KeyboardInterrupt("wait-control"), SystemExit("wait-exit")]
)
def test_native_wait_does_not_replace_an_original_failure(
    original: BaseException, monkeypatch: pytest.MonkeyPatch
) -> None:
    called: list[float | None] = []

    class Event:
        def wait(self, timeout: float | None = None) -> bool:
            called.append(timeout)
            raise original

    monkeypatch.setattr(threading, "Event", Event)
    with pytest.raises(type(original)) as caught:
        _duration._wait_ns(125_000_000)
    assert caught.value is original
    assert called == [0.125]


def test_native_duration_read_is_nondecreasing_without_a_wall_clock() -> None:
    first = _duration._monotonic_ns()
    second = _duration._monotonic_ns()
    assert type(first) is type(second) is int
    assert second >= first
