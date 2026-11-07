"""P5 E5 atomic A/B emergency settings, names only and never credentials.

No default setting, LIVE flag, account balance or permission proof is created.
This bounded capture is not the full RC-C01 inventory or emergency readiness.
Composition must bind audit -> EC fsync -> database commit (RC-C03), and supply
the remaining RC-C01 settings before emergency boot can consume this storage.
The highest valid generation is read; a torn inactive slot leaves the other one.
"""

from __future__ import annotations

import hashlib
import os
import threading
from dataclasses import dataclass
from types import MappingProxyType
from typing import TYPE_CHECKING, cast

from trader.execution.ejournal import BOOT, StateDirectory, _read_file
from trader_domain.canonical_json import loads_strict
from trader_domain.contract_family import ContractVenue
from trader_domain.risk_intent import WorkingType
from trader_domain.risk_records import canonical_json
from trader_domain.venues import InstrumentKey, VenueId, venue_of

if TYPE_CHECKING:
    from pathlib import Path

    from trader_domain.clock import Clock

MAX_CONFIG = 64 * 1024
PAIR_LENGTH = 2
_SETTING_TYPES = MappingProxyType(
    {
        "exec.recv_window_write_ms": int,
        "exec.acceptance_margin_ms": int,
        "exec.http.write_timeout_ms": int,
        "protect.verify_deadline_ms": int,
        "protect.trigger_stall_ms": int,
        "protect.working_type": WorkingType,
        "protect.price_protect": bool,
        "protect.backstop.enabled": bool,
        "protect.backstop.breach_hold_s": int,
        "protect.replace.max_gap_ms": int,
        "exec.close.method_default": str,
        "exec.close.limit_ttl_s": int,
        "recon.poll_s.coinm_algo": int,
    }
)
SLOTS = ("emergency.a.json", "emergency.b.json")


class EmergencyConfigError(ValueError):
    """No valid complete snapshot; never foreign bytes or credential values."""


@dataclass(frozen=True, slots=True)
class EmergencySnapshot:
    generation: int
    ts_utc_ns: int
    boot_id: str
    venues: tuple[tuple[VenueId, ContractVenue], ...]
    symbols: tuple[InstrumentKey, ...]
    settings: tuple[tuple[str, object], ...]

    def __post_init__(self) -> None:
        if (
            type(self.generation) is not int
            or self.generation < 1
            or type(self.ts_utc_ns) is not int
            or self.ts_utc_ns < 0
        ):
            raise EmergencyConfigError("CONFIG_NATIVE_COUNTER_REFUSED")
        if (
            type(self.boot_id) is not str
            or BOOT.fullmatch(self.boot_id) is None
            or ".." in self.boot_id
        ):
            raise EmergencyConfigError("CONFIG_BOOT_REFUSED")
        if (
            type(self.venues) is not tuple
            or not self.venues
            or type(self.symbols) is not tuple
            or type(self.settings) is not tuple
        ):
            raise EmergencyConfigError("CONFIG_NATIVE_SHAPE_REFUSED")
        self._names()
        self._settings()
        # JSON objects have no caller insertion-order semantics. Canonical key
        # ordering preserves every native value while making read-back equal.
        object.__setattr__(self, "settings", tuple(sorted(self.settings, key=lambda row: row[0])))

    def _names(self) -> None:
        if any(type(row) is not tuple or len(row) != PAIR_LENGTH for row in self.venues):
            raise EmergencyConfigError("CONFIG_VENUE_REFUSED")
        for venue, segment in self.venues:
            if (
                type(venue) is not VenueId
                or type(segment) is not ContractVenue
                or venue_of(segment) is not venue
            ):
                raise EmergencyConfigError("CONFIG_VENUE_REFUSED")
        if len(set(self.venues)) != len(self.venues):
            raise EmergencyConfigError("CONFIG_DUPLICATE_VENUE")
        for key in self.symbols:
            if (
                type(key) is not InstrumentKey
                or (venue_of(key.segment), key.segment) not in self.venues
            ):
                raise EmergencyConfigError("CONFIG_SYMBOL_REFUSED")
            InstrumentKey(key.segment, key.symbol)
        if len(set(self.symbols)) != len(self.symbols):
            raise EmergencyConfigError("CONFIG_DUPLICATE_SYMBOL")

    def _settings(self) -> None:
        if any(
            type(row) is not tuple or len(row) != PAIR_LENGTH or type(row[0]) is not str
            for row in self.settings
        ):
            raise EmergencyConfigError("CONFIG_NATIVE_SETTINGS_REFUSED")
        values = dict(self.settings)
        if len(values) != len(self.settings) or set(values) != set(_SETTING_TYPES):
            raise EmergencyConfigError("CONFIG_COMPLETE_SETTINGS_REQUIRED")
        for name, expected in _SETTING_TYPES.items():
            value = values[name]
            if type(value) is not expected:
                raise EmergencyConfigError("CONFIG_NATIVE_SETTING_TYPE_REFUSED")
            if type(value) is int and value <= 0:
                raise EmergencyConfigError("CONFIG_POSITIVE_SETTING_REQUIRED")
        if values["exec.close.method_default"] not in {"MARKET", "LIMIT"}:
            raise EmergencyConfigError("CONFIG_CLOSE_METHOD_REFUSED")

    def body(self) -> dict[str, object]:
        self.__post_init__()
        return {
            "v": 1,
            "seq": self.generation,
            "written_utc_ns": self.ts_utc_ns,
            "boot_id": self.boot_id,
            "venues": [
                {"venue_id": venue.value, "segment": segment.value}
                for venue, segment in self.venues
            ],
            "symbols": [
                {"segment": key.segment.value, "symbol": key.symbol} for key in self.symbols
            ],
            "settings": {
                name: value.value if type(value) is WorkingType else value
                for name, value in self.settings
            },
        }


def _encode(snapshot: EmergencySnapshot) -> bytes:
    if type(snapshot) is not EmergencySnapshot:
        raise EmergencyConfigError("CONFIG_NATIVE_SNAPSHOT_REQUIRED")
    body = snapshot.body()
    envelope = {
        "payload": body,
        "sha256": hashlib.sha256(canonical_json(body).encode("ascii")).hexdigest(),
    }
    result = canonical_json(envelope).encode("ascii") + b"\n"
    if len(result) > MAX_CONFIG:
        raise EmergencyConfigError("CONFIG_SIZE_REFUSED")
    return result


def _venues(value: object) -> tuple[tuple[VenueId, ContractVenue], ...]:
    venues = []
    for row in cast("list[object]", value):
        if (
            type(row) is not dict
            or set(row) != {"venue_id", "segment"}
            or type(row["venue_id"]) is not str
            or type(row["segment"]) is not str
        ):
            raise EmergencyConfigError("CONFIG_VENUE_REFUSED")
        venues.append((VenueId(row["venue_id"]), ContractVenue(row["segment"])))
    return tuple(venues)


def _symbols(value: object) -> tuple[InstrumentKey, ...]:
    symbols = []
    for row in cast("list[object]", value):
        if (
            type(row) is not dict
            or set(row) != {"segment", "symbol"}
            or type(row["segment"]) is not str
            or type(row["symbol"]) is not str
        ):
            raise EmergencyConfigError("CONFIG_SYMBOL_REFUSED")
        symbols.append(InstrumentKey(ContractVenue(row["segment"]), row["symbol"]))
    return tuple(symbols)


def _settings(value: object) -> tuple[tuple[str, object], ...]:
    settings = []
    for name, scalar in cast("dict[str, object]", value).items():
        if name == "protect.working_type":
            if type(scalar) is not str:
                raise EmergencyConfigError("CONFIG_NATIVE_SETTING_TYPE_REFUSED")
            parsed: object = WorkingType(scalar)
        else:
            parsed = scalar
        settings.append((name, parsed))
    return tuple(settings)


def _decode(data: bytes) -> EmergencySnapshot:
    value = loads_strict(data.removesuffix(b"\n"))
    if type(value) is not dict or set(value) != {"payload", "sha256"}:
        raise EmergencyConfigError("CONFIG_ENVELOPE_REFUSED")
    body = value["payload"]
    if (
        type(body) is not dict
        or set(body) != {"v", "seq", "written_utc_ns", "boot_id", "venues", "symbols", "settings"}
        or type(body["v"]) is not int
        or body["v"] != 1
    ):
        raise EmergencyConfigError("CONFIG_VERSION_REFUSED")
    if hashlib.sha256(canonical_json(body).encode("ascii")).hexdigest() != value["sha256"]:
        raise EmergencyConfigError("CONFIG_HASH_REFUSED")
    if (
        type(body["venues"]) is not list
        or type(body["symbols"]) is not list
        or type(body["settings"]) is not dict
    ):
        raise EmergencyConfigError("CONFIG_SHAPE_REFUSED")
    venues = _venues(body["venues"])
    symbols = _symbols(body["symbols"])
    settings = _settings(body["settings"])
    snapshot = EmergencySnapshot(
        body["seq"],
        body["written_utc_ns"],
        body["boot_id"],
        tuple(venues),
        tuple(symbols),
        tuple(settings),
    )
    if _encode(snapshot) != data:
        raise EmergencyConfigError("CONFIG_NONCANONICAL")
    return snapshot


class EmergencyConfigStore:
    def __init__(self, directory: Path, clock: Clock, *, owner_uid: int) -> None:
        self._directory = StateDirectory(directory, owner_uid)
        self.clock = clock
        self._counter = 0
        self._mutex = threading.RLock()

    def _slot(self, name: str) -> EmergencySnapshot | None:
        try:
            descriptor = self._directory.file(name, os.O_RDONLY)
        except FileNotFoundError:
            return None
        try:
            data = _read_file(self._directory, name, descriptor, MAX_CONFIG)
        finally:
            os.close(descriptor)
        try:
            return _decode(data)
        except (ValueError, TypeError, KeyError):
            return None  # A/B redundancy only: named Core-owned slot, never arbitrary inventory.

    def _read(self) -> tuple[str, EmergencySnapshot] | None:
        candidates = [(name, value) for name in SLOTS if (value := self._slot(name)) is not None]
        if not candidates:
            return None
        if (
            len(candidates) == len(SLOTS)
            and candidates[0][1].generation == candidates[1][1].generation
            and candidates[0][1] != candidates[1][1]
        ):
            raise EmergencyConfigError("CONFIG_GENERATION_CONFLICT")
        return max(candidates, key=lambda row: row[1].generation)

    def load(self) -> EmergencySnapshot:
        with self._mutex:
            lock = self._directory.acquire(".config.lock")
            try:
                found = self._read()
                if found is None:
                    raise EmergencyConfigError("CONFIG_UNAVAILABLE")
                return found[1]
            finally:
                os.close(lock)

    def save(self, snapshot: EmergencySnapshot) -> None:
        encoded = _encode(snapshot)
        with self._mutex:
            lock = self._directory.acquire(".config.lock")
            descriptor = -1
            pending = None
            try:
                current = self._read()
                if current is not None and current[1] == snapshot:
                    return
                if current is not None and snapshot.generation <= current[1].generation:
                    raise EmergencyConfigError("CONFIG_GENERATION_REGRESSION")
                target = SLOTS[0] if current is None or current[0] == SLOTS[1] else SLOTS[1]
                mono = self.clock.monotonic_ns()
                if type(mono) is not int or mono < 0:
                    raise EmergencyConfigError("CONFIG_CLOCK_REFUSED")
                self._counter += 1
                pending = f".ec-{snapshot.boot_id}-{mono}-{self._counter}.pending"
                descriptor = self._directory.file(pending, os.O_WRONLY | os.O_CREAT | os.O_EXCL)
                offset = 0
                while offset < len(encoded):
                    count = os.write(descriptor, encoded[offset:])
                    if count <= 0:
                        raise OSError("configuration short write")
                    offset += count
                os.fsync(descriptor)
                self._directory.file_check(pending, descriptor)
                os.replace(
                    pending, target, src_dir_fd=self._directory.fd, dst_dir_fd=self._directory.fd
                )
                pending = None
                os.fsync(self._directory.fd)
            finally:
                try:
                    if descriptor >= 0 and pending is not None:
                        # Only this operation's captured inode, never unknown pending files.
                        self._directory.file_check(pending, descriptor)
                        os.unlink(pending, dir_fd=self._directory.fd)
                        os.fsync(self._directory.fd)
                finally:
                    if descriptor >= 0:
                        os.close(descriptor)
                    os.close(lock)

    def close(self) -> None:
        with self._mutex:
            self._directory.close()
