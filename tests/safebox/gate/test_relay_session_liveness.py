"""Private-session state uses the existing Relay subscription and real Liveness owner."""

import threading

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from trader_safebox.gate.relay import Relay, SessionStatus
from trader_safebox.gate.websock import STREAMS, Liveness
from trader_safebox.wire import Venue


def test_original_session_snapshot_and_transitions_are_ordered_for_scoped_subscriber() -> None:
    spec = next(row for row in STREAMS if row.venue is Venue.BINANCE and row.segment == "USD_M")
    relay = Relay()
    live = Liveness((spec,))
    live.bind_relay(relay)
    scoped, legacy = relay.attach(Venue.BINANCE), relay.attach(Venue.BINANCE)
    relay.observe_session(scoped, spec.segment)
    assert scoped.drain() == [SessionStatus("USD_M", "UNKNOWN", 0)]
    assert live.up(spec)
    relay.publish(Venue.BINANCE, "original-frame")
    live.down(spec)
    assert scoped.drain() == [
        SessionStatus("USD_M", "LIVE", 1),
        "original-frame",
        SessionStatus("USD_M", "DOWN", 2),
    ]
    assert legacy.drain() == ["original-frame"]
    later = relay.attach(Venue.BINANCE)
    relay.observe_session(later, spec.segment)
    assert later.drain() == [SessionStatus("USD_M", "DOWN", 2)]
    # A delayed producer notification cannot revive a retired generation.
    relay.session_transition(Venue.BINANCE, SessionStatus("USD_M", "LIVE", 1))
    assert scoped.drain() == []
    assert later.drain() == []


def test_two_sessions_publish_in_order_without_locking_the_doorbell(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    swap = next(row for row in STREAMS if row.venue is Venue.OKX and row.segment == "OKX_SWAP")
    business = next(
        row for row in STREAMS if row.venue is Venue.OKX and row.segment == "OKX_BUSINESS"
    )
    relay = Relay()
    live = Liveness((swap, business))
    live.bind_relay(relay)
    subscription = relay.attach(Venue.OKX)
    relay.observe_session(subscription, "OKX_SWAP")
    assert not live.up(swap)
    assert live.up(business)
    subscription.drain()
    down_arrived, allow_down, up_finished = threading.Event(), threading.Event(), threading.Event()
    notify = relay._notify_subscriptions
    errors: list[BaseException] = []

    def held_notify(subscriptions: tuple[object, ...]) -> None:
        if threading.current_thread().name == "held-down-notification":
            down_arrived.set()
            if not allow_down.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                raise TimeoutError("held notification did not retire")
        notify(subscriptions)  # type: ignore[arg-type]

    def change(*, down: bool) -> None:
        try:
            if down:
                live.down(business)
            else:
                assert live.up(business)
                up_finished.set()
        except BaseException as error:  # noqa: BLE001 -- Preserve thread failure for the test.
            errors.append(error)

    monkeypatch.setattr(relay, "_notify_subscriptions", held_notify)
    down_thread = threading.Thread(
        target=change, kwargs={"down": True}, name="held-down-notification"
    )
    up_thread = threading.Thread(target=change, kwargs={"down": False})
    try:
        down_thread.start()
        assert down_arrived.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
        up_thread.start()
        assert up_finished.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
    finally:
        allow_down.set()
        down_thread.join(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
        if up_thread.ident is not None:
            up_thread.join(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
    assert not down_thread.is_alive()
    assert not up_thread.is_alive()
    assert errors == []
    assert subscription.drain() == [
        SessionStatus("OKX_SWAP", "DOWN", 3),
        SessionStatus("OKX_SWAP", "LIVE", 4),
    ]
