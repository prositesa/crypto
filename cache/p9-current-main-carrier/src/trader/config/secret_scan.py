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

# SECURITY.md section 12 redaction patterns, plus the shapes of the credentials this project
# deals with. Case-insensitive.
from trader_domain.canonical_json import MAX_NESTING, loads_strict

_MARKERS: Final = re.compile(
    r"-----BEGIN"  # PEM block
    r"|signature="  # signed query string
    r"|x-mbx-apikey"  # Binance key header
    r"|\bbearer\s+[a-z0-9._~+/-]{8,}"  # bearer token
    r"|\b(?:api[_-]?key|secret|passw(?:or)?d|token)\s*[=:]"  # name=value assignment
    r"|\bsk-[a-z0-9_-]{20,}"  # API-key style prefix
    r"|\bakia[0-9a-z]{16}\b",  # cloud access key id
    re.IGNORECASE,
)

# A Binance API key or HMAC secret is 64 alphanumeric characters; other keys are as long or
# longer. 40 is below every credential this project handles and above every identifier in the
# documents (ULID 26, client id 36 with a hyphen, symbol 20). Accepted engineering bound EB-11
# (docs/evidence/step-1b/config-deferred-keys-and-bounds.md).
LONG_TOKEN_MIN_CHARS: Final = 40
_LONG_TOKEN: Final = re.compile(rf"[A-Za-z0-9]{{{LONG_TOKEN_MIN_CHARS},}}")

# SECURITY.md section 12: a secret renders as three asterisks everywhere.
_BRAIN_TEXT_SECRET: Final = re.compile(
    r"\btvk1[.:]"
    r"|[A-Za-z0-9+/=_-]{64,}"
    r"|\b[A-Za-z0-9._%+-]{1,64}@[A-Za-z0-9-]{1,63}(?:\.[A-Za-z0-9-]{1,63}){1,8}\b"
    r"|\b(?:oauth[ _-]?code|authorization[ _-]?code|device[ _-]?code)\s*[:=]\s*"
    r"[A-Za-z0-9._~+/-]{4,}",
    re.IGNORECASE,
)
# A lexical DATA projection for a malformed answer, not a JSON reader. Consume
# whole escape units once, left to right; substituted backslashes are not scanned
# again. Invalid/truncated units remain raw, and no projected text is retained.
_JSON_ESCAPE: Final = re.compile(r'\\(?:u[0-9a-fA-F]{4}|["\\/bfnrt])')
_JSON_SIMPLE_ESCAPES: Final = {
    '"': '"',
    "\\": "\\",
    "/": "/",
    "b": "\b",
    "f": "\f",
    "n": "\n",
    "r": "\r",
    "t": "\t",
}


def _json_escape_data(match: re.Match[str]) -> str:
    unit = match.group()[1:]
    return chr(int(unit[1:], 16)) if unit.startswith("u") else _JSON_SIMPLE_ESCAPES[unit]


def looks_like_brain_secret(text: str) -> bool:
    """Inspect model text with the same detector and the approved HB1 text shapes."""
    return looks_like_secret(text) or _BRAIN_TEXT_SECRET.search(text) is not None


def brain_output_has_secret(text: str) -> bool:
    """Inspect external answer text and decoded strings before semantic diagnostics.

    Native envelope/provenance hashes are outside this operand. The unchanged
    strict reader exposes JSON escapes even when a schema/enum is invalid.
    A failed document still exposes valid escape units to the same detector;
    this neither accepts its JSON nor changes its original text or hash.
    """
    if looks_like_brain_secret(text):
        return True
    try:
        tree = loads_strict(text.encode("utf-8"))
    except ValueError:
        return looks_like_brain_secret(_JSON_ESCAPE.sub(_json_escape_data, text))
    return any(looks_like_brain_secret(part) for part in _strings(tree, max_depth=MAX_NESTING))


_PROMPT_VAULT_PATH: Final = re.compile(r"(?<![\w./-])(?i:file://)?/data/vault(?=$|/|[^\w./-])")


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
    return _MARKERS.search(text) is not None or _LONG_TOKEN.search(text) is not None


def looks_like_prompt_secret(text: str) -> bool:
    """Apply the existing detector plus M59's protected path at a prompt sink."""
    return looks_like_secret(text) or _PROMPT_VAULT_PATH.search(text) is not None


def redact_name(name: str) -> str:
    """The text to print for a key name: a dotted segment that looks like a secret becomes ``***``.

    A name that carries a secret pattern across a dot ("bearer" and its token in two segments, say)
    is replaced as a whole. A name without a secret pattern is returned unchanged, so the usual
    typo in a key name stays readable in the message.
    """
    if not looks_like_secret(name):
        return name
    shown = ".".join(REDACTED if looks_like_secret(part) else part for part in name.split("."))
    return REDACTED if looks_like_secret(shown) else shown


def _strings(node: object, *, max_depth: int = MAX_TREE_DEPTH) -> Iterator[str]:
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
        if depth >= max_depth:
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
