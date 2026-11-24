"""SI9 C5_complete_pins: the read-only ADV12 extension of Root's held format 1 pin table.

Portable DATA controls: the canonical table (sbgk -> trader-sbox, bench -> trader-workshop),
init completeness, and that no offer/generation path ever mints or pins the ADV12 identities.
"""

import json
from pathlib import Path

import pytest

from trader_safebox.gate import peerauth
from trader_safebox.gate.peerauth import (
    ADV12_PEERS,
    CONTAINER_PEERS,
    INIT_PIN_IDS,
    PINS_MAX_BYTES,
    PeerAuthError,
    Pin,
    PinTable,
    parse_held_pins,
    parse_offer,
    require_init_pins,
    write_offer,
)

SBGK = "1a" * 32
BENCH = "2b" * 32
PA2 = {
    "core": ("trader-vps", "3" * 64),
    "portal": ("trader-vps", "4" * 64),
    "deploy": ("trader-vps", "5" * 64),
    "sictl": ("trader-vps", "6" * 64),
    "root": ("trader-vps", "7" * 64),
    "attestd": ("trader-brain", "8" * 64),
}


def table(pins: dict[str, tuple[str, str]], seq: int = 0) -> bytes:
    value = {
        "format": 1,
        "pins": {peer: {"container": c, "key": k} for peer, (c, k) in pins.items()},
        "seq": seq,
    }
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode("ascii")


original_parser = peerauth._parse_pins  # The unchanged parser of load_pins and pin_offers.
GENUINE = {"sbgk": ("trader-sbox", SBGK), "bench": ("trader-workshop", BENCH)}


def test_the_literals_are_the_supplements() -> None:
    assert dict(ADV12_PEERS) == {
        "trader-sbox": frozenset({"sbgk"}),
        "trader-workshop": frozenset({"bench"}),
    }
    assert INIT_PIN_IDS == ("sbgk", "bench")
    assert PINS_MAX_BYTES == 16_384
    # The PA-2 offer producer roles are unchanged: no ADV12 container offers anything.
    assert dict(CONTAINER_PEERS) == {
        "trader-vps": frozenset({"core", "portal", "deploy", "sictl", "root"}),
        "trader-brain": frozenset({"attestd"}),
    }


def test_the_genuine_table_parses_and_is_complete_for_pa1() -> None:
    held = parse_held_pins(table(GENUINE, seq=3))
    assert held.seq == 3
    assert dict(held.pins) == {
        "sbgk": Pin("trader-sbox", SBGK),
        "bench": Pin("trader-workshop", BENCH),
    }
    require_init_pins(held, peer_auth="uid")
    require_init_pins(held)  # the image-pinned PEER_AUTH is "uid"


@pytest.mark.parametrize(
    "data",
    [
        table({"sbgk": ("trader-vps", SBGK), "bench": ("trader-workshop", BENCH)}),
        table({"sbgk": ("trader-sbox", SBGK), "bench": ("trader-sbox", BENCH)}),
        table({**GENUINE, "stranger": ("trader-sbox", "9" * 64)}),
        table({"sbgk": ("trader-sbox", SBGK.upper()), "bench": ("trader-workshop", BENCH)}),
        table({"sbgk": ("trader-sbox", SBGK[:-1]), "bench": ("trader-workshop", BENCH)}),
        table(GENUINE, seq=-1),
        table(GENUINE) + b"\n",
        table(GENUINE).replace(b'"seq":0', b'"seq":0,"x":1'),
        json.dumps({"format": 1, "pins": {}, "seq": 0}, indent=1).encode("ascii"),
        b"",
        b'{"format":1,"pins":{},"seq":0}' + b" " * PINS_MAX_BYTES,
    ],
)
def test_held_tables_outside_the_closed_form_are_refused(data: bytes) -> None:
    with pytest.raises(PeerAuthError, match=r"^(pins refused|not a canonical object)$"):
        parse_held_pins(data)


def test_parse_takes_bytes_only() -> None:
    with pytest.raises(PeerAuthError, match=r"^pins refused$"):
        parse_held_pins(table(GENUINE).decode("ascii"))  # type: ignore[arg-type]  # DATA.


def held(pins: dict[str, tuple[str, str]], refused: frozenset[str] = frozenset()) -> PinTable:
    parsed = parse_held_pins(table(pins))
    return PinTable(parsed.pins, parsed.seq, refused)


@pytest.mark.parametrize(
    "pins",
    [
        {},
        {"sbgk": GENUINE["sbgk"]},
        {"bench": GENUINE["bench"]},
        {"sbgk": ("trader-sbox", "0" * 64), "bench": GENUINE["bench"]},
        {"sbgk": GENUINE["sbgk"], "bench": ("trader-workshop", "0" * 64)},
        {"sbgk": ("trader-sbox", SBGK), "bench": ("trader-workshop", SBGK)},
        {**GENUINE, "core": ("trader-vps", SBGK)},
    ],
)
def test_incomplete_or_ambiguous_pins_never_allow_an_init(
    pins: dict[str, tuple[str, str]],
) -> None:
    with pytest.raises(PeerAuthError, match=r"^init pins refused$"):
        require_init_pins(held(pins), peer_auth="uid")


def test_a_refused_changed_key_peer_is_never_complete() -> None:
    with pytest.raises(PeerAuthError, match=r"^init pins refused$"):
        require_init_pins(held(GENUINE, frozenset({"core"})), peer_auth="uid")
    require_init_pins(held(GENUINE), peer_auth="uid")  # the causal control


def test_pa2_needs_every_actual_pinned_peer_row_and_pa1_none() -> None:
    with pytest.raises(PeerAuthError, match=r"^init pins refused$"):
        require_init_pins(held(GENUINE), peer_auth="key")
    partial = dict(PA2)
    del partial["attestd"]
    with pytest.raises(PeerAuthError, match=r"^init pins refused$"):
        require_init_pins(held({**GENUINE, **partial}), peer_auth="key")
    require_init_pins(held({**GENUINE, **PA2}), peer_auth="key")
    require_init_pins(held({**GENUINE, **PA2}), peer_auth="uid")


@pytest.mark.parametrize("mode", ["", "UID", "keys"])
def test_an_unknown_mode_is_refused(mode: str) -> None:
    with pytest.raises(PeerAuthError, match=r"^init pins refused$"):
        require_init_pins(held(GENUINE), peer_auth=mode)


def test_only_an_actual_pin_table_is_judged() -> None:
    with pytest.raises(PeerAuthError, match=r"^init pins refused$"):
        require_init_pins({"sbgk": SBGK, "bench": BENCH}, peer_auth="uid")  # type: ignore[arg-type]


def test_the_original_pins_and_offer_parsers_never_accept_adv12_rows() -> None:
    with pytest.raises(PeerAuthError, match=r"^pins refused$"):
        original_parser(table(GENUINE))  # what load_pins/pin_offers parse: unchanged
    offer = json.dumps(
        {"container": "trader-sbox", "entries": {"sbgk": SBGK}, "format": 1},
        sort_keys=True,
        separators=(",", ":"),
    ).encode("ascii")
    with pytest.raises(PeerAuthError, match=r"^offer refused$"):
        parse_offer(offer)


@pytest.mark.parametrize(
    ("container", "peer"), [("trader-sbox", "sbgk"), ("trader-workshop", "bench")]
)
def test_no_offer_ever_generates_an_adv12_key(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, container: str, peer: str
) -> None:
    def forbidden() -> tuple[bytes, bytes]:
        raise AssertionError("an ADV12 key must never be generated by the PA-2 offer producer")

    monkeypatch.setattr(peerauth, "_new_key", forbidden)
    home = tmp_path / "home"
    home.mkdir()
    with pytest.raises(PeerAuthError, match=r"^offer refused$"):
        write_offer(container, {peer: home}, tmp_path, security_event=lambda _code: None)
    assert list(home.iterdir()) == []
    assert not (tmp_path / "peers.pub").exists()
