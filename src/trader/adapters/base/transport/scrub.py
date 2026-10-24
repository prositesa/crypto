"""The scrubber hook: URLs and headers are redacted in every log line and exception text.

Owner document: SECURITY.md section 12 (redaction: secret objects render as ``***``; every
outbound string is scanned for the EXACT values of the secrets held and for patterns: key header,
``signature=``, PEM marker, bearer token; request logs omit the key header and the signed query).

The transport never builds a message from a value. It builds it from fixed words, enumerations,
parameter and header NAMES (``HttpRequest.describe``) and the type name of a cause, so there is
nothing to redact in the first place. The scrubber is the second layer, applied to every such
text before it is raised or logged, and a place where the Phase 18 log scrubber plugs in: the
seam takes any object with a ``scrub(text) -> str`` method.

Multi-venue plan task MV5: the secret headers of Bybit (``X-BAPI-API-KEY``, ``X-BAPI-SIGN``) and
OKX (``OK-ACCESS-KEY``, ``OK-ACCESS-SIGN``, ``OK-ACCESS-PASSPHRASE``) lose their value exactly as
``X-MBX-APIKEY`` does. Their neighbours that carry no secret (``X-BAPI-TIMESTAMP``,
``X-BAPI-RECV-WINDOW``, ``X-BAPI-SIGN-TYPE``, ``OK-ACCESS-TIMESTAMP``) are left alone.

Kraken plan task KR4: the Kraken Derivatives REST headers ``APIKey``, ``Authent`` and ``Nonce``, and
the JSON fields ``api_key``, ``original_challenge`` and ``signed_challenge`` of a Kraken private
WebSocket subscription, lose their value the same way, in every shape above (a JSON frame
``"signed_challenge": "..."``, a Python dict repr, ``name=value``). The scrubber names these fields
to remove their values and for nothing else: the two challenge fields are the exact SCOPE-STREAM
grants of tests/architecture/rules/scope_kr.py (KR AMENDMENT 2026-10-23); nothing here subscribes,
signs or sends anything.
"""

import logging
import re
from collections.abc import Callable, Iterable
from typing import Final, Protocol

from trader.adapters.base.transport.constants import MIN_REGISTERED_SECRET_CHARS
from trader.adapters.base.transport.encoding import percent_encode
from trader.config.secret_scan import LONG_TOKEN_MIN_CHARS, REDACTED

SECRET_HEADER_NAMES: Final = (
    "x-mbx-apikey",
    "x-bapi-api-key",
    "x-bapi-sign",
    "ok-access-key",
    "ok-access-sign",
    "ok-access-passphrase",
    "apikey",
    "authent",
    "nonce",
)
"""The request headers whose VALUE is a secret, lower case (Binance BX-SEC-01; Bybit v5 and OKX
v5 authentication, multi-venue plan MV5; Kraken Derivatives REST authentication, Kraken plan KR4).
Matched case-insensitively."""

SECRET_FIELD_NAMES: Final = ("api_key", "original_challenge", "signed_challenge")
"""The JSON fields whose VALUE is a secret, lower case: the key and the two challenge fields of a
Kraken private WebSocket subscription (DOC futures websockets "Subscribe request"; Kraken plan
KR4). Matched case-insensitively, in the same shapes as a header of ``SECRET_HEADER_NAMES``."""

_PEM: Final = re.compile(r"-----BEGIN[ A-Z]*-----.*?(?:-----END[ A-Z]*-----|\Z)", re.DOTALL)
_SIGNATURE: Final = re.compile(r"(?i)(signature=)[^&\s\"']*")
# The name may be closed by either quote: JSON writes ``"Name": "value"``, and the Python repr of a
# header dict or a list of header pairs writes ``'Name': 'value'`` and ``('Name', 'value')``. The
# closing quote may follow backslashes: a JSON frame kept as a string inside another JSON text
# writes ``\"name\": \"value\"`` (review of KR4), and its value then goes up to the next white
# space. A quoted value is removed up to its closing quote (an OKX passphrase is chosen by the user
# and may hold a space or an escaped quote); any other value up to the next white space.
_SECRET_HEADER_ALTERNATIVES: Final = "|".join(
    re.escape(name) for name in (*SECRET_HEADER_NAMES, *SECRET_FIELD_NAMES)
)
_HEADER_VALUE: Final = r"(?:\"(?:[^\"\\\n]|\\.)*\"?|'(?:[^'\\\n]|\\.)*'?|\S+)"
_KEY_HEADER: Final = re.compile(
    rf"(?i)((?:{_SECRET_HEADER_ALTERNATIVES})\\*[\"']?\s*[:=,]\s*){_HEADER_VALUE}"
)
_BEARER: Final = re.compile(r"(?i)\b(bearer\s+)[a-z0-9._~+/=-]{8,}")
_ASSIGNMENT: Final = re.compile(
    r"(?i)\b((?:api[_-]?key|secret|passw(?:or)?d|token)\s*[=:]\s*)[^&\s\"',;]+"
)
_LONG_RUN: Final = re.compile(rf"[A-Za-z0-9+/_-]{{{LONG_TOKEN_MIN_CHARS},}}={{0,2}}")
_GROUP_ONE: Final = r"\1" + REDACTED


class Scrubber(Protocol):
    """Anything that can remove secrets from a text."""

    def scrub(self, text: str) -> str:
        """Return ``text`` with every secret replaced by ``***``."""
        ...


class PatternScrubber:
    """Exact-value and pattern scrubber (SECURITY.md section 12, rule 2).

    ``register`` adds the exact text of a secret the process holds (an API key); the raw text and
    its percent-encoded form are both replaced. The patterns catch a signature, the value of each
    header of ``SECRET_HEADER_NAMES`` and each field of ``SECRET_FIELD_NAMES`` (``Name: value``,
    ``name=value``, ``"Name", "value"``, ``"name": "value"``, ``{'Name': 'value'}``,
    ``('Name', 'value')``, and a JSON frame escaped inside another JSON string),
    a PEM block, a bearer token, ``name=value`` assignments of secret-looking names and any run
    of 40 or more key-alphabet characters (``LONG_TOKEN_MIN_CHARS``).
    """

    def __init__(
        self,
        secrets: Iterable[str] = (),
        extra: Iterable[Callable[[str], str]] = (),
    ) -> None:
        """Create a scrubber that already knows ``secrets``.

        ``extra`` are further maskers applied FIRST (for example ``Masker.mask`` of the Vault
        package, which knows every registered secret in all its renderings).
        """
        self._exact: tuple[str, ...] = ()
        self._extra: tuple[Callable[[str], str], ...] = tuple(extra)
        for secret in secrets:
            self.register(secret)

    def register(self, secret: str) -> None:
        """Remember ``secret`` (ignored when shorter than ``MIN_REGISTERED_SECRET_CHARS``)."""
        if len(secret) < MIN_REGISTERED_SECRET_CHARS:
            return
        forms = {secret, percent_encode(secret)}
        merged = {*self._exact, *forms}
        self._exact = tuple(sorted(merged, key=len, reverse=True))

    def scrub(self, text: str) -> str:
        """Replace secrets in ``text``: exact values first, then the patterns."""
        result = text
        for mask in self._extra:
            result = mask(result)
        for exact in self._exact:
            result = result.replace(exact, REDACTED)
        result = _PEM.sub(REDACTED, result)
        result = _SIGNATURE.sub(_GROUP_ONE, result)
        result = _KEY_HEADER.sub(_GROUP_ONE, result)
        result = _BEARER.sub(_GROUP_ONE, result)
        result = _ASSIGNMENT.sub(_GROUP_ONE, result)
        return _LONG_RUN.sub(REDACTED, result)


class ScrubbingLogFilter(logging.Filter):
    """A logging filter that scrubs the message of every record that passes.

    Attached to the ``httpx2`` logger, whose INFO line "HTTP Request: GET <url>" would otherwise
    print the full signed query.
    """

    def __init__(self, scrubber: Scrubber) -> None:
        """Create the filter around ``scrubber``."""
        super().__init__()
        self._scrubber = scrubber

    def filter(self, record: logging.LogRecord) -> bool:
        """Rewrite the record so its message is the scrubbed text, and let it through."""
        record.msg = self._scrubber.scrub(record.getMessage())
        record.args = None
        return True
