"""Private-session state uses the existing Relay subscription and real Liveness owner."""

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
