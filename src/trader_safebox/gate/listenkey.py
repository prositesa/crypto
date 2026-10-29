"""sbox's own Binance user-stream listenKey: create and keepalive, never DELETE (SI5, ATK-21).

Owner document: .cache/si-design/PLAN.md 4.4 (stream.attach: core never receives a listenKey;
    no verb returns one), 4.6 (POST and PUT /fapi/v1/listenKey and /dapi/v1/listenKey, sbox's own
    user stream only; DELETE refused by name), section 5 law 4 (a listenKey is a secret) and task
    SI5 (listenKey create and keepalive for sbox's own user stream; mutation "listenKey DELETE
    allowed").

A listenKey is a bearer capability for reading his account stream. It lives only in a
``ListenKey`` holder (no repr, str, format, copy or pickle of its value), is never journaled,
recorded, answered or relayed, and its one use is the private stream path of websock.py.

The requests are the SI2 rows BN-UM/CM-LISTEN-KEY-NEW and -KEEP, built with minter GUARD and no
parameters, authenticated with the API key header alone (Binance's USER_STREAM security: no
timestamp and no signature), costed in the G18 GUARD lane and sent once each on a single-use
connection of the read pool (never a write thread). A keepalive the venue does not answer with
200 means the key is gone: the session creates a new one and reopens its stream.
"""

import json
import re
from types import MappingProxyType
from typing import Final, NoReturn

from trader_safebox import sign, venues
from trader_safebox.gate.http import ConnectError
from trader_safebox.gate.senders import (
    REQUEST_TIMEOUT_S,
    KeySource,
    Opener,
    PoolStoppedError,
    SenderPool,
)
from trader_safebox.gate.server import Delivered, Undelivered
from trader_safebox.gate.weight import WeightBook
from trader_safebox.guard.rules import Lane
from trader_safebox.vault.clock import Clock
from trader_safebox.vault.errors import VaultError
from trader_safebox.wire import FaultPhase, Venue

LISTEN_ROWS: Final = MappingProxyType(
    {
        "USD_M": ("BN-UM-LISTEN-KEY-NEW", "BN-UM-LISTEN-KEY-KEEP"),
        "COIN_M": ("BN-CM-LISTEN-KEY-NEW", "BN-CM-LISTEN-KEY-KEEP"),
    }
)
LISTEN_METHODS: Final = frozenset({"POST", "PUT"})
"""The only methods sbox ever sends to a listenKey path: never DELETE (4.6)."""
KEEPALIVE_S: Final = 1_800
"""A Binance listenKey lapses after 60 minutes without a keepalive; sbox renews it every 30."""
LISTEN_BODY_CAP: Final = 4_096
_LISTEN_KEY_RE: Final = re.compile(r"[A-Za-z0-9_-]{1,128}", re.ASCII)
_API_KEY_HEADER: Final = "X-MBX-APIKEY"
_OK: Final = 200
_NS_PER_MS: Final = 1_000_000


class ListenKey:
    """One user-stream listenKey of one Binance segment; its value never leaves this holder
    except as the stream path given to the WebSocket connect of sbox's own session."""

    __slots__ = ("_segment", "_value")

    def __init__(self, segment: str, value: str) -> None:
        if (
            segment not in LISTEN_ROWS
            or type(value) is not str
            or _LISTEN_KEY_RE.fullmatch(value) is None
        ):
            raise ValueError("listenKey refused")
        self._segment = segment
        self._value = value

    def __repr__(self) -> str:
        return "ListenKey(***)"

    def __str__(self) -> str:
        return "ListenKey(***)"

    def __format__(self, format_spec: str) -> str:
        return "ListenKey(***)"

    def __copy__(self) -> NoReturn:
        raise TypeError("a listenKey is not copied")

    def __deepcopy__(self, memo: dict[int, object]) -> NoReturn:
        raise TypeError("a listenKey is not copied")

    def __reduce__(self) -> NoReturn:
        raise TypeError("a listenKey is not serialized")

    def __reduce_ex__(self, protocol: object) -> NoReturn:
        raise TypeError("a listenKey is not serialized")

    @property
    def segment(self) -> str:
        return self._segment

    def stream_path(self) -> str:
        """The user-stream path of the private session (websock.py) and nothing else."""
        return "/ws/" + self._value


class ListenKeys:
    """Create and keep alive sbox's own listenKeys; there is no delete."""

    def __init__(
        self,
        *,
        keys: KeySource,
        opener: Opener,
        pool: SenderPool,
        weights: WeightBook,
        clock: Clock,
        timeout_s: float = REQUEST_TIMEOUT_S,
    ) -> None:
        self._keys = keys
        self._opener = opener
        self._pool = pool
        self._weights = weights
        self._clock = clock
        self._timeout = timeout_s

    def create(self, segment: str) -> ListenKey | None:
        """A new listenKey of ``segment`` (USD_M or COIN_M), or None."""
        answer = self._send(segment, keep=False)
        if not isinstance(answer, Delivered) or answer.status != _OK:
            return None
        try:
            document: object = json.loads(answer.body.decode("ascii"))
        except (UnicodeError, ValueError, RecursionError):
            return None
        if not isinstance(document, dict) or set(document) != {"listenKey"}:
            return None
        try:
            return ListenKey(segment, document["listenKey"])
        except ValueError:
            return None

    def keepalive(self, key: ListenKey) -> bool:
        """True when the venue extended ``key``; False means it is gone (create a new one)."""
        if type(key) is not ListenKey:
            return False
        answer = self._send(key.segment, keep=True)
        return isinstance(answer, Delivered) and answer.status == _OK

    def _request(self, segment: str, *, keep: bool) -> tuple[sign.SignedRequest, int] | None:
        """The SI2 row's request with the API key header, and its G18 weight; None: refused."""
        rows = LISTEN_ROWS.get(segment)
        key = self._keys.key(Venue.BINANCE)
        if rows is None or key is None:
            return None
        try:
            canonical = venues.build(
                Venue.BINANCE, segment, rows[1 if keep else 0], {}, minter=venues.Minter.GUARD
            )
            if canonical.method not in LISTEN_METHODS or canonical.query or canonical.body:
                return None
            request = sign.signed(sign.snapshot(canonical), ((_API_KEY_HEADER, key.api_key_id),))
        except (
            venues.AllowlistRefusedError,
            venues.AllowlistDataError,
            sign.SigningRefusedError,
            VaultError,
        ):
            return None
        return request, canonical.weight

    def _send(self, segment: str, *, keep: bool) -> Delivered | Undelivered:
        built = self._request(segment, keep=keep)
        if built is None:
            return Undelivered(FaultPhase.CONNECT)
        request, weight = built
        now_ms = self._clock.monotonic_ns() // _NS_PER_MS
        self._weights.charge(Venue.BINANCE, Lane.GUARD, weight, now_ms=now_ms)
        try:
            return self._pool.run(request.host, protect=False, work=lambda: self._exchange(request))
        except PoolStoppedError:
            return Undelivered(FaultPhase.CONNECT)

    def _exchange(self, request: sign.SignedRequest) -> Delivered | Undelivered:
        try:
            connection = self._opener.open(Venue.BINANCE, request.host)
        except ConnectError:
            return Undelivered(FaultPhase.CONNECT)
        return connection.exchange(request, timeout_s=self._timeout, body_cap=LISTEN_BODY_CAP)
