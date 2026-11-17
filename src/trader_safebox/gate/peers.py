"""Read the existing SI1 image DATA matrix; never accept caller peer identities."""

import hashlib
import os
import stat
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import cast

_MATRIX_SHA256 = "690db588526a20aeefd87435c19eb948a7ef197c8013a0cd1e020cbb9bd103f2"
_MATRIX_MAX_BYTES = 16_384


class PolicyError(ValueError):
    """The pinned image matrix is unavailable or has no requested socket."""


@dataclass(frozen=True, slots=True)
class PeerPolicy:
    role: str
    uid: int
    max_connections: int
    verbs: frozenset[str]
    forward_only: frozenset[str]
    pid_in_namespace: bool


@dataclass(frozen=True, slots=True)
class SocketPolicy:
    name: str
    path: str
    max_frame_bytes: int
    frame_deadline_ms: int
    idle_close_s: int
    total_connections: int
    peers: Mapping[int, PeerPolicy]


def _table(value: object) -> dict[str, object]:
    if not isinstance(value, dict) or any(type(key) is not str for key in value):
        raise PolicyError("invalid peer matrix")
    return cast("dict[str, object]", value)


def _integer(value: object) -> int:
    if type(value) is not int or value < 0:
        raise PolicyError("invalid peer matrix")
    return value


def _words(value: object) -> frozenset[str]:
    if not isinstance(value, list) or any(type(item) is not str for item in value):
        raise PolicyError("invalid peer matrix")
    return frozenset(cast("list[str]", value))


def _matrix_bytes() -> bytes:
    # This is fixed package DATA, not a path accepted from an RPC or operator.
    path = Path(__file__).parent.parent / "data" / "peers.toml"
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    try:
        with os.fdopen(os.open(path, flags), "rb") as stream:
            info = os.fstat(stream.fileno())
            if (
                not stat.S_ISREG(info.st_mode)
                or info.st_nlink != 1
                or info.st_size > _MATRIX_MAX_BYTES
            ):
                raise PolicyError("invalid peer matrix")
            data = stream.read(_MATRIX_MAX_BYTES + 1)
    except OSError:
        raise PolicyError("peer matrix unavailable") from None
    if hashlib.sha256(data).hexdigest() != _MATRIX_SHA256:
        raise PolicyError("peer matrix identity differs")
    return data


def socket_policy(name: str) -> SocketPolicy:
    """Return immutable DATA from the pinned SI1 matrix, not an authenticated peer."""
    matrix = _table(tomllib.loads(_matrix_bytes().decode("utf-8")))
    if matrix.get("format") != 1 or type(name) is not str:
        raise PolicyError("invalid peer matrix")
    sockets = _table(matrix["sockets"])
    if name not in sockets:
        raise PolicyError("unknown matrix socket")
    row = _table(sockets[name])
    uids = _table(matrix["peer_uids"])
    peers: dict[int, PeerPolicy] = {}
    for role, value in _table(row["peers"]).items():
        peer = _table(value)
        uid = _integer(uids[role])
        local = peer.get("pid_in_namespace", False)
        if type(local) is not bool or uid in peers:
            raise PolicyError("invalid peer matrix")
        peers[uid] = PeerPolicy(
            role,
            uid,
            _integer(peer["max_connections"]),
            # web.sock's pairing verbs are served without a device (4.4); sbox's handler table
            # (gate/web.py serve_web) keeps them apart from the device verbs.
            _words(peer["verbs"]) | _words(peer.get("no_device_verbs", [])),
            _words(peer["forward_only"]),
            local,
        )
    path = row["path"]
    if type(path) is not str:
        raise PolicyError("invalid peer matrix")
    return SocketPolicy(
        name,
        path,
        _integer(row["max_frame_bytes"]),
        _integer(row["frame_deadline_ms"]),
        _integer(row["idle_close_s"]),
        _integer(row["total_connections"]),
        MappingProxyType(peers),
    )
