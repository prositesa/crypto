"""PA-2 peer keys: the image-pinned switch, the pin table, the handshake and PEER_PINS (SI5).

Owner document: .cache/si-design/PLAN.md 4.4 "Peer authentication variants" (PLAT-07; ADV-12;
    PC2-13) and 4.1 (SF-1 for every cross-container artifact).

- ``PEER_AUTH`` is the one image-pinned switch: "uid" (PA-1, SO_PEERCRED at accept) or "key"
  (PA-2, the P0 result shows the overflow uid 65534). The image sets it; no file, argument or
  peer changes it.
- Keys. The image entrypoint (root, image code) makes every peer key before any peer runs: the
  private key 0600 in that peer's home, the public keys in ONE root-owned offer file per
  container, ``peers.pub`` 0644 in a root 0755 folder no peer uid can write (``write_offer``).
- Pinning. The trader-sbox supervisor reads each offer with SF-1 and pins every entry into
  ``pins.json`` at the first start (``pin_offers``). An entry whose key differs from its pin is
  refused: the pin stays, that peer is refused at the handshake, SI freezes and he gets an
  e-mail (PEER_KEY_CHANGED, SI_FREEZE; both are ledger rows the mailer reads). Re-pinning is only
  the lead's ``trader-safebox trust-repin`` (root.sock; its own task).
- The handshake: each connection opens with a 32-byte server nonce; the peer answers with its
  peer id and an Ed25519 signature over nonce || socket path || peer id; the connection is bound
  to that peer id for its life and the matrix is keyed by it. One verify per connection.
- Held ADV12 pins (SI9 supplement 1c5aa56b C5_complete_pins): Root holds ONE canonical format 1
  table at /data/sb/trust/pins.json (root 0400) that may also carry the genuine ADV12 identities
  ``sbgk`` (trader-sbox) and ``bench`` (trader-workshop). They are a read-only parser extension
  (``ADV12_PEERS``, ``parse_held_pins``, ``require_init_pins``): offers, ``write_offer`` and
  ``pin_offers`` never offer, generate or pin them, and ``CONTAINER_PEERS`` is unchanged. The
  daemon never opens that Root path itself; it parses only bytes of a Root-held descriptor.
- PEER_PINS: the supervisor exports {kind PEER_PINS, entries, seq} signed with the approval key;
  sictl verifies it against the approval key it pinned at first use and refuses a lower seq
  (``verify_peer_pins`` is the check sictl mirrors; no trader package imports this module).
"""

import hashlib
import json
import re
import secrets
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from types import MappingProxyType
from typing import Final, cast

from trader_safebox import fsio

PEER_AUTH: Final[str] = "uid"
"""The image-pinned PA switch (4.4, PLAT-07): "uid" (PA-1) or "key" (PA-2), from the P0 result."""
PEER_AUTH_MODES: Final = frozenset({"uid", "key"})
NONCE_BYTES: Final = 32
SIGNATURE_BYTES: Final = 64
KEY_BYTES: Final = 32
MAX_PEER_ID: Final = 16
OFFER_NAME: Final = "peers.pub"
PINS_NAME: Final = "pins.json"
KEY_NAME: Final = "peer.key"
OFFER_MAX_BYTES: Final = 4_096
PINS_MAX_BYTES: Final = 16_384
STATEMENT_MAX_BYTES: Final = 16_384
CONTAINER_PEERS: Final = MappingProxyType(
    {
        "trader-vps": frozenset({"core", "portal", "deploy", "sictl", "root"}),
        "trader-brain": frozenset({"attestd"}),
    }
)
"""Which container offers which peer id (4.4: trader-vps for core, portal, deploy, sictl and
root; trader-brain for attestd). An offer naming another container's peer is refused whole."""
ADV12_PEERS: Final = MappingProxyType(
    {
        "trader-sbox": frozenset({"sbgk"}),
        "trader-workshop": frozenset({"bench"}),
    }
)
"""Read-only held-pin identities (ADV-12): sbgk's release signing key and the bench verdict key.
Parsed only from Root's held table (``parse_held_pins``); never an offer or generated key."""
INIT_PIN_IDS: Final = ("sbgk", "bench")
"""The genuine ADV-12 pins an explicit init requires, each with its own container."""
_HELD_PEERS: Final = MappingProxyType({**CONTAINER_PEERS, **ADV12_PEERS})
_ZERO_KEY: Final = "0" * 64
PEER_PINS_KIND: Final = "PEER_PINS"
_PEER_ID: Final = re.compile(r"[a-z][a-z0-9_]{0,15}", re.ASCII)
_HEX_KEY: Final = re.compile(r"[0-9a-f]{64}", re.ASCII)
_OFFER_NAME_RE: Final = re.compile(r"peers\.pub", re.ASCII)
_PINS_NAME_RE: Final = re.compile(r"pins\.json", re.ASCII)
_PINS_TEMP_RE: Final = re.compile(r"pins\.json\.new", re.ASCII)
_OFFER_TEMP_RE: Final = re.compile(r"peers\.pub\.new", re.ASCII)
_KEY_NAME_RE: Final = re.compile(r"peer\.key", re.ASCII)
_KEY_TEMP_RE: Final = re.compile(r"peer\.key\.new", re.ASCII)


class PeerAuthError(ValueError):
    """A fixed PA-2 refusal; it never carries key material or peer bytes."""


class PeerPinsError(ValueError):
    """sictl's refusal of a PEER_PINS statement (bad signature, lower seq or a bad form)."""


def _new_key() -> tuple[bytes, bytes]:
    """A fresh Ed25519 pair: (raw private 32 bytes, raw public 32 bytes)."""
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey  # noqa: PLC0415 - crypto loads only at an operation boundary (frozen boundary test)
    from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat  # noqa: PLC0415 - crypto loads only at an operation boundary (frozen boundary test)

    private = Ed25519PrivateKey.generate()
    public = private.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
    return private.private_bytes_raw(), public


def _sign(private_key: bytes, message: bytes) -> bytes:
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey  # noqa: PLC0415 - crypto loads only at an operation boundary (frozen boundary test)

    return Ed25519PrivateKey.from_private_bytes(private_key).sign(message)


def _verified(public_key: bytes, signature: bytes, message: bytes) -> bool:
    from cryptography.exceptions import InvalidSignature  # noqa: PLC0415 - crypto loads only at an operation boundary (frozen boundary test)
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey  # noqa: PLC0415 - crypto loads only at an operation boundary (frozen boundary test)

    try:
        Ed25519PublicKey.from_public_bytes(public_key).verify(signature, message)
    except (InvalidSignature, ValueError):
        return False
    return True


def fingerprint8(key_hex: str) -> str:
    """The first 8 hex characters of the key's sha256 (the receipt e-mail's field)."""
    return hashlib.sha256(bytes.fromhex(key_hex)).hexdigest()[:8]


def _canonical(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()


def _unique(pairs: list[tuple[str, object]]) -> dict[str, object]:
    found: dict[str, object] = {}
    for name, value in pairs:
        if name in found:
            raise PeerAuthError("duplicate field")
        found[name] = value
    return found


def _object(data: bytes) -> dict[str, object]:
    try:
        value: object = json.loads(data.decode("utf-8"), object_pairs_hook=_unique)
    except (ValueError, UnicodeError, RecursionError):
        raise PeerAuthError("not a canonical object") from None
    if not isinstance(value, dict) or _canonical(value) != data:
        raise PeerAuthError("not a canonical object")
    return cast("dict[str, object]", value)


# ---------------------------------------------------------------------------------------------
# The offer (image entrypoint, root) and the pins (the trader-sbox supervisor)
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Offer:
    container: str
    entries: Mapping[str, str]
    """peer id -> Ed25519 public key, 64 lowercase hex."""


def parse_offer(data: bytes) -> Offer:
    """The canonical offer {"container", "entries": {peer_id: key_hex}, "format": 1}."""
    value = _object(data)
    container = value.get("container")
    entries = value.get("entries")
    if (
        set(value) != {"container", "entries", "format"}
        or value["format"] != 1
        or type(container) is not str
        or container not in CONTAINER_PEERS
        or not isinstance(entries, dict)
        or not entries
    ):
        raise PeerAuthError("offer refused")
    allowed = CONTAINER_PEERS[container]
    kept: dict[str, str] = {}
    for peer_id, key in cast("dict[str, object]", entries).items():
        if peer_id not in allowed or type(key) is not str or _HEX_KEY.fullmatch(key) is None:
            raise PeerAuthError("offer refused")
        kept[peer_id] = key
    return Offer(container, MappingProxyType(kept))


_PRIVATE_POLICY: Final = fsio.WritePolicy(
    name_pattern=_KEY_NAME_RE, temp_pattern=_KEY_TEMP_RE, max_bytes=KEY_BYTES, final_mode=0o600
)


def write_offer(
    container: str,
    homes: Mapping[str, Path],
    offer_folder: Path,
    *,
    security_event: Callable[[str], None],
) -> Offer:
    """The image entrypoint (root): a fresh key per peer, 0600 in its home; one 0644 offer.

    The folders' owners and modes are the image's (root 0755 for the offer folder, each home
    owned by its peer, 0700); this writes files only, through SF-1 (O_EXCL temporary, fsync,
    rename, directory fsync)."""
    allowed = CONTAINER_PEERS.get(container)
    if allowed is None or not homes or not set(homes) <= allowed:
        raise PeerAuthError("offer refused")
    entries: dict[str, str] = {}
    for peer_id, home in sorted(homes.items()):
        raw, public = _new_key()
        fsio.write_atomic(
            home,
            KEY_NAME,
            raw,
            policy=_PRIVATE_POLICY,
            temp_name=KEY_NAME + ".new",
            security_event=security_event,
        )
        entries[peer_id] = public.hex()
    offer = Offer(container, MappingProxyType(entries))
    data = _canonical({"container": container, "entries": entries, "format": 1})
    fsio.write_atomic(
        offer_folder,
        OFFER_NAME,
        data,
        policy=fsio.WritePolicy(
            name_pattern=_OFFER_NAME_RE,
            temp_pattern=_OFFER_TEMP_RE,
            max_bytes=OFFER_MAX_BYTES,
            final_mode=0o644,
        ),
        temp_name=OFFER_NAME + ".new",
        security_event=security_event,
    )
    return offer


@dataclass(frozen=True, slots=True)
class Pin:
    container: str
    key: str


@dataclass(frozen=True, slots=True)
class PinTable:
    """pins.json: peer id -> (container, key); ``refused`` peers offered a changed key."""

    pins: Mapping[str, Pin]
    seq: int
    refused: frozenset[str] = field(default_factory=frozenset)

    def key(self, peer_id: str) -> str | None:
        if peer_id in self.refused:
            return None
        found = self.pins.get(peer_id)
        return None if found is None else found.key


def _parse_pins(data: bytes, peers: Mapping[str, frozenset[str]] = CONTAINER_PEERS) -> PinTable:
    value = _object(data)
    pins = value.get("pins")
    seq = value.get("seq")
    if (
        set(value) != {"format", "pins", "seq"}
        or value["format"] != 1
        or type(seq) is not int
        or seq < 0
        or not isinstance(pins, dict)
    ):
        raise PeerAuthError("pins refused")
    kept: dict[str, Pin] = {}
    for peer_id, row in cast("dict[str, object]", pins).items():
        if not isinstance(row, dict) or set(row) != {"container", "key"}:
            raise PeerAuthError("pins refused")
        container, key = row["container"], row["key"]
        if (
            type(container) is not str
            or peer_id not in peers.get(container, frozenset())
            or type(key) is not str
            or _HEX_KEY.fullmatch(key) is None
        ):
            raise PeerAuthError("pins refused")
        kept[peer_id] = Pin(container, key)
    return PinTable(MappingProxyType(kept), seq)


def parse_held_pins(data: bytes) -> PinTable:
    """Root's held format 1 table: the closed pins.json form plus the read-only ADV12 rows.

    The bytes come from a Root-held descriptor (at most PINS_MAX_BYTES); they are parsed, never
    written or extended here. Completeness for an explicit init is ``require_init_pins``.
    """
    if type(data) is not bytes or not 0 < len(data) <= PINS_MAX_BYTES:
        raise PeerAuthError("pins refused")
    return _parse_pins(data, _HELD_PEERS)


def require_init_pins(table: PinTable, *, peer_auth: str = PEER_AUTH) -> None:
    """Genuine complete pins for an explicit init, else PeerAuthError (never a partial table).

    Both ADV-12 identities are required in their own containers, nonzero and distinct from each
    other and from every other pin. PA-1 needs no PA-2 peer row; PA-2 needs every offered peer
    pinned too. A refused (changed-key) peer is never complete.
    """
    if type(table) is not PinTable or type(peer_auth) is not str or table.refused:
        raise PeerAuthError("init pins refused")
    if peer_auth not in PEER_AUTH_MODES:
        raise PeerAuthError("init pins refused")
    keys = [pin.key for pin in table.pins.values()]
    for peer_id in INIT_PIN_IDS:
        pin = table.pins.get(peer_id)
        if (
            pin is None
            or peer_id not in ADV12_PEERS.get(pin.container, frozenset())
            or pin.key == _ZERO_KEY
            or keys.count(pin.key) != 1
        ):
            raise PeerAuthError("init pins refused")
    if peer_auth == "key":
        for container, peer_ids in CONTAINER_PEERS.items():
            for peer_id in peer_ids:
                pin = table.pins.get(peer_id)
                if pin is None or pin.container != container or pin.key == _ZERO_KEY:
                    raise PeerAuthError("init pins refused")


def _pins_bytes(table: PinTable) -> bytes:
    return _canonical(
        {
            "format": 1,
            "pins": {
                peer_id: {"container": pin.container, "key": pin.key}
                for peer_id, pin in table.pins.items()
            },
            "seq": table.seq,
        }
    )


def _accepts(parse: Callable[[bytes], object]) -> Callable[[bytes], bool]:
    def verify(data: bytes) -> bool:
        try:
            parse(data)
        except PeerAuthError:
            return False
        return True

    return verify


def load_pins(trust: Path, *, security_event: Callable[[str], None]) -> PinTable:
    """pins.json read with SF-1; a missing file is the empty table (first start)."""
    if not (trust / PINS_NAME).exists():
        return PinTable(MappingProxyType({}), 0)
    data = fsio.read_verified(
        trust,
        PINS_NAME,
        name_pattern=_PINS_NAME_RE,
        max_bytes=PINS_MAX_BYTES,
        verify=_accepts(_parse_pins),
        security_event=security_event,
    )
    if data is None:
        raise PeerAuthError("pins refused")
    return _parse_pins(data)


Record = Callable[[str, Mapping[str, str | int | bool]], object]


def pin_offers(
    trust: Path,
    offers: Sequence[Path],
    *,
    record: Record,
    security_event: Callable[[str], None],
) -> PinTable:
    """Read each offer folder's peers.pub with SF-1 and pin every new entry (4.4 PA-2).

    A changed key is never pinned: the old pin stays, the peer is refused (``refused``), and
    PEER_KEY_CHANGED plus SI_FREEZE are recorded (an URGENT e-mail). New pins are written with
    SF-1 (O_EXCL temporary and rename) and each is recorded as PEER_PINNED (the receipt)."""
    table = load_pins(trust, security_event=security_event)
    pins = dict(table.pins)
    refused: set[str] = set()
    added = False
    for folder in offers:
        data = fsio.read_verified(
            folder,
            OFFER_NAME,
            name_pattern=_OFFER_NAME_RE,
            max_bytes=OFFER_MAX_BYTES,
            verify=_accepts(parse_offer),
            security_event=security_event,
        )
        if data is None:
            raise PeerAuthError("offer refused")
        offer = parse_offer(data)
        for peer_id, key in sorted(offer.entries.items()):
            known = pins.get(peer_id)
            if known is None:
                pins[peer_id] = Pin(offer.container, key)
                added = True
                record(
                    "PEER_PINNED",
                    {"peer_id": peer_id, "container": offer.container, "fp8": fingerprint8(key)},
                )
            elif known.key != key or known.container != offer.container:
                refused.add(peer_id)
                record(
                    "PEER_KEY_CHANGED",
                    {
                        "peer_id": peer_id,
                        "pinned_fp8": fingerprint8(known.key),
                        "offered_fp8": fingerprint8(key),
                    },
                )
                record("SI_FREEZE", {"reason": "PEER_KEY_CHANGED", "peer_id": peer_id})
    result = PinTable(MappingProxyType(pins), table.seq + (1 if added else 0), frozenset(refused))
    if added:
        fsio.write_atomic(
            trust,
            PINS_NAME,
            _pins_bytes(result),
            policy=fsio.WritePolicy(
                name_pattern=_PINS_NAME_RE,
                temp_pattern=_PINS_TEMP_RE,
                max_bytes=PINS_MAX_BYTES,
                final_mode=0o600,
            ),
            temp_name=PINS_NAME + ".new",
            security_event=security_event,
        )
    return result


# ---------------------------------------------------------------------------------------------
# The handshake
# ---------------------------------------------------------------------------------------------


def new_nonce() -> bytes:
    return secrets.token_bytes(NONCE_BYTES)


def _message(nonce: bytes, path: str, peer_id: str) -> bytes:
    return nonce + path.encode("utf-8") + peer_id.encode("ascii")


def hello(private_key: bytes, nonce: bytes, path: str, peer_id: str) -> bytes:
    """The peer's answer: one length byte, the peer id, the 64-byte signature."""
    if len(nonce) != NONCE_BYTES or _PEER_ID.fullmatch(peer_id) is None:
        raise PeerAuthError("hello refused")
    signature = _sign(private_key, _message(nonce, path, peer_id))
    return bytes([len(peer_id)]) + peer_id.encode("ascii") + signature


def hello_size(first: int) -> int:
    """The bytes of a hello after its first byte, or PeerAuthError for a bad length."""
    if not 1 <= first <= MAX_PEER_ID:
        raise PeerAuthError("hello refused")
    return first + SIGNATURE_BYTES


def verify_hello(table: PinTable, nonce: bytes, path: str, data: bytes) -> str:
    """The peer id a complete hello proves, or PeerAuthError (unknown, refused or bad)."""
    if not data or len(data) != 1 + hello_size(data[0]):
        raise PeerAuthError("hello refused")
    try:
        peer_id = data[1 : 1 + data[0]].decode("ascii")
    except UnicodeDecodeError:
        raise PeerAuthError("hello refused") from None
    key = table.key(peer_id) if _PEER_ID.fullmatch(peer_id) else None
    if key is None:
        raise PeerAuthError("hello refused")
    if not _verified(bytes.fromhex(key), data[1 + data[0] :], _message(nonce, path, peer_id)):
        raise PeerAuthError("hello refused")
    return peer_id


# ---------------------------------------------------------------------------------------------
# PEER_PINS: the supervisor's signed export and sictl's check
# ---------------------------------------------------------------------------------------------


def _entries(table: PinTable) -> list[dict[str, str]]:
    return [
        {"container": pin.container, "key": pin.key, "peer_id": peer_id}
        for peer_id, pin in sorted(table.pins.items())
    ]


def export_peer_pins(table: PinTable, sign: Callable[[bytes], bytes]) -> bytes:
    """{"signature": hex, "statement": {"entries", "kind": PEER_PINS, "seq"}}, canonical; the
    signature (the SI4 approval key's ``sign``) covers the canonical statement bytes."""
    statement = {"entries": _entries(table), "kind": PEER_PINS_KIND, "seq": table.seq}
    signature = sign(_canonical(statement))
    if type(signature) is not bytes or len(signature) != SIGNATURE_BYTES:
        raise PeerPinsError("signature refused")
    return _canonical({"signature": signature.hex(), "statement": statement})


def verify_peer_pins(data: bytes, approval_key: bytes, last_seq: int) -> PinTable:
    """sictl's check: the approval key's signature, the closed form and seq >= last_seq."""
    if type(data) is not bytes or len(data) > STATEMENT_MAX_BYTES:
        raise PeerPinsError("statement refused")
    try:
        outer = _object(data)
    except PeerAuthError:
        raise PeerPinsError("statement refused") from None
    statement, signature = outer.get("statement"), outer.get("signature")
    if (
        set(outer) != {"signature", "statement"}
        or not isinstance(statement, dict)
        or type(signature) is not str
        or re.fullmatch(r"[0-9a-f]{128}", signature) is None
    ):
        raise PeerPinsError("statement refused")
    if type(approval_key) is not bytes or not _verified(
        approval_key, bytes.fromhex(signature), _canonical(statement)
    ):
        raise PeerPinsError("bad signature")
    seq, entries = statement.get("seq"), statement.get("entries")
    if (
        set(statement) != {"entries", "kind", "seq"}
        or statement["kind"] != PEER_PINS_KIND
        or type(seq) is not int
        or not isinstance(entries, list)
    ):
        raise PeerPinsError("statement refused")
    if seq < last_seq:
        raise PeerPinsError("lower seq")
    pins: dict[str, Pin] = {}
    for row in cast("list[object]", entries):
        if not isinstance(row, dict) or set(row) != {"container", "key", "peer_id"}:
            raise PeerPinsError("statement refused")
        peer_id, container, key = row["peer_id"], row["container"], row["key"]
        if (
            type(peer_id) is not str
            or type(container) is not str
            or peer_id not in CONTAINER_PEERS.get(container, frozenset())
            or type(key) is not str
            or _HEX_KEY.fullmatch(key) is None
            or peer_id in pins
        ):
            raise PeerPinsError("statement refused")
        pins[peer_id] = Pin(container, key)
    return PinTable(MappingProxyType(pins), seq)
