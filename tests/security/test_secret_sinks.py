"""FN15 synthetic-canary tests for the bounded text sink scanner; no real secrets."""

import ast
import base64
from itertools import pairwise
from typing import Any, cast

import pytest

from tests.conftest import PROJECT_ROOT
from trader.obs.sink_scanner import REDACTED, SecretFinding, SecretKind, redact_text, scan_text

_RAW = bytes([255]) * 32
_B64 = base64.b64encode(_RAW).decode("ascii")
_B64URL = base64.urlsafe_b64encode(_RAW).decode("ascii")
_HEX = bytes(range(32)).hex()
_KEY_ID = "Ab" * 32
_TVK1 = "tvk1" + "." + "Q7" * 20
_PEM = "-----BEGIN PRIVATE KEY-----\n" + _B64 + "\n-----END PRIVATE KEY-----"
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
)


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
        assert canary not in redact_text(canary)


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
