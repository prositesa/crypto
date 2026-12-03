"""Original P17 device-token/cookie codecs; pure DATA, no pairing or authority.

Only the original public codec dependency is included here. The later full P17
module retains these same qualified names, native guards and canonical bytes.
"""

import base64
import re
from typing import Final

DEVICE_TOKEN_BYTES: Final = 32

DEVICE_TOKEN_CHARS: Final = 43

DEVICE_COOKIE_NAME: Final = "__Host-trader_dev"

_COOKIE_ATTRIBUTES: Final = "HttpOnly; Secure; SameSite=Strict; Path=/"

_DEVICE_TOKEN: Final = re.compile(r"[A-Za-z0-9_-]{43}")


def _base64url(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def device_token_from_bytes(raw: bytes) -> str:
    """The 43 base64url characters (no padding) of exactly 32 random bytes drawn by the caller."""
    if type(raw) is not bytes or len(raw) != DEVICE_TOKEN_BYTES:
        raise ValueError("a device token is made of exactly 32 bytes")
    return _base64url(raw)


def parse_device_token(text: object) -> str:
    """The token itself when it is the canonical text of 32 bytes, else ValueError."""
    if type(text) is not str or _DEVICE_TOKEN.fullmatch(text) is None:
        raise ValueError("device token outside its grammar")
    if _base64url(base64.urlsafe_b64decode(text + "=")) != text:
        raise ValueError("device token is not canonical")
    return text


def set_cookie_header(token: str) -> str:
    """The Set-Cookie value that hands a device its token (no Max-Age: see the module text)."""
    return f"{DEVICE_COOKIE_NAME}={parse_device_token(token)}; {_COOKIE_ATTRIBUTES}"
