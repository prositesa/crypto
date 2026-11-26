"""An HMAC-SHA256 signing key for the venues whose API secret is a shared secret (MV5).

Owner document: multi-venue plan .cache/mv-design/PLAN.md task MV5 (Public names:
    ``HmacSha256Key``, "hex or base64 output, constant-time compare in tests only"); the venue
    rules it serves are task MV9 (Bybit HMAC: the signature is LOWER-CASE HEX) and task MV10 (OKX:
    ``Base64(HMAC-SHA256(secret, prehash))``, DOC OKX v5 "Signature").
Filled in: multi-venue plan MV5, READ SIDE ONLY. This module computes a MAC and nothing else: it
    builds no payload (that is each venue signer's rule), reads no clock, holds no endpoint and
    never compares two MACs (the constant-time comparison of a known answer lives in the tests).

``HmacSha256Key`` satisfies the ``SigningKey`` Protocol of ``signing.py`` (``sign(payload) ->
str``), so a venue signer is built the way ``RequestSigner`` is: a key object, the API key as a
``Secret`` and the venue's exchange clock. The secret is a ``Secret`` and is read once per
signature, as the UTF-8 bytes the venues document, and never appears in a repr. P5 AMENDMENT 5 E7
and the MV SAFE BOX addendum move this key into the safe box with the legacy signer.
"""

import base64
import hmac
from enum import StrEnum
from typing import Final

from trader.adapters.base.transport.secret import Secret

HMAC_DIGEST: Final = "sha256"
"""The digest of every venue's HMAC signature (SHA-256)."""


class HmacOutput(StrEnum):
    """How the 32 bytes of the MAC are written as text."""

    HEX = "HEX"  # lower-case hexadecimal, 64 characters (Bybit, MV9)
    BASE64 = "BASE64"  # standard base64 with padding, 44 characters (OKX, MV10)


class HmacSha256Key:
    """Signs a payload with HMAC-SHA256 under an API secret; the secret never leaves the object."""

    __slots__ = ("_output", "_secret")

    def __init__(self, secret: Secret, output: HmacOutput) -> None:
        """Wrap ``secret`` (a ``Secret``, never a plain string) and choose the text form.

        Raises:
            TypeError: ``secret`` is not a ``Secret`` or ``output`` not an ``HmacOutput`` member.
        """
        held: object = secret
        if type(held) is not Secret:
            raise TypeError("the HMAC secret must be a Secret")
        form: object = output
        if not isinstance(form, HmacOutput):
            raise TypeError("output must be an HmacOutput member")
        self._secret = secret
        self._output = output

    @property
    def output(self) -> HmacOutput:
        """The text form of the signatures this key writes."""
        return self._output

    def sign(self, payload: bytes) -> str:
        """The HMAC-SHA256 of ``payload`` under the secret, as lower-case hex or base64.

        Raises:
            TypeError: ``payload`` is not ``bytes`` (a text payload would be encoded by a guess).
        """
        data: object = payload
        if type(data) is not bytes:
            raise TypeError("the payload must be bytes")
        mac = hmac.digest(self._secret.reveal().encode("utf-8"), payload, HMAC_DIGEST)
        if self._output is HmacOutput.HEX:
            return mac.hex()
        return base64.b64encode(mac).decode("ascii")

    def __repr__(self) -> str:
        """No key material."""
        return "HmacSha256Key(***)"
