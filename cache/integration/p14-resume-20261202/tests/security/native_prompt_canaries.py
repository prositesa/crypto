"""Synthetic native envelopes for the original prompt/config guard controls.

The factories only use owned ff bytes. These values prove no account, device,
native custody, HUMAN identity or provider admission.
"""

import base64
import json

from trader.admin.vault.vaultkey import VaultKey
from trader_domain.portal_devices import (
    DEVICE_COOKIE_NAME,
    device_token_from_bytes,
    set_cookie_header,
)
from trader_safebox.approve.pairing import TOKEN_BYTES
from trader_safebox.approve.web import (
    DEVICE_COOKIE,
    DEVICE_MAX_AGE_S,
    PRE_COOKIE,
    PRE_MAX_AGE_S,
    set_cookie,
)


def native_prompt_canaries() -> tuple[str, ...]:
    """Render through the original key and cookie contracts, without any I/O."""
    raw = bytes([255]) * 32
    with VaultKey(raw) as key:
        text = key.render_text()
    token = device_token_from_bytes(raw)
    # Pairing uses secrets.token_urlsafe(TOKEN_BYTES); this is its deterministic
    # encoding of synthetic bytes, with no entropy call or actual paired device.
    paired = base64.urlsafe_b64encode(bytes([255]) * TOKEN_BYTES).rstrip(b"=").decode("ascii")
    return (
        token,
        text,
        f"{DEVICE_COOKIE_NAME}={token}",
        set_cookie_header(token),
        json.dumps({DEVICE_COOKIE_NAME: token}),
        f"{DEVICE_COOKIE}={paired}",
        f"{PRE_COOKIE}={paired}",
        set_cookie(DEVICE_COOKIE, paired, DEVICE_MAX_AGE_S),
        set_cookie(PRE_COOKIE, paired, PRE_MAX_AGE_S),
    )
