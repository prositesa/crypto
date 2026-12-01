"""Detect and redact secret-shaped text at outbound sinks (Phase 18 FN15).

This stdlib-only scanner complements registered-value masking and the transport
PatternScrubber. Findings carry only a kind and half-open character offsets, never the
candidate text or a digest of it. ``redact_text`` replaces every accepted span with ``***``.

Recognition is deliberately heuristic and fail-closed for long encoded runs: a public
64-character hash can be indistinguishable from a key id. UNKNOWN/ABSENT/NONE/null and
redacted/disabled named states are not secrets. Raw binary stores, transformed secrets,
unknown formats, sink wiring, prompt guards and container checks remain later FN15 work.
No candidate text is logged, persisted, returned in an exception, or exposed in a repr.

Venue secrets (P17 AMENDMENT 2, .cache/mv-design/PLAN.md section 4.6): a Bybit RSA-2048 PEM
is a PRIVATE_KEY; a Bybit HMAC key or secret and an OKX key, secret or passphrase are found
when they are LABELLED: by a secret header (the header names of the transport scrubber except
the Kraken ``nonce``, a counter), by a secret name in ``name=value``, ``name: value`` or JSON
form, including a prefixed name such as ``venue_okx_secret`` or ``client_secret``. A bare,
unlabelled value shorter than 40 characters (a 32-hex OKX secret, an 18-character Bybit key)
is not secret-shaped text; only the registered-value Masker can find it, and that is
later FN15 work too.
"""

import re
from dataclasses import dataclass
from enum import StrEnum
from typing import Final

REDACTED: Final = "***"


class SecretKind(StrEnum):
    """Closed finding vocabulary; raw encoded keys need not have a provable algorithm."""

    TVK1 = "TVK1"
    PRIVATE_KEY = "PRIVATE_KEY"
    JWT = "JWT"
    GITHUB_TOKEN = "GITHUB_TOKEN"  # noqa: S105 - finding category, not a credential
    API_TOKEN = "API_TOKEN"  # noqa: S105 - finding category, not a credential
    DEVICE_COOKIE = "DEVICE_COOKIE"
    PAIRING_CODE = "PAIRING_CODE"
    SMTP_APP_PASSWORD = "SMTP_APP_PASSWORD"  # noqa: S105 - finding category
    BEARER_TOKEN = "BEARER_TOKEN"  # noqa: S105 - finding category, not a credential
    SIGNATURE = "SIGNATURE"
    KEY_HEADER = "KEY_HEADER"
    SECRET_ASSIGNMENT = "SECRET_ASSIGNMENT"  # noqa: S105 - finding category
    KEY_ID = "KEY_ID"
    ENCODED_SECRET = "ENCODED_SECRET"  # noqa: S105 - finding category


@dataclass(frozen=True, slots=True)
class SecretFinding:
    """One secret-shaped span; no source text is retained by this record."""

    kind: SecretKind
    start: int
    end: int

    def __post_init__(self) -> None:
        if type(self.kind) is not SecretKind:
            raise ValueError("kind must be a SecretKind")
        if (
            type(self.start) is not int
            or type(self.end) is not int
            or not 0 <= self.start < self.end
        ):
            raise ValueError("start/end must be native integers with 0 <= start < end")


@dataclass(frozen=True, slots=True)
class _Rule:
    kind: SecretKind
    pattern: re.Pattern[str]
    priority: int
    safe_placeholders: bool = False


@dataclass(frozen=True, slots=True)
class _Candidate:
    kind: SecretKind
    start: int
    end: int
    priority: int


_SAFE_PLACEHOLDERS: Final = frozenset(
    {
        "",
        "***",
        "[redacted]",
        "redacted",
        "unknown",
        "absent",
        "none",
        "null",
        "n/a",
        "disabled",
        "not_set",
        "not-set",
    }
)
# A secret NAME starts after any character that is not a letter or digit, so a prefixed name
# (client_secret, venue_okx_passphrase) matches; ``\b`` never fires after ``_``.
_NAME_START: Final = r"(?<![A-Za-z0-9])"
# After the name: an optional closing quote (JSON, a Python repr; backslashes before it when a
# JSON frame is kept as a string inside another JSON text), then ``:`` or ``=``.
_NAME_END: Final = r"\\*[\"']?\s*[:=]\s*"
# The value: a quoted value up to its closing quote (it may hold a space: an OKX passphrase is
# chosen by the user), else an escaped-quote or bare value up to the next delimiter.
_VALUE: Final = (
    r"(?P<value>\"(?:[^\"\\\n]|\\.)*\"?"
    r"|'(?:[^'\\\n]|\\.)*'?"
    r"|\\*[\"']?[^&\s\"',;]+)"
)
# Headers whose value is a secret: Binance, Bybit and OKX (multi-venue plan MV5) and Kraken
# (KR4), as SECRET_HEADER_NAMES of the transport scrubber, without the Kraken ``nonce`` (a
# counter, not a secret). ``apikey`` and ``api_key`` are SECRET_ASSIGNMENT. The two Kraken
# WebSocket challenge fields stay named by the transport alone (SCOPE-STREAM, KR4 grants); a
# signed challenge is a long encoded run and ENCODED_SECRET finds it.
_SECRET_HEADERS: Final = (
    "authorization",
    "x-mbx-apikey",
    "x-bapi-api-key",
    "x-bapi-sign",
    "ok-access-key",
    "ok-access-sign",
    "ok-access-passphrase",
    "authent",
)
_RULES: Final = (
    _Rule(
        SecretKind.PRIVATE_KEY,
        re.compile(
            r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----.*?"
            r"(?:-----END [A-Z0-9 ]*PRIVATE KEY-----|\Z)",
            re.DOTALL,
        ),
        10,
    ),
    _Rule(
        SecretKind.TVK1,
        # The documented key text is tvk1.<43 base64url>.<6-character check>: every
        # dot-separated part after the first run belongs to the key and is redacted with it.
        re.compile(
            r"(?<![A-Za-z0-9_])tvk1[._:-][A-Za-z0-9_=-]{8,}"
            r"(?:\.[A-Za-z0-9_=-]+)*(?![A-Za-z0-9_=-])"
        ),
        10,
    ),
    _Rule(
        SecretKind.JWT,
        re.compile(
            r"(?<![A-Za-z0-9_-])eyJ[A-Za-z0-9_-]{2,}\."
            r"[A-Za-z0-9_-]{2,}\.[A-Za-z0-9_-]{8,}(?![A-Za-z0-9_-])"
        ),
        10,
    ),
    _Rule(
        SecretKind.GITHUB_TOKEN,
        re.compile(
            r"(?<![A-Za-z0-9_])(?:gh[pousr]_[A-Za-z0-9]{20,}|"
            r"github_pat_[A-Za-z0-9_]{20,})(?![A-Za-z0-9_])"
        ),
        10,
    ),
    _Rule(
        SecretKind.API_TOKEN,
        re.compile(r"(?<![A-Za-z0-9_-])sk-[A-Za-z0-9_-]{20,}(?![A-Za-z0-9_-])"),
        10,
    ),
    _Rule(
        SecretKind.DEVICE_COOKIE,
        re.compile(r"(?i)\b(?:__host-trader_dev|trader_dev)\s*[:=]\s*[^&\s\"',;]{8,}"),
        10,
    ),
    _Rule(
        SecretKind.PAIRING_CODE,
        re.compile(r"(?i)\b(?:pair|pairing)[_-]?code\s*[:=]\s*[A-Z2-7]{8}(?![A-Z2-7])"),
        10,
    ),
    _Rule(
        SecretKind.SMTP_APP_PASSWORD,
        re.compile(
            r"(?i)(?<![A-Za-z0-9])(?:smtp[_-]?(?:app[_-]?)?password|app[_-]?password)"
            r"\s*[:=]\s*(?:[a-z]{16}|[a-z]{4}(?:[ -][a-z]{4}){3})(?![a-z])"
        ),
        10,
    ),
    _Rule(
        SecretKind.BEARER_TOKEN,
        re.compile(r"(?i)\bbearer\s+[a-z0-9._~+/=-]{8,}"),
        20,
    ),
    _Rule(SecretKind.SIGNATURE, re.compile(r"(?i)" + _NAME_START + r"signature=[^&\s\"']*"), 20),
    _Rule(
        SecretKind.KEY_HEADER,
        # A comma separates a quoted header name from its value in a Python repr of header
        # pairs, ('X-BAPI-SIGN', 'value'). An Authorization scheme word is consumed so the
        # credential after it is the value.
        re.compile(
            r"(?i)"
            + _NAME_START
            + r"(?:"
            + "|".join(re.escape(name) for name in _SECRET_HEADERS)
            + r")(?:\\*[\"']?\s*[:=]|\\*[\"']\s*,)\s*"
            + r"(?:\\*[\"']?(?:bearer|basic|digest|token|negotiate)\s+)?"
            + _VALUE
        ),
        20,
        safe_placeholders=True,
    ),
    _Rule(
        SecretKind.SECRET_ASSIGNMENT,
        re.compile(
            r"(?i)"
            + _NAME_START
            + r"(?:api[_-]?key|secret(?:[_-]?key)?|passw(?:or)?d|passphrase|token)"
            + _NAME_END
            + _VALUE
        ),
        30,
        safe_placeholders=True,
    ),
    _Rule(
        SecretKind.KEY_ID,
        re.compile(r"(?<![A-Za-z0-9])[A-Za-z0-9]{64}(?![A-Za-z0-9])"),
        40,
    ),
    _Rule(
        SecretKind.ENCODED_SECRET,
        re.compile(r"(?<![A-Za-z0-9+/_-])[A-Za-z0-9+/_-]{40,}={0,2}(?![A-Za-z0-9+/_-])"),
        50,
    ),
)


def _text(value: object) -> str:
    if type(value) is not str:
        raise TypeError("text must be a native str")
    return value


def _placeholder_safe(match: re.Match[str]) -> bool:
    value = match.groupdict().get("value")
    if value is None:
        return False
    # A bare value may end with the bracket that closes its JSON object or repr: {"k": null}.
    return value.strip("\\\"' }])").lower() in _SAFE_PLACEHOLDERS


def scan_text(text: str) -> tuple[SecretFinding, ...]:
    """Return ordered, non-overlapping secret-shaped spans in native text.

    Overlapping candidates are merged into the span of the first one (earliest start, then
    rule priority), extended to the furthest end, so no matched character escapes redaction.
    """
    source = _text(text)
    candidates: list[_Candidate] = []
    for rule in _RULES:
        for match in rule.pattern.finditer(source):
            if rule.safe_placeholders and _placeholder_safe(match):
                continue
            candidates.append(
                _Candidate(
                    kind=rule.kind,
                    start=match.start(),
                    end=match.end(),
                    priority=rule.priority,
                )
            )
    candidates.sort(key=lambda row: (row.start, row.priority, -row.end, row.kind.value))
    findings: list[SecretFinding] = []
    for candidate in candidates:
        if findings and candidate.start < findings[-1].end:
            last = findings[-1]
            if candidate.end > last.end:
                findings[-1] = SecretFinding(kind=last.kind, start=last.start, end=candidate.end)
            continue
        findings.append(
            SecretFinding(kind=candidate.kind, start=candidate.start, end=candidate.end)
        )
    return tuple(findings)


def redact_text(text: str) -> str:
    """Return text with every detected span replaced once by ``***``."""
    findings = scan_text(text)
    if not findings:
        return text
    parts: list[str] = []
    cursor = 0
    for finding in findings:
        parts.extend((text[cursor : finding.start], REDACTED))
        cursor = finding.end
    parts.append(text[cursor:])
    return "".join(parts)
