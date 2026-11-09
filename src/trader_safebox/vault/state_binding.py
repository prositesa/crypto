"""SI9 closed codecs: the vault state binding, the Root init intent and the SBOX_INIT genesis.

Owner documents: .cache/si-design/PLAN.md 4.1 rule SF-P (``trader-safebox init`` writes into the
    vault, under tvk1, a binding record {sbox_db_genesis_sha256, pins_sha256, state_id}; on every
    start a missing vault, a sbox.db genesis or pins.json not matching the binding is STUCK, never
    a re-initialisation) and the Root SI9 engineering ACK (sha256 c49baf55...: the init_intent,
    genesis and binding blocks).

- The binding is the vault entry ``si9_state_binding_v1`` of namespace ``trader``: canonical
  ASCII JSON of exactly its three fields, each a fixed lowercase hex value (two sha256, one
  128-bit state id). It is written ONLY through the original FileVault generation-CAS batch, never
  over a different binding, and read back ONLY through FileVault's authenticated fetch.
- The init intent (format ``trader.sbox-init-intent.v1``) is the Root-written record: canonical
  ASCII JSON of exactly format, state_id, basis_sha256 and pins_sha256, ending in one newline (the
  form of every existing Root custody record).
- The genesis is the first ledger row, kind ``SBOX_INIT``, whose closed fields are the intent's
  values under format ``trader.sbox-init.v1``; the binding names that row's actual verified hash,
  never the empty-ledger zero sentinel.

Effect custody (supplement 1c5aa56b "binding_custody"): the codecs stay DATA. The one effectful
writer, ``write_binding``, takes the actual original verified ``Ledger`` and the held
``InitIntent``; it derives the genesis hash itself from the ledger's first verified row (kind
SBOX_INIT, closed payload equal to the intent) before the generation-CAS batch and re-derives it
after the authenticated readback. A caller-supplied genesis hash is never effect authority.

Nothing here grants authority: a valid binding is neither READY, a confirmed slot, signing
permission nor an initialization, and the state id is an identity, never a credential.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

from trader_safebox.ledger import GENESIS, Ledger
from trader_safebox.vault.errors import SecretNotFoundError
from trader_safebox.vault.secret import Secret

if TYPE_CHECKING:
    from collections.abc import Mapping

    from trader_safebox.vault.filevault import CommitReceipt, FileVault

BINDING_ENTRY: Final = "si9_state_binding_v1"
BINDING_NAMESPACE: Final = "trader"
BINDING_FIELDS: Final = frozenset({"sbox_db_genesis_sha256", "pins_sha256", "state_id"})
INTENT_FORMAT: Final = "trader.sbox-init-intent.v1"
INTENT_FIELDS: Final = frozenset({"format", "state_id", "basis_sha256", "pins_sha256"})
GENESIS_KIND: Final = "SBOX_INIT"
GENESIS_FORMAT: Final = "trader.sbox-init.v1"
GENESIS_FIELDS: Final = frozenset({"format", "state_id", "basis_sha256", "pins_sha256"})
MAX_RECORD_BYTES: Final = 1024
_SHA256: Final = re.compile(r"[0-9a-f]{64}", re.ASCII)
_STATE_ID: Final = re.compile(r"[0-9a-f]{32}", re.ASCII)


class StateBindingError(ValueError):
    """A fixed refusal; never a key, a record's bytes or a completion claim."""


def _sha256(value: object) -> bool:
    return type(value) is str and _SHA256.fullmatch(value) is not None


def _state_id(value: object) -> bool:
    # 128 CSPRNG bits: the all-zero id is a sentinel, never a drawn identity.
    return type(value) is str and _STATE_ID.fullmatch(value) is not None and value != "0" * 32


def _canonical(value: Mapping[str, str]) -> bytes:
    return json.dumps(
        dict(value), sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False
    ).encode("ascii")


def _pairs(items: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for name, value in items:
        if name in result:
            raise StateBindingError("state record refused")
        result[name] = value
    return result


def _not_text(_text: str) -> object:
    raise StateBindingError("state record refused")


def _load(data: object, fields: frozenset[str], *, newline: bool) -> dict[str, str]:
    """One strict parse: exact field set, text values only, and the canonical bytes back."""
    if type(data) is not bytes or not 0 < len(data) <= MAX_RECORD_BYTES:
        raise StateBindingError("state record refused")
    if newline:
        if not data.endswith(b"\n"):
            raise StateBindingError("state record refused")
        body = data[:-1]
    else:
        body = data
    try:
        value: object = json.loads(
            body.decode("ascii"),
            object_pairs_hook=_pairs,
            parse_float=_not_text,
            parse_int=_not_text,
            parse_constant=_not_text,
        )
    except (ValueError, RecursionError):
        raise StateBindingError("state record refused") from None
    if not isinstance(value, dict) or set(value) != fields:
        raise StateBindingError("state record refused")
    text: dict[str, str] = {}
    for name, item in value.items():
        if type(item) is not str:
            raise StateBindingError("state record refused")
        text[name] = item
    if _canonical(text) != body:
        raise StateBindingError("state record refused")
    return text


@dataclass(frozen=True, slots=True)
class StateBinding:
    """The exact three binding values; construction validates every one."""

    sbox_db_genesis_sha256: str
    pins_sha256: str
    state_id: str

    def __post_init__(self) -> None:
        if (
            not _sha256(self.sbox_db_genesis_sha256)
            or self.sbox_db_genesis_sha256 == GENESIS
            or not _sha256(self.pins_sha256)
            or not _state_id(self.state_id)
        ):
            raise StateBindingError("state binding refused")


@dataclass(frozen=True, slots=True)
class InitIntent:
    """The Root init intent's values; its format is fixed (INTENT_FORMAT)."""

    state_id: str
    basis_sha256: str
    pins_sha256: str

    def __post_init__(self) -> None:
        if (
            not _state_id(self.state_id)
            or not _sha256(self.basis_sha256)
            or not _sha256(self.pins_sha256)
        ):
            raise StateBindingError("init intent refused")


def encode_binding(binding: StateBinding) -> bytes:
    """The canonical ASCII JSON value of the vault entry (no trailing newline)."""
    if type(binding) is not StateBinding:
        raise StateBindingError("state binding refused")
    return _canonical(
        {
            "pins_sha256": binding.pins_sha256,
            "sbox_db_genesis_sha256": binding.sbox_db_genesis_sha256,
            "state_id": binding.state_id,
        }
    )


def decode_binding(data: bytes) -> StateBinding:
    value = _load(data, BINDING_FIELDS, newline=False)
    return StateBinding(
        sbox_db_genesis_sha256=value["sbox_db_genesis_sha256"],
        pins_sha256=value["pins_sha256"],
        state_id=value["state_id"],
    )


def encode_intent(intent: InitIntent) -> bytes:
    """The canonical Root record bytes of an init intent (one trailing newline)."""
    if type(intent) is not InitIntent:
        raise StateBindingError("init intent refused")
    return (
        _canonical(
            {
                "basis_sha256": intent.basis_sha256,
                "format": INTENT_FORMAT,
                "pins_sha256": intent.pins_sha256,
                "state_id": intent.state_id,
            }
        )
        + b"\n"
    )


def decode_intent(data: bytes) -> InitIntent:
    value = _load(data, INTENT_FIELDS, newline=True)
    if value["format"] != INTENT_FORMAT:
        raise StateBindingError("init intent refused")
    return InitIntent(
        state_id=value["state_id"],
        basis_sha256=value["basis_sha256"],
        pins_sha256=value["pins_sha256"],
    )


def genesis_fields(intent: InitIntent) -> dict[str, str]:
    """The closed SBOX_INIT payload of this intent (the ledger's flat text fields)."""
    if type(intent) is not InitIntent:
        raise StateBindingError("init intent refused")
    return {
        "basis_sha256": intent.basis_sha256,
        "format": GENESIS_FORMAT,
        "pins_sha256": intent.pins_sha256,
        "state_id": intent.state_id,
    }


def decode_genesis_fields(fields: Mapping[str, object]) -> InitIntent:
    """The intent values of a recorded SBOX_INIT payload; anything else is refused."""
    if type(fields) is not dict or set(fields) != GENESIS_FIELDS:
        raise StateBindingError("genesis payload refused")
    values: dict[str, str] = {}
    for name, item in fields.items():
        if type(item) is not str:
            raise StateBindingError("genesis payload refused")
        values[name] = item
    if values["format"] != GENESIS_FORMAT:
        raise StateBindingError("genesis payload refused")
    return InitIntent(
        state_id=values["state_id"],
        basis_sha256=values["basis_sha256"],
        pins_sha256=values["pins_sha256"],
    )


def binding_for(intent: InitIntent, genesis_sha256: str) -> StateBinding:
    """The one binding of this intent and this actual verified genesis row hash."""
    if type(intent) is not InitIntent:
        raise StateBindingError("init intent refused")
    return StateBinding(
        sbox_db_genesis_sha256=genesis_sha256,
        pins_sha256=intent.pins_sha256,
        state_id=intent.state_id,
    )


def binding_matches(
    binding: StateBinding, *, intent: InitIntent, genesis_sha256: str, pins: bytes
) -> bool:
    """True only when every binding value equals its actual held fact (no partial match)."""
    if (
        type(binding) is not StateBinding
        or type(intent) is not InitIntent
        or type(pins) is not bytes
        or not pins
    ):
        # Empty held pins are never genuine complete pins (ACK key_provenance).
        return False
    try:
        expected = binding_for(intent, genesis_sha256)
    except StateBindingError:
        return False
    return binding == expected and hashlib.sha256(pins).hexdigest() == intent.pins_sha256


def _owner() -> tuple[type[FileVault], type[CommitReceipt]]:
    from trader_safebox.vault.filevault import (  # noqa: PLC0415 -- The Linux-only owner loads at the custody boundary; the closed codecs stay portable.
        CommitReceipt,
        FileVault,
    )

    return FileVault, CommitReceipt


def _require_vault(vault: object) -> None:
    owner, _ = _owner()
    if type(vault) is not owner or vault.namespace != BINDING_NAMESPACE:
        raise StateBindingError("state binding custody refused")


def read_binding(vault: FileVault) -> StateBinding | None:
    """The authenticated binding entry, or None when the vault holds none.

    The vault's own fixed refusals (absent file, wrong key, corruption, permissions) propagate
    unchanged; a stored value outside the closed codec is a refusal, never a missing binding.
    """
    _require_vault(vault)
    try:
        value = vault.fetch(BINDING_ENTRY)
    except SecretNotFoundError:
        return None
    with value:
        return decode_binding(value.reveal())


def _readback(vault: FileVault, binding: StateBinding, generation: int) -> None:
    """Every entry authenticates, the binding reads back exactly and nothing moved since."""
    vault.check()
    if read_binding(vault) != binding or vault.generation() != generation:
        raise StateBindingError("state binding readback differs")


def verified_genesis(ledger: Ledger, intent: InitIntent) -> str:
    """The actual hash of the ledger's verified first row, which must be this intent's genesis.

    The whole chain is walked (``Ledger.first_row``); an empty ledger, a first row of another
    kind or an SBOX_INIT payload of another intent is refused. DATA only, never permission.
    """
    if type(ledger) is not Ledger:
        raise StateBindingError("state binding custody refused")
    if type(intent) is not InitIntent:
        raise StateBindingError("init intent refused")
    row = ledger.first_row()
    if row is None or row.seq != 1 or row.kind != GENESIS_KIND:
        raise StateBindingError("state binding genesis refused")
    if decode_genesis_fields(row.fields) != intent:
        raise StateBindingError("state binding genesis refused")
    return row.sha256


def bound_state(vault: FileVault, ledger: Ledger, intent: InitIntent, pins: bytes) -> StateBinding:
    """The authenticated binding when it matches every actual held fact; else a refusal.

    No effect: the binding entry (authenticated fetch), the verified genesis row of the actual
    ledger, the held pins bytes and the held intent must all agree (``binding_matches``).
    """
    _require_vault(vault)
    binding = read_binding(vault)
    if binding is None:
        raise StateBindingError("state binding missing")
    genesis = verified_genesis(ledger, intent)
    if not binding_matches(binding, intent=intent, genesis_sha256=genesis, pins=pins):
        raise StateBindingError("state binding differs")
    return binding


def write_binding(vault: FileVault, ledger: Ledger, intent: InitIntent) -> CommitReceipt:
    """Write once through the generation-CAS batch, then the authenticated readback.

    The binding is derived here from the actual verified ledger and the held intent, rechecked
    before the effect and again after the readback. An identical existing binding returns
    ``committed=False`` at the current generation; a different or malformed one is refused and
    left unchanged. A concurrent publication between the read and the batch is the vault's own
    GENERATION_CHANGED refusal (no retry here).
    """
    _require_vault(vault)
    genesis = verified_genesis(ledger, intent)
    receipt = _write_exact(vault, binding_for(intent, genesis))
    if verified_genesis(ledger, intent) != genesis:
        raise StateBindingError("state binding genesis differs")
    return receipt


def _write_exact(vault: FileVault, binding: StateBinding) -> CommitReceipt:
    """The generation-CAS write of one already derived binding (never a public authority)."""
    _require_vault(vault)
    if type(binding) is not StateBinding:
        raise StateBindingError("state binding refused")
    _, receipt_type = _owner()
    generation = vault.generation()
    existing = read_binding(vault)
    if vault.generation() != generation:
        raise StateBindingError("state binding generation changed")
    if existing is not None:
        if existing != binding:
            raise StateBindingError("state binding differs")
        _readback(vault, binding, generation)
        return receipt_type(generation, committed=False)
    with Secret(encode_binding(binding)) as value:
        receipt = vault.batch(generation, stores=((BINDING_ENTRY, value),), deletes=())
    if not receipt.committed or receipt.generation != generation + 1:
        raise StateBindingError("state binding commit unconfirmed")
    _readback(vault, binding, receipt.generation)
    return receipt
