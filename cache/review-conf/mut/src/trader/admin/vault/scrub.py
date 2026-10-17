"""Output scrubbing for the key and secret commands: ``Masker`` and ``Emitter``.

Owner document: SECURITY.md section 12 (redaction: secret objects render as ``***``; every
    outbound string, including an exception, is scanned for the exact values of the secrets the
    process holds and for the PEM marker of a private key).
Filled in: Phase 2 (AR-P-02, Vault). The general log scrubber of the core is Phase 18 (AR-P-18);
    this module is the part that the commands need now and it does not replace that one.

The commands never intend to print a secret. This is the second wall: every line they write goes
through an ``Emitter``, which replaces

    * every rendering of a value registered with ``Masker.add`` (UTF-8 text, base64 in both
      alphabets with and without padding, hex in both cases, percent-encoding, the escaped
      ``repr`` of the bytes), and
    * any text that contains the header of a PEM private key,

with ``***``. Limits, stated plainly: it only knows the values it was told about; a value that
was transformed in a way not listed above (encrypted, split over two lines, written backwards)
passes; the needles it keeps are themselves copies of the secret in immutable strings.
"""

import base64
import binascii
import re
from typing import Final, TextIO
from urllib.parse import quote

from trader.admin.vault.secret import TEXT_ENCODING, Secret
from trader.config.secret_scan import REDACTED

# The header line of a PEM block that holds a private key: "PRIVATE KEY", "RSA PRIVATE KEY",
# "ENCRYPTED PRIVATE KEY", "EC PRIVATE KEY", "OPENSSH PRIVATE KEY".
_PRIVATE_PEM: Final = re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----")


def _renderings(raw: bytes) -> set[str]:
    """Every textual form of ``raw`` that could plausibly appear in output."""
    forms = {
        base64.b64encode(raw).decode("ascii"),
        base64.urlsafe_b64encode(raw).decode("ascii"),
        binascii.hexlify(raw).decode("ascii"),
        binascii.hexlify(raw).decode("ascii").upper(),
        repr(raw)[2:-1],
    }
    forms |= {form.rstrip("=") for form in forms}
    try:
        text = raw.decode(TEXT_ENCODING)
    except UnicodeDecodeError:
        return forms
    forms |= {text, quote(text, safe=""), repr(text)[1:-1]}
    return forms


class Masker:
    """Remembers secret values and masks every rendering of them in a piece of text."""

    def __init__(self) -> None:
        """Create a masker that knows no value yet."""
        self._needles: set[str] = set()

    def add(self, value: bytes | bytearray | str | Secret) -> None:
        """Register a value to be masked. An empty value is ignored (it matches everything)."""
        if isinstance(value, Secret):
            raw = value.reveal()
        elif isinstance(value, str):
            raw = value.encode(TEXT_ENCODING)
        else:
            raw = bytes(value)
        if not raw:
            return
        self._needles |= {form for form in _renderings(raw) if form}

    def mask(self, text: str) -> str:
        """Return ``text`` with every registered rendering replaced by ``***``."""
        if _PRIVATE_PEM.search(text):
            return REDACTED
        for needle in sorted(self._needles, key=len, reverse=True):
            if needle in text:
                text = text.replace(needle, REDACTED)
        return text


class Emitter:
    """Writes lines to a text stream after masking them."""

    def __init__(self, stream: TextIO, masker: Masker) -> None:
        """Wrap ``stream``; ``masker`` is shared with the other emitter of one command run."""
        self._stream = stream
        self._masker = masker

    def line(self, text: str = "") -> None:
        """Write one masked line."""
        self._stream.write(self._masker.mask(text) + "\n")
        self._stream.flush()
