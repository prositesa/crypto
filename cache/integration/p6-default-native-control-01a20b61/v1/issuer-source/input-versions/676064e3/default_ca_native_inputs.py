"""Closed public DATA inputs for the proposed native bound-issuer mechanism case.

No configuration or filesystem input is read here. The caller supplies the real
authenticated installed source basis from the original IMAGE producer. The
fixture pins are the existing canonical held-pins PA1 test dataset, not ADV12
native identity or complete IMAGE/default acceptance.
"""

from __future__ import annotations

# ruff: noqa: INP001 -- Fixed native fixture namespace, CACHE only.
import hashlib
import json

from trader_safebox.gate.peerauth import PEER_AUTH, parse_held_pins, require_init_pins
from trader_safebox.vault.init_owner import BASIS_PATH, INTENT_PATH, PINS_PATH
from trader_safebox.vault.state_binding import InitIntent, encode_intent

STATE_ID = "f1e2d3c4b5a697887766554433221100"
TEST_PINS = {
    "format": 1,
    "pins": {
        "bench": {"container": "trader-workshop", "key": "2b" * 32},
        "sbgk": {"container": "trader-sbox", "key": "1a" * 32},
    },
    "seq": 0,
}


def declared_public_records(installed_source_basis: bytes) -> dict[str, bytes]:
    """Original Root fixed0400 inputs, with real source basis and declared PA1 pins.

    The fixed native caller obtains basis from original IMAGE._sbox_program()
    after its actual installed census/manifest checks. An invented empty census
    is not a substitute. Original held_metadata validates it again in1010.
    """
    if PEER_AUTH != "uid":
        raise ValueError("DEFAULT_CA_NATIVE_PA1_REQUIRED")
    pins = json.dumps(TEST_PINS, sort_keys=True, separators=(",", ":")).encode("ascii")
    require_init_pins(parse_held_pins(pins))
    intent = InitIntent(
        STATE_ID,
        hashlib.sha256(installed_source_basis).hexdigest(),
        hashlib.sha256(pins).hexdigest(),
    )
    return {
        INTENT_PATH: encode_intent(intent),
        PINS_PATH: pins,
        BASIS_PATH: installed_source_basis,
    }


def fixed_layout() -> dict[str, tuple[int, int, int]]:
    """Required original parents; the case owner creates only proved fresh paths.

    Entries name required owner/group/mode; they do not authorize changing an
    existing path. Actual immutable installed wheel/data/dependency layout stays
    governed by the original installed-role machinery.
    """
    return {
        "/data/sb": (0, 0, 0o711),
        "/data/sb/state": (1010, 1010, 0o700),
        "/data/sb/releases": (0, 0, 0o700),
        "/data/sb/trust": (0, 0, 0o700),
        "/run/sbox-local": (1010, 1010, 0o700),
        "/run/trader-sbox": (1010, 1010, 0o755),
        "/run/trader-attest": (1010, 1010, 0o755),
    }


def fixed_listener_paths() -> tuple[str, str, str, str]:
    """Actual production_layout and existing peer matrix, without new sockets."""
    return (
        "/run/trader-sbox/sbox.sock",
        "/run/sbox-local/root.sock",
        "/run/sbox-local/web.sock",
        "/run/trader-attest/attest.sock",
    )
