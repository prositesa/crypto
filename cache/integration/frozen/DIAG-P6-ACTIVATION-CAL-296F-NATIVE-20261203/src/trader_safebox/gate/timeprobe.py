"""The keyless time reads behind the exchange clocks (task SI5; 4.5 the fail-closed table, 6.D
Clock).

Owner document: .cache/si-design/PLAN.md task SI5 "exchange clock estimators from the keyless
    time endpoints (Kraken: the serverTime of the keyless tickers/PF_USDTUSD read and of signed
    responses; 6.D Clock)". ``ExchangeClocks`` calls the probe when a venue's offset is unknown;
    the probe never blocks: one read runs on the read pool, costed on G18's GUARD lane at the
    allow-list's weight, and feeds ``add_sample`` (or ``probe_failed``). A Cloudflare 429, 1015 or
    403 on Kraken's keyless read is a relay block (``note_relay_block``: no Kraken probe for
    600 s); Kraken's exempt requests are signed without a sample meanwhile (clock.py).

The requests are built by the allow-list (``venues.build_read``, GET, empty body, no key) and
sent on a fresh single-use connection; nothing here signs.
"""

import datetime
import json
import threading
from collections.abc import Callable
from typing import Final

from trader_safebox import venues
from trader_safebox.gate.clock import ExchangeClocks
from trader_safebox.gate.http import ConnectError, EgressError
from trader_safebox.gate.senders import Opener, PoolStoppedError, SenderPool
from trader_safebox.gate.server import Delivered, Events
from trader_safebox.gate.weight import WeightBook
from trader_safebox.guard.rules import Lane
from trader_safebox.sign import SignedRequest
from trader_safebox.vault.clock import Clock
from trader_safebox.venues.common import AllowlistDataError, AllowlistRefusedError
from trader_safebox.wire import Venue

TIME_READS: Final = {
    Venue.BINANCE: ("USD_M", "/fapi/v1/time"),
    Venue.BYBIT: ("BYBIT_LINEAR", "/v5/market/time"),
    Venue.OKX: ("OKX_SWAP", "/api/v5/public/time"),
    Venue.KRAKEN: ("KRAKEN_PF", "/derivatives/api/v3/tickers/PF_USDTUSD"),
}
"""The keyless time read of each venue (6.D Clock for Kraken)."""
PROBE_TIMEOUT_S: Final = 5.0
PROBE_BODY_CAP: Final = 65_536
RELAY_BLOCK_STATUSES: Final = frozenset({403, 429})
CLOUDFLARE_1015: Final = "1015"
_OK: Final = 200
_NS_PER_MS: Final = 1_000_000


def _number(value: object) -> int | None:
    if type(value) is int and value > 0:
        return value
    if type(value) is str and value.isdigit():
        return int(value)
    return None


def server_ms(venue: Venue, body: bytes) -> int | None:  # noqa: PLR0911 - one form per venue
    """The venue's server time in ms from its keyless time answer, or None."""
    try:
        value: object = json.loads(body)
    except ValueError:
        return None
    if not isinstance(value, dict):
        return None
    if venue is Venue.BINANCE:
        return _number(value.get("serverTime"))
    if venue is Venue.BYBIT:
        return _number(value.get("time"))
    if venue is Venue.OKX:
        data = value.get("data")
        first = data[0] if isinstance(data, list) and data else None
        return _number(first.get("ts")) if isinstance(first, dict) else None
    text = value.get("serverTime")
    if type(text) is not str:
        return None
    try:
        moment = datetime.datetime.fromisoformat(text)
    except ValueError:
        return None
    if moment.tzinfo is None:
        return None
    return int(moment.timestamp() * 1000)


def _relay_block(result: Delivered) -> bool:
    if result.status in RELAY_BLOCK_STATUSES:
        return True
    return CLOUDFLARE_1015.encode() in result.body[:2048] and result.status != _OK


class TimeProbe:
    """``ExchangeClocks``' probe: one keyless time read per call, on the read pool."""

    def __init__(
        self,
        *,
        opener: Opener,
        pool: SenderPool,
        weights: WeightBook,
        events: Events,
        clock: Clock,
        spawn: Callable[[Callable[[], None]], None] | None = None,
    ) -> None:
        self._opener = opener
        self._pool = pool
        self._weights = weights
        self._events = events
        self._clock = clock
        self._spawn = spawn or _thread
        self._clocks: ExchangeClocks | None = None

    def attach(self, clocks: ExchangeClocks) -> None:
        self._clocks = clocks

    def __call__(self, venue: Venue) -> None:
        self._spawn(lambda: self._read_once(venue))

    def _read_once(self, venue: Venue) -> None:
        clocks = self._clocks
        if clocks is None:
            return
        segment, path = TIME_READS[venue]
        try:
            canonical = venues.build_read(venue, segment, path, {})
        except (AllowlistRefusedError, AllowlistDataError):
            clocks.probe_failed(venue)
            return
        try:
            self._pool.run(
                canonical.host, protect=False, work=lambda: self._read(venue, canonical, clocks)
            )
        except PoolStoppedError:
            clocks.probe_failed(venue)

    def _read(
        self, venue: Venue, canonical: venues.CanonicalRequest, clocks: ExchangeClocks
    ) -> None:
        now_ms = self._clock.monotonic_ns() // _NS_PER_MS
        for event in self._weights.charge(venue, Lane.GUARD, canonical.weight, now_ms=now_ms):
            self._events.record(event.value, {"venue": venue.value})
        request = SignedRequest(
            method=canonical.method,
            host=canonical.host,
            path=canonical.path,
            query=canonical.query,
            body=b"",
            headers=canonical.nonsecret_headers,
        )
        sent_utc, sent_mono = self._clock.now_utc_ns(), self._clock.monotonic_ns()
        try:
            connection = self._opener.open(venue, canonical.host)
        except (ConnectError, EgressError):
            clocks.probe_failed(venue)
            return
        result = connection.exchange(request, timeout_s=PROBE_TIMEOUT_S, body_cap=PROBE_BODY_CAP)
        received_utc, received_mono = self._clock.now_utc_ns(), self._clock.monotonic_ns()
        if not isinstance(result, Delivered):
            clocks.probe_failed(venue)
            return
        if venue is not Venue.KRAKEN:
            # Kraken's after-429 rule covers a 429, a 1015 page or a 403 on a SIGNED call
            # (6.D G18); on the keyless read it is a relay block of the probe only.
            self._note(venue, result)
        found = server_ms(venue, result.body) if result.status == _OK else None
        if venue is Venue.KRAKEN and _relay_block(result):
            clocks.note_relay_block(venue)
        if found is None:
            clocks.probe_failed(venue)
            return
        clocks.add_sample(
            venue,
            server_ms=found,
            sent_utc_ns=sent_utc,
            received_utc_ns=received_utc,
            sent_mono_ns=sent_mono,
            received_mono_ns=received_mono,
        )

    def _note(self, venue: Venue, result: Delivered) -> None:
        events = self._weights.note_response(
            venue,
            status=result.status,
            headers=result.headers,
            now_ms=self._clock.monotonic_ns() // _NS_PER_MS,
        )
        for event in events:
            self._events.record(event.value, {"venue": venue.value})


def _thread(work: Callable[[], None]) -> None:
    threading.Thread(target=work, name="sbox-time-probe", daemon=True).start()
