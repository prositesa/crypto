"""Canonical public INIT_INTENT fixture bytes for the real Root and SafeBox readers."""

import json

from trader_safebox.vault.state_binding import INTENT_FORMAT, InitIntent, StateBindingError


def encode_intent(intent: InitIntent) -> bytes:
    """Encode only an already validated original InitIntent, including its one newline."""
    if type(intent) is not InitIntent:
        raise StateBindingError("init intent refused")
    fields = {
        "basis_sha256": intent.basis_sha256,
        "format": INTENT_FORMAT,
        "pins_sha256": intent.pins_sha256,
        "state_id": intent.state_id,
    }
    return (
        json.dumps(
            fields, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False
        )
        + "\n"
    ).encode("ascii")
