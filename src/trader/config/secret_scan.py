"""Refuse configuration values that look like secrets, and keep a secret out of a message.

Owner document: SECURITY.md section 4 ("A secret is never in a URL, chat, prompt, environment,
    configuration, database or repository") and section 12 (patterns: key header, ``signature=``,
    PEM marker, bearer token; a secret renders as ``***``); DEPLOYMENT_DESKTOP.md section 6
    ("Secrets are never keys; only target names (``sec.*``) are").
Filled in: Phase 1 (AR-P-01, Step 1b). Step 1b handles no secret; this module only keeps one out
    of the configuration and out of the error text.

This is defence in depth and a heuristic, not proof: it can refuse a harmless value (a 40+
character alphanumeric run such as a bare hash) and it cannot recognise every secret. The real
separation is that configuration holds target NAMES and the Vault (Phase 2) holds values.
A refusal is the safe side of both errors (fail closed).

The same patterns are applied to NAMES (a TOML key, a config row key): a pasted secret used as a
name must not reach a log through an error message either (SECURITY.md section 12).
"""

import re
from collections.abc import Iterator, Mapping
from typing import Final

from trader_domain.portal_devices import parse_device_token

# SECURITY.md section 12 redaction patterns, plus the shapes of the credentials this project
# deals with. Case-insensitive.
_MARKERS: Final = re.compile(
    r"-----BEGIN"  # PEM block
    # Native envelopes carry unpadded base64url even without an alphanumeric run.
    r"|(?<![a-z0-9_-])tvk1\.[a-z0-9_-]{43}\.[a-z0-9_-]{6}(?![a-z0-9_-])"
    r"|(?<![a-z0-9_-])(?:__host-trader_dev|trader_dev|__host-sb_device|__host-sb_pre)"
    r"""\\*["']?\s*[:=]\s*\\*["']?[a-z0-9_-]{43}(?![a-z0-9_-])"""
    r"|signature="  # signed query string
    r"|x-mbx-apikey"  # Binance key header
    r"|\bbearer\s+[a-z0-9._~+/-]{8,}"  # bearer token
    # A prefixed name starts after "_" too; quoted names occur in JSON/repr.
    r"|(?<![a-z0-9])(?:api[_-]?key|secret(?:[_-]?key)?|passw(?:or)?d|passphrase|token)"
    r"""\\*["']?\s*[=:]"""
    # Transport header names may be quoted pairs, not only name:value text.
    r"|(?<![a-z0-9])(?:authorization|x-mbx-apikey|x-bapi-api-key|x-bapi-sign|"
    r"ok-access-(?:key|sign|passphrase)|authent)"
    r"""(?:\\*["']?\s*[:=]|\\*["']\s*,)"""
    r"|(?<![a-z0-9_])(?:gh[pousr]_[a-z0-9]{20,}|github_pat_[a-z0-9_]{20,})"
    r"(?![a-z0-9_])"
    r"|(?<![a-z0-9_-])eyj[a-z0-9_-]{2,}\.[a-z0-9_-]{2,}\."
    r"[a-z0-9_-]{8,}(?![a-z0-9_-])"
    r"""|(?<![a-z0-9])(?:pair|pairing)[_-]?code\\*["']?\s*[=:]\s*"""
    r"""\\*["']?[a-z2-7]{8}(?![a-z2-7])"""
    r"|\bsk-[a-z0-9_-]{20,}"  # API-key style prefix
    r"|\bakia[0-9a-z]{16}\b",  # cloud access key id
    re.IGNORECASE,
)

# A Binance API key or HMAC secret is 64 alphanumeric characters; other keys are as long or
# longer. 40 is below every credential this project handles and above every identifier in the
# documents (ULID 26, client id 36 with a hyphen, symbol 20). Accepted engineering bound EB-11
# (docs/evidence/step-1b/config-deferred-keys-and-bounds.md).
LONG_TOKEN_MIN_CHARS: Final = 40
# Preserve the original alphanumeric rule. Standard base64 also uses +/;
# padded base64url encodes the native 32-byte key as 43 characters and "=".
# Do not treat every long underscore/hyphen identifier or artifact path as base64.
_LONG_TOKEN: Final = re.compile(
    rf"[A-Za-z0-9]{{{LONG_TOKEN_MIN_CHARS},}}"
    rf"|(?<![A-Za-z0-9+/_=-])[A-Za-z0-9+/]{{{LONG_TOKEN_MIN_CHARS},}}"
    r"={0,2}(?![A-Za-z0-9+/_=-])"
    r"|(?<![A-Za-z0-9+/_=-])[A-Za-z0-9_-]{43}=(?![A-Za-z0-9+/_=-])"
)

# Candidate boundaries are fixed to the native 32-byte unpadded token family.
# The original codec, rather than a broad identifier heuristic, decides whether
# a candidate is canonical. Public artifact paths keep their original rules.
_NATIVE_TOKEN: Final = re.compile(r"(?<![A-Za-z0-9_-])[A-Za-z0-9_-]{43}(?![A-Za-z0-9_-])")

# SECURITY.md section 12: a secret renders as three asterisks everywhere.
REDACTED: Final = "***"

# Deepest container nesting of any value the configuration accepts. The deepest registered value
# is a list of strings (one level) and bootstrap.toml has two table levels, so 8 is generous; a
# deeper tree is hostile or corrupt and is refused instead of walked (a recursive walk raised a
# bare RecursionError from about 1000 levels). Accepted engineering bound EB-12.
MAX_TREE_DEPTH: Final = 8


class TreeTooDeepError(ValueError):
    """A JSON-like tree nests containers deeper than ``MAX_TREE_DEPTH``."""


def looks_like_secret(text: str) -> bool:
    """Return True when ``text`` matches a secret pattern. The text is never logged."""
    if _MARKERS.search(text) is not None or _LONG_TOKEN.search(text) is not None:
        return True
    for candidate in _NATIVE_TOKEN.finditer(text):
        try:
            parse_device_token(candidate.group())
        except ValueError:
            continue
        return True
    return False


def redact_name(name: str) -> str:
    """The text to print for a key name: a dotted segment that looks like a secret becomes ``***``.

    A name that carries a secret pattern across a dot ("bearer" and its token in two segments, say)
    is replaced as a whole. A name without a secret pattern is returned unchanged, so the usual
    typo in a key name stays readable in the message.
    """
    if not looks_like_secret(name):
        return name
    # A native envelope or JWT crossing separators remains one credential span.
    # Masking just its token must not expose the remaining prefix or checksum.
    if any("." in match.group() for match in _MARKERS.finditer(name)):
        return REDACTED
    shown = ".".join(REDACTED if looks_like_secret(part) else part for part in name.split("."))
    return REDACTED if looks_like_secret(shown) else shown


def _strings(node: object) -> Iterator[str]:
    """Yield every string in a JSON-like tree: mapping keys, mapping values and sequence items.

    Iterative, so the walk cannot exhaust the interpreter stack.

    Raises:
        TreeTooDeepError: a container sits more than ``MAX_TREE_DEPTH`` levels down.
    """
    pending: list[tuple[object, int]] = [(node, 0)]
    while pending:
        current, depth = pending.pop()
        if isinstance(current, str):
            yield current
            continue
        if isinstance(current, Mapping):
            children: list[object] = [*current.keys(), *current.values()]
        elif isinstance(current, (list, tuple)):
            children = list(current)
        else:
            continue
        if depth >= MAX_TREE_DEPTH:
            raise TreeTooDeepError("a value nests containers too deeply")
        pending.extend((child, depth + 1) for child in children)


def tree_has_secret(node: object) -> bool:
    """Return True when any string of a JSON-like tree (key or leaf) looks like a secret.

    Raises:
        TreeTooDeepError: the tree is deeper than ``MAX_TREE_DEPTH``. The whole tree is walked
            before any string is judged, so depth is refused whether or not a secret is present.
    """
    texts = list(_strings(node))
    return any(looks_like_secret(text) for text in texts)
