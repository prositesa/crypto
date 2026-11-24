"""P5 H5 kills for H3 mutants whose in-suite proof ends in no qualifying call-phase failure.

Owner document: .cache/p5-design/PLAN.md H5 ("every H1-H4 mutation ... one line each with the
killing test id"; "Survivors are fixed in the tests") and the kill rules of E2's clarification
(~1179): kill credit only for a designated test that fails in its CALL phase with AssertionError,
pytest.fail.Exception or DID NOT RAISE. Written by a non-author of the guards and of the H3 suite.

* H3-M06 (a batchOrders or listenKey DELETE row added to a SafeBox allow-list) and H3-M20 (the
  SafeBox peer matrix giving deploy the golive verb) die in their own H3 tests on the product's
  fail-closed refusal (AllowlistDataError "refused by name", PolicyError "identity differs"), not
  on a test assertion. Here the same data mutant meets the suite's own data pins (the frozen
  allow-list row pins, the SI1 peer-matrix pin), which must fail with an AssertionError.
* H3-M08's computed default write target dies in its H3 test only on the static guard's
  fail-closed ValueError (``ast.literal_eval`` of a call). H5 row H3-M08-COMPUTED applies it to
  the imported model, where the static guard (it reads the file on disk) and H3's run-time test
  both pass; ``test_core_transport_settings_carry_and_accept_no_write_target`` is its kill.

Every mutant is applied in memory, never on disk, and each guard is shown passing on the real
data first, so its failure on the mutant is the mutant's.
"""

import json
from collections.abc import Iterable, Mapping
from pathlib import Path
from types import MappingProxyType, ModuleType
from typing import Any, Final, cast

import pytest
from pydantic import ValidationError

from tests.hardening.h3 import test_tripwire_mutations as h3_tripwires
from tests.safebox.frozen import test_allowlist_pins_binance as binance_pins
from tests.safebox.frozen import test_allowlist_pins_bybit as bybit_pins
from tests.safebox.frozen import test_allowlist_pins_kraken as kraken_pins
from tests.safebox.frozen import test_allowlist_pins_okx as okx_pins
from tests.safebox.gate import test_peers as si1_peers
from trader.adapters.base.transport.model import TransportSettings
from trader_safebox.wire import Venue

ROOT: Final = Path(__file__).resolve().parents[3]

# --- H3-M06: a rogue row in a SafeBox allow-list meets the venue's row pin ---------------------

ALLOW_LIST_PINS: Final[Mapping[Venue, ModuleType]] = MappingProxyType(
    {
        Venue.BINANCE: binance_pins,
        Venue.BYBIT: bybit_pins,
        Venue.OKX: okx_pins,
        Venue.KRAKEN: kraken_pins,
    }
)


def _row_ids(document: Mapping[str, Any]) -> set[str]:
    return {str(row["id"]) for row in cast("list[Mapping[str, Any]]", document["rows"])}


@pytest.mark.parametrize(
    ("venue", "template", "row_id", "method", "path"),
    h3_tripwires.SAFE_BOX_ROGUE_ROWS,
    ids=[row[2] for row in h3_tripwires.SAFE_BOX_ROGUE_ROWS],
)
def test_h3_m06_a_rogue_safe_box_allow_list_row_fails_the_venue_row_pin(
    monkeypatch: pytest.MonkeyPatch,
    venue: Venue,
    template: str,
    row_id: str,
    method: str,
    path: str,
) -> None:
    """The H3-M06 rogue row (cloned from its template row, as H3 builds it) in the bound file."""
    pins = ALLOW_LIST_PINS[venue]
    pins.test_every_row_is_pinned_by_id()  # the real bound file passes its row pin
    real = cast("dict[str, Any]", pins._document())
    mutant = h3_tripwires._with_rogue_row(pins._document(), template, row_id, method, path)
    assert _row_ids(mutant) - _row_ids(real) == {row_id}
    monkeypatch.setattr(pins, "_document", lambda: mutant)
    with pytest.raises(AssertionError):
        pins.test_every_row_is_pinned_by_id()


# --- H3-M20: deploy given golive in the SafeBox peer matrix meets the SI1 data pin -------------

PEER_MATRIX: Final = ROOT / "src" / "trader_safebox" / "data" / "peers.toml"
DEPLOY_ROW: Final = b'verbs = ["ceilings.get", "status", "halt", "venue.stop"]'
"""H3-M20's anchor: the deploy peer's verbs (tests/hardening/h3 test_m20)."""


def test_h3_m20_the_deploy_golive_matrix_fails_the_si1_data_pin(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    si1_peers.test_socket_matrix_is_the_accepted_si1_data()  # the real matrix passes its pin
    real = PEER_MATRIX.read_bytes()
    assert real.count(DEPLOY_ROW) == 1
    mutant = real.replace(DEPLOY_ROW, DEPLOY_ROW[:-1] + b', "golive"]')
    assert mutant.count(b'"golive"') == real.count(b'"golive"') + 1
    real_read = Path.read_bytes
    matrix = PEER_MATRIX.resolve()

    def read_bytes(self: Path) -> bytes:
        return mutant if self.resolve() == matrix else real_read(self)

    monkeypatch.setattr(Path, "read_bytes", read_bytes)
    with pytest.raises(AssertionError):
        si1_peers.test_socket_matrix_is_the_accepted_si1_data()


# --- H3-M08-COMPUTED: the core transport settings carry and accept no write target -------------

SETTINGS: Final[Mapping[str, object]] = MappingProxyType(
    {
        "allowed_origins": ["https://fapi.binance.com"],
        "max_response_bytes": 1024,
        "max_concurrent_requests": 1,
    }
)
WRITE_FIELDS: Final = ("write_targets", "stream_session_targets")
WRITE_SHAPES: Final[tuple[object, ...]] = (
    {"https://fapi.binance.com": "POST /fapi/v1/order"},
    ["https://fapi.binance.com"],
    ["POST /fapi/v1/listenKey"],
    "https://fapi.binance.com",
)


def _writes(names: Iterable[str]) -> list[str]:
    return [name for name in names if "write" in name or "target" in name]


def test_core_transport_settings_carry_and_accept_no_write_target() -> None:
    """P5 AMENDMENT 5 section 3: core's transports keep no write target. No settings field
    names a write or a target, a built setting holds none, and every shape of one is refused as
    an extra input (not merely as a value of the wrong type)."""
    assert _writes(TransportSettings.model_fields) == []
    built = TransportSettings.model_validate_json(json.dumps(dict(SETTINGS)))
    assert _writes(built.model_dump()) == []
    for field in WRITE_FIELDS:
        for shape in WRITE_SHAPES:
            document = json.dumps({**SETTINGS, field: shape})
            with pytest.raises(ValidationError, match=rf"{field}\s+Extra inputs are not permitted"):
                TransportSettings.model_validate_json(document)
