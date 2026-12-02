"""Strict hash-only durable device state, consuming the retained L0 policy; no IO."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from typing import Final, cast

from trader_domain.canonical_json import loads_strict
from trader_domain.portal_devices import (
    MAX_MS,
    DevicePolicy,
    DeviceRecord,
    PairingState,
    token_digest,
)

_VERSION: Final = 1
_FENCED_VERSION: Final = 2


_STATE_BYTES: Final = 1_048_576


_DIGEST_LENGTH: Final = 64


_HEX: Final = frozenset("0123456789abcdef")


_STATE_FIELDS: Final = frozenset({"version", "revision", "policy", "pairing", "devices"})
_FENCED_STATE_FIELDS: Final = _STATE_FIELDS | {"promotion_fencing"}


_PAIR_FIELDS: Final = frozenset(
    {"code_digest", "issued_ms", "consumed", "failures", "lockout_until_ms"}
)


_DEVICE_FIELDS: Final = frozenset(
    {"token_digest", "paired_ms", "last_seen_ms", "revoked", "csrf_digest"}
)
_FENCED_DEVICE_FIELDS: Final = _DEVICE_FIELDS | {"promotion_revocation_revision"}


_POLICY_FIELDS: Final = frozenset(
    {
        "pair_code_ttl_ms",
        "pair_max_failures",
        "pair_lockout_ms",
        "device_idle_ms",
        "device_max_ms",
        "max_devices",
    }
)


@dataclass(frozen=True, slots=True)
class _Device:
    record: DeviceRecord
    csrf_digest: str
    promotion_revocation_revision: int | None = None


@dataclass(frozen=True, slots=True)
class _State:
    revision: int
    policy: DevicePolicy
    pairing: PairingState | None
    devices: tuple[_Device, ...]
    promotion_fencing: bool = False


@dataclass(frozen=True, slots=True)
class _Snapshot:
    state: _State
    identity: tuple[int, ...]


def _require(*, condition: bool) -> None:
    if not condition:
        raise ValueError("CUSTODY_INVARIANT")


def _mapping(value: object, names: frozenset[str]) -> dict[str, object]:
    _require(condition=type(value) is dict)
    result = cast("dict[str, object]", value)
    _require(condition=set(result) == names)
    return result


def _integer(value: object) -> int:
    _require(condition=type(value) is int)
    result = cast("int", value)
    _require(condition=0 <= result <= MAX_MS)
    return result


def _flag(value: object) -> bool:
    _require(condition=type(value) is bool)
    return cast("bool", value)


def _digest(value: object) -> str:
    _require(condition=type(value) is str)
    result = cast("str", value)
    _require(condition=len(result) == _DIGEST_LENGTH and set(result) <= _HEX)
    return result


def _policy(value: object) -> DevicePolicy:
    row = _mapping(value, _POLICY_FIELDS)
    return DevicePolicy(
        pair_code_ttl_ms=_integer(row["pair_code_ttl_ms"]),
        pair_max_failures=_integer(row["pair_max_failures"]),
        pair_lockout_ms=_integer(row["pair_lockout_ms"]),
        device_idle_ms=_integer(row["device_idle_ms"]),
        device_max_ms=_integer(row["device_max_ms"]),
        max_devices=_integer(row["max_devices"]),
    )


def _pairing(value: object) -> PairingState | None:
    if value is None:
        return None
    row = _mapping(value, _PAIR_FIELDS)
    return PairingState(
        code_digest=_digest(row["code_digest"]),
        issued_ms=_integer(row["issued_ms"]),
        consumed=_flag(row["consumed"]),
        failures=_integer(row["failures"]),
        lockout_until_ms=_integer(row["lockout_until_ms"]),
    )


def _device(value: object, *, fenced: bool = False) -> _Device:
    row = _mapping(value, _FENCED_DEVICE_FIELDS if fenced else _DEVICE_FIELDS)
    pending = row["promotion_revocation_revision"] if fenced else None
    revision = None if pending is None else _integer(pending)
    _require(condition=revision is None or (revision > 0 and row["revoked"] is True))
    return _Device(
        DeviceRecord(
            token_digest=_digest(row["token_digest"]),
            paired_ms=_integer(row["paired_ms"]),
            last_seen_ms=_integer(row["last_seen_ms"]),
            revoked=_flag(row["revoked"]),
        ),
        _digest(row["csrf_digest"]),
        revision,
    )


def _decode(raw: bytes) -> _State:
    _require(condition=0 < len(raw) <= _STATE_BYTES)
    decoded = loads_strict(raw)
    _require(condition=type(decoded) is dict)
    values_by_name = cast("dict[str, object]", decoded)
    version = values_by_name.get("version")
    _require(condition=type(version) is int and version in {_VERSION, _FENCED_VERSION})
    fenced = version == _FENCED_VERSION
    row = _mapping(decoded, _FENCED_STATE_FIELDS if fenced else _STATE_FIELDS)
    _require(condition=not fenced or row["promotion_fencing"] is True)
    values = row["devices"]
    _require(condition=type(values) is list)
    devices = tuple(_device(value, fenced=fenced) for value in cast("list[object]", values))
    _require(condition=len({device.record.token_digest for device in devices}) == len(devices))
    revision = _integer(row["revision"])
    _require(
        condition=all(
            device.promotion_revocation_revision is None
            or device.promotion_revocation_revision <= revision
            for device in devices
        )
    )
    return _State(revision, _policy(row["policy"]), _pairing(row["pairing"]), devices, fenced)


def _encode(state: _State) -> bytes:
    document = {
        "version": _FENCED_VERSION if state.promotion_fencing else _VERSION,
        "revision": state.revision,
        "policy": asdict(state.policy),
        "pairing": None if state.pairing is None else asdict(state.pairing),
        "devices": [
            {**asdict(device.record), "csrf_digest": device.csrf_digest} for device in state.devices
        ],
    }
    if state.promotion_fencing:
        document["promotion_fencing"] = True
        document["devices"] = [
            {
                **asdict(device.record),
                "csrf_digest": device.csrf_digest,
                "promotion_revocation_revision": device.promotion_revocation_revision,
            }
            for device in state.devices
        ]
    return (json.dumps(document, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")


def _csrf_digest(token: str) -> str:
    # Same canonical opaque encoding as a device token, a separate digest domain.
    token_digest(token)
    return hashlib.sha256(b"portal.csrf.v1\x00" + token.encode("ascii")).hexdigest()
