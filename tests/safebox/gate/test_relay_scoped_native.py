"""The producer's real private-session scope survives an opted-in relay.

Loopback TLS, test keys and the FakeBinance venue are the existing fixtures;
this is not evidence of live account authority.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from tests.safebox.gate.test_websock import running
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from trader_safebox.gate.relay import STREAM_VERB

if TYPE_CHECKING:
    from tests.safebox.gate.loopback import Certs
    from tests.safebox.gate.test_relay import Core
    from tests.safebox.gate.test_websock import BinanceWorld

pytest_plugins = ("tests.safebox.gate.test_relay", "tests.safebox.gate.test_websock")


def test_original_binance_session_scope_survives_opted_in_relay(
    core: Core, certs: Certs, binance: BinanceWorld
) -> None:
    core.send(STREAM_VERB, {"venue": "BINANCE"})
    assert core.payload() == {"attached": "BINANCE"}
    owner = binance.session(certs, core.relay)
    stop, thread = running(owner)
    try:
        assert binance.ws.subscribed.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
        event = '{"e":"ORDER_TRADE_UPDATE","o":{"c":"legacy-test"}}'
        binance.ws.push(event)
        legacy = core.payload()
        if "gap" in legacy:
            legacy = core.payload()
        assert legacy.get("frame") == event
        assert set(legacy) == {"frame", "seq", "venue"}
        core.send(STREAM_VERB, {"venue": "BINANCE", "segment": "USD_M"})
        status = core.payload()
        assert status["state"] == "LIVE"
        assert status["segment"] == "USD_M"
        generation = status["generation"]
        assert type(generation) is int
        assert generation > 0
        core.send(STREAM_VERB, {"venue": "BINANCE", "scoped_frames": True})
        assert core.payload() == {"scoped": "BINANCE"}
        scoped_event = '{"e":"ORDER_TRADE_UPDATE","o":{"c":"scoped-test"}}'
        binance.ws.push(scoped_event)
        tagged = core.payload()
        assert tagged["frame"] == scoped_event
        assert tagged["venue"] == "BINANCE"
        assert tagged["segment"] == "USD_M"
        assert tagged["generation"] == generation
        assert type(tagged["seq"]) is int
    finally:
        stop.set()
        thread.join(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
        assert not thread.is_alive()
