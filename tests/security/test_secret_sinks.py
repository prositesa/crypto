"""FN15 synthetic-canary tests for the bounded text sink scanner; no real secrets."""

import ast
import base64
import hashlib
from itertools import pairwise
from typing import Any, cast

import pytest

from tests.conftest import PROJECT_ROOT
from trader.adapters.base.transport.scrub import SECRET_FIELD_NAMES, SECRET_HEADER_NAMES
from trader.obs.sink_scanner import REDACTED, SecretFinding, SecretKind, redact_text, scan_text
from trader_safebox.vault.vaultkey import VaultKey

_RAW = bytes([255]) * 32
_B64 = base64.b64encode(_RAW).decode("ascii")
_B64URL = base64.urlsafe_b64encode(_RAW).decode("ascii")
_HEX = bytes(range(32)).hex()
_KEY_ID = "Ab" * 32


def _base64url(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")


def _tvk1_text(value: bytes) -> str:
    """The documented key text: tvk1.<43 base64url>.<6-character check> (SafeBox vaultkey.py)."""
    check = hashlib.sha256(b"trader-vault/1/check" + value).digest()[:4]
    return "tvk1." + _base64url(value) + "." + _base64url(check)


def _pem(label: str, body: bytes) -> str:
    encoded = base64.b64encode(body).decode("ascii")
    lines = [encoded[index : index + 64] for index in range(0, len(encoded), 64)]
    return "\n".join([f"-----BEGIN {label}-----", *lines, f"-----END {label}-----"])


_TVK1 = _tvk1_text(bytes([3]) * 32)
_PEM = "-----BEGIN PRIVATE KEY-----\n" + _B64 + "\n-----END PRIVATE KEY-----"
# Bybit's self-generated RSA-2048 key (mv-design PLAN.md 4.6) in PKCS#1 and PKCS#8 framing, with
# a synthetic body of a 2048-bit key's DER size.
_RSA_BODY = bytes(range(256)) * 4 + bytes(range(167))
_RSA_PEM = _pem("RSA PRIVATE KEY", _RSA_BODY)
_PKCS8_PEM = _pem("PRIVATE KEY", _RSA_BODY)
_JWT = "eyJhbGciOiJIUzI1NiJ9" + "." + "c3ViIjoiMTIzNDU2Nzg5MCJ9" + "." + _B64URL.rstrip("=")
_GITHUB = "ghp_" + "aB1" * 12
_SK = "sk-" + "zZ9" * 12
_WIREGUARD = base64.b64encode(bytes([7]) * 32).decode("ascii")
_DEVICE = "__Host-trader_dev" + "=" + base64.urlsafe_b64encode(bytes([9]) * 32).decode("ascii")
_PAIRING = "pair_code=" + "ABCD2345"
_SSH = "-----BEGIN OPENSSH PRIVATE KEY-----\n" + _B64URL + "\n-----END OPENSSH PRIVATE KEY-----"
_SMTP = "smtp_password=" + "abcd efgh ijkl mnop"

CANARIES = (
    (SecretKind.TVK1, _TVK1),
    (SecretKind.PRIVATE_KEY, _PEM),
    (SecretKind.PRIVATE_KEY, _RSA_PEM),
    (SecretKind.PRIVATE_KEY, _PKCS8_PEM),
    # A PEM kept inside a JSON string: its line breaks are the two characters backslash and n.
    (SecretKind.PRIVATE_KEY, _RSA_PEM.replace("\n", "\\n")),
    (SecretKind.ENCODED_SECRET, _B64),
    (SecretKind.ENCODED_SECRET, _B64URL),
    (SecretKind.KEY_ID, _HEX),
    (SecretKind.KEY_ID, _KEY_ID),
    (SecretKind.JWT, _JWT),
    (SecretKind.GITHUB_TOKEN, _GITHUB),
    (SecretKind.API_TOKEN, _SK),
    (SecretKind.ENCODED_SECRET, _WIREGUARD),
    (SecretKind.DEVICE_COOKIE, _DEVICE),
    (SecretKind.PAIRING_CODE, _PAIRING),
    (SecretKind.PRIVATE_KEY, _SSH),
    (SecretKind.SMTP_APP_PASSWORD, _SMTP),
    # The unspaced 16 letters, and the app_password spelling with hyphens.
    (SecretKind.SMTP_APP_PASSWORD, "smtp_password=" + "abcdefghijklmnop"),
    (SecretKind.SMTP_APP_PASSWORD, "app_password=" + "abcd-efgh-ijkl-mnop"),
)


def test_the_tvk1_canary_is_the_documented_key_text() -> None:
    """The canary is a key the SafeBox vault accepts, so the scanner is tested on the real shape."""
    assert len(_TVK1) == 55
    assert _TVK1.count(".") == 2
    with VaultKey.parse(_TVK1) as key:
        assert not key.is_wiped


@pytest.mark.parametrize(("kind", "canary"), CANARIES)
def test_every_fn15_canary_is_found_once_and_fully_redacted(kind: SecretKind, canary: str) -> None:
    text = f"prefix {canary} suffix"
    findings = scan_text(text)
    assert len(findings) == 1
    finding = findings[0]
    assert finding.kind is kind
    assert finding.start == len("prefix ")
    assert finding.end == finding.start + len(canary)
    assert canary not in repr(findings)
    assert redact_text(text) == f"prefix {REDACTED} suffix"
    assert canary not in redact_text(text)


def test_multiple_canaries_have_ordered_non_overlapping_findings() -> None:
    text = f"{_TVK1}\n{_JWT}\n{_DEVICE}\n{_PEM}"
    findings = scan_text(text)
    assert [finding.kind for finding in findings] == [
        SecretKind.TVK1,
        SecretKind.JWT,
        SecretKind.DEVICE_COOKIE,
        SecretKind.PRIVATE_KEY,
    ]
    assert all(left.end <= right.start for left, right in pairwise(findings))
    redacted = redact_text(text)
    for canary in (_TVK1, _JWT, _DEVICE, _PEM, _B64):
        assert canary not in redacted


@pytest.mark.parametrize(
    "safe",
    [
        "Risk Engine APPROVED; Execution FILLED",
        "token=UNKNOWN",
        "password: ABSENT",
        "api_key=None",
        "secret=***",
        "pair_code=UNKNOWN",
        "portal is DISABLED",
        "token=not-set",
        "Authorization: Bearer ***",
        "A" * 39,
        '{"token": "UNKNOWN"}',
        '{"api_key": null}',
        "{'password': 'ABSENT'}",
        "client_secret=None",
        # Model usage counters are not credentials.
        "max_tokens=4096",
        "token_count=12",
        "authentication: ok",
    ],
)
def test_safe_operational_text_is_unchanged(safe: str) -> None:
    assert scan_text(safe) == ()
    assert redact_text(safe) == safe


def test_generic_token_starts_at_forty_characters() -> None:
    findings = scan_text("A" * 40)
    assert len(findings) == 1
    assert findings[0].kind is SecretKind.ENCODED_SECRET
    assert redact_text("A" * 40) == REDACTED


def test_named_bearer_signature_and_header_shapes() -> None:
    cases = (
        (SecretKind.BEARER_TOKEN, "Bearer " + "aB1" * 12),
        (SecretKind.SIGNATURE, "signature=" + "aB1" * 12),
        (SecretKind.KEY_HEADER, "X-MBX-APIKEY: " + "aB1" * 12),
        (SecretKind.SECRET_ASSIGNMENT, "api_key=" + "aB1" * 12),
    )
    for kind, canary in cases:
        assert [finding.kind for finding in scan_text(canary)] == [kind]
        # Each case is the whole text, so the whole text is one redaction: no tail survives.
        assert redact_text(canary) == REDACTED


_SHORT = "aB1" * 6
_BASIC = base64.b64encode(b"user:pass").decode("ascii")
_TAIL = "xY9" * 8


@pytest.mark.parametrize(
    ("text", "secret"),
    [
        # The credential after an Authorization scheme word is the header value.
        ("Authorization: Bearer " + _SHORT, _SHORT),
        ("authorization=" + '"' + "Basic " + _BASIC + '"', _BASIC),
        ("Authorization: Digest " + _SHORT, _SHORT),
        ("Authorization: Token " + _SHORT, _SHORT),
        ("Authorization: Negotiate " + _SHORT, _SHORT),
        # A 64-character key id that continues as a longer encoded run is merged, not cut.
        (_KEY_ID + "+" + _TAIL, _TAIL),
    ],
)
def test_no_part_of_a_detected_secret_survives_redaction(text: str, secret: str) -> None:
    findings = scan_text(text)
    assert len(findings) == 1
    begin = text.index(secret)
    assert findings[0].start <= begin
    assert findings[0].end >= begin + len(secret)
    assert secret not in redact_text(text)
    assert secret not in repr(findings)


@pytest.mark.parametrize(
    "name",
    [
        "token=",
        "secret=",
        "password=",
        "passwd: ",
        "api-key=",
        "apikey=",
        "api_key: ",
        "passphrase=",
        "secret_key=",
    ],
)
def test_every_assignment_keyword_redacts_a_short_value(name: str) -> None:
    """A value under 40 characters is not an encoded run; only its name finds it."""
    text = name + _SHORT
    assert [finding.kind for finding in scan_text(text)] == [SecretKind.SECRET_ASSIGNMENT]
    assert redact_text(text) == REDACTED


@pytest.mark.parametrize(
    ("text", "redacted"),
    [
        # A prefixed name: the secret word follows an underscore, where \b never fires.
        ("client_secret=" + _SHORT, "client_" + REDACTED),
        ("access_token=" + _SHORT, "access_" + REDACTED),
        ("db_password=" + _SHORT, "db_" + REDACTED),
        ("smtp_password=" + "Abc123!xyz", "smtp_" + REDACTED),
        # JSON and Python repr: a closing quote stands between the name and the separator.
        ('{"api_key": "' + _SHORT + '"}', '{"' + REDACTED + "}"),
        ('{"secret": "' + _SHORT + '"}', '{"' + REDACTED + "}"),
        ("{'token': '" + _SHORT + "'}", "{'" + REDACTED + "}"),
        # A JSON frame kept as a string inside another JSON text.
        ('{\\"secret\\": \\"' + _SHORT + '\\"}', '{\\"' + REDACTED + '"}'),
        # A quoted value is removed up to its closing quote, spaces included.
        ('password="' + "two words" + '"', REDACTED),
    ],
)
def test_prefixed_and_quoted_secret_names_are_found(text: str, redacted: str) -> None:
    assert [finding.kind for finding in scan_text(text)] == [SecretKind.SECRET_ASSIGNMENT]
    assert redact_text(text) == redacted


# Synthetic venue credentials in the documented shapes (mv-design PLAN.md 4.6): a Bybit HMAC key
# (18 characters) and secret (36), an OKX key (a UUID), secret (32 hex) and a passphrase the user
# chooses, and the request signatures (Bybit 64 hex, OKX 44 base64).
_BYBIT_KEY = "XyZ12abCDe34fGh56J"
_BYBIT_SECRET = "aB1cD2" * 6
_BYBIT_SIGN = "ab" * 32
_OKX_KEY = "a1b2c3d4-e5f6-4a7b-8c9d-0e1f2a3b4c5d"
_OKX_SECRET = "0123456789ABCDEF" * 2
_OKX_PASSPHRASE = "Tr4derPass!"
_OKX_SPACED_PASSPHRASE = "Tr4der pass phrase"
_OKX_SIGN = base64.b64encode(bytes([11]) * 32).decode("ascii")

VENUE_SECRETS = (
    # Bybit HMAC fallback: header, name=value, JSON, Python repr of the header pairs.
    (SecretKind.KEY_HEADER, "X-BAPI-API-KEY: " + _BYBIT_KEY, _BYBIT_KEY),
    (SecretKind.SECRET_ASSIGNMENT, "api_key=" + _BYBIT_KEY, _BYBIT_KEY),
    (SecretKind.SECRET_ASSIGNMENT, '{"api_key": "' + _BYBIT_KEY + '"}', _BYBIT_KEY),
    (SecretKind.KEY_HEADER, "('X-BAPI-API-KEY', '" + _BYBIT_KEY + "')", _BYBIT_KEY),
    (SecretKind.SECRET_ASSIGNMENT, "hmac_bybit_secret=" + _BYBIT_SECRET, _BYBIT_SECRET),
    (SecretKind.SECRET_ASSIGNMENT, '{"hmac_bybit_secret": "' + _BYBIT_SECRET + '"}', _BYBIT_SECRET),
    (SecretKind.KEY_HEADER, "X-BAPI-SIGN: " + _BYBIT_SIGN, _BYBIT_SIGN),
    # OKX key, secret and passphrase.
    (SecretKind.KEY_HEADER, "OK-ACCESS-KEY: " + _OKX_KEY, _OKX_KEY),
    (SecretKind.SECRET_ASSIGNMENT, "venue_okx_api_key=" + _OKX_KEY, _OKX_KEY),
    (SecretKind.SECRET_ASSIGNMENT, '{"apiKey": "' + _OKX_KEY + '"}', _OKX_KEY),
    (SecretKind.SECRET_ASSIGNMENT, "venue_okx_secret=" + _OKX_SECRET, _OKX_SECRET),
    (SecretKind.SECRET_ASSIGNMENT, '{"secret": "' + _OKX_SECRET + '"}', _OKX_SECRET),
    (SecretKind.KEY_HEADER, "OK-ACCESS-PASSPHRASE: " + _OKX_PASSPHRASE, _OKX_PASSPHRASE),
    (SecretKind.SECRET_ASSIGNMENT, "venue_okx_passphrase=" + _OKX_PASSPHRASE, _OKX_PASSPHRASE),
    (
        SecretKind.SECRET_ASSIGNMENT,
        '{"passphrase": "' + _OKX_SPACED_PASSPHRASE + '"}',
        _OKX_SPACED_PASSPHRASE,
    ),
    (SecretKind.KEY_HEADER, "OK-ACCESS-SIGN: " + _OKX_SIGN, _OKX_SIGN),
)


@pytest.mark.parametrize(("kind", "text", "secret"), VENUE_SECRETS)
def test_every_venue_secret_shape_is_found_and_fully_redacted(
    kind: SecretKind, text: str, secret: str
) -> None:
    findings = scan_text(text)
    assert [finding.kind for finding in findings] == [kind]
    finding = findings[0]
    begin = text.index(secret)
    assert finding.start <= begin
    assert finding.end >= begin + len(secret)
    redacted = redact_text(text)
    assert redacted == text[: finding.start] + REDACTED + text[finding.end :]
    assert secret not in redacted
    assert secret not in repr(findings)


# The transport scrubber's secret headers and fields, without the Kraken nonce (a counter) and the
# two Kraken WebSocket challenge fields, which only the transport may name (SCOPE-STREAM, KR4).
_KRAKEN_CHALLENGE_FIELDS = tuple(name for name in SECRET_FIELD_NAMES if name.endswith("_challenge"))
_TRANSPORT_SECRET_NAMES = tuple(
    name
    for name in (*SECRET_HEADER_NAMES, *SECRET_FIELD_NAMES)
    if name != "nonce" and name not in _KRAKEN_CHALLENGE_FIELDS
)


@pytest.mark.parametrize("name", _TRANSPORT_SECRET_NAMES)
def test_every_secret_name_of_the_transport_scrubber_is_found(name: str) -> None:
    """The scanner is no narrower than the transport PatternScrubber it complements."""
    assert "nonce" in SECRET_HEADER_NAMES
    assert len(_KRAKEN_CHALLENGE_FIELDS) == 2
    for text, redacted in (
        (name + ": " + _SHORT, REDACTED),
        (name.upper() + "=" + _SHORT, REDACTED),
        ('{"' + name + '": "' + _SHORT + '"}', '{"' + REDACTED + "}"),
    ):
        assert len(scan_text(text)) == 1, text
        assert redact_text(text) == redacted, text


@pytest.mark.parametrize("name", _KRAKEN_CHALLENGE_FIELDS)
def test_a_signed_challenge_is_found_as_a_long_encoded_run(name: str) -> None:
    """A signed challenge is a 64-byte digest, 88 base64 characters; the run rule removes it."""
    signature = base64.b64encode(bytes([13]) * 64).decode("ascii")
    text = '{"' + name + '": "' + signature + '"}'
    assert [finding.kind for finding in scan_text(text)] == [SecretKind.ENCODED_SECRET]
    assert signature not in redact_text(text)


@pytest.mark.parametrize(
    "label", ["PRIVATE KEY", "RSA PRIVATE KEY", "OPENSSH PRIVATE KEY", "ENCRYPTED PRIVATE KEY"]
)
def test_a_pem_cut_off_before_its_end_line_is_redacted_to_the_end(label: str) -> None:
    """A truncated or size-capped log field keeps no part of the key body."""
    body = base64.b64encode(bytes(range(32))).decode("ascii")[:30]
    text = f"log: -----BEGIN {label}-----\n{body}"
    findings = scan_text(text)
    assert [finding.kind for finding in findings] == [SecretKind.PRIVATE_KEY]
    assert findings[0].start == len("log: ")
    assert findings[0].end == len(text)
    assert redact_text(text) == "log: " + REDACTED


def test_an_earlier_lower_priority_secret_is_kept_beside_a_later_one() -> None:
    """Findings are ordered by position first: a later, stronger match never hides an earlier."""
    text = "A" * 40 + " " + _GITHUB
    findings = scan_text(text)
    assert [finding.kind for finding in findings] == [
        SecretKind.ENCODED_SECRET,
        SecretKind.GITHUB_TOKEN,
    ]
    assert redact_text(text) == REDACTED + " " + REDACTED


def test_finding_record_refuses_invalid_bounds() -> None:
    with pytest.raises(ValueError, match="start/end"):
        SecretFinding(kind=SecretKind.JWT, start=0, end=0)


@pytest.mark.parametrize("bad", [b"bytes", 1, None, object()])
def test_non_string_input_is_refused_without_echo(bad: object) -> None:
    with pytest.raises(TypeError, match="native str") as caught:
        scan_text(cast("Any", bad))
    assert str(caught.value) == "text must be a native str"


def test_scanner_is_stdlib_only_and_has_no_io_or_secret_store_calls() -> None:
    path = PROJECT_ROOT / "src" / "trader" / "obs" / "sink_scanner.py"
    tree = ast.parse(path.read_bytes(), filename=str(path))
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name.split(".", 1)[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module.split(".", 1)[0])
    assert imported <= {"re", "dataclasses", "enum", "typing"}
    banned = {
        "open",
        "print",
        "eval",
        "exec",
        "__import__",
        "getenv",
        "read_text",
        "read_bytes",
        "write_text",
        "write_bytes",
    }
    assert not any(
        isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in banned
        for node in ast.walk(tree)
    )
