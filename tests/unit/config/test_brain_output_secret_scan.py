"""Pure scanner controls using the original public HB1 inputs from 736638c01f.

The same 37 inputs exercise detection only. Runtime, native output provenance,
V4 completion, health, budget and durable producer claims remain outside this
file. All markers are public synthetic DATA, never protected file contents.
"""

import hashlib
import json

import pytest

from tests.unit.brain import pack_builders as packs
from trader.config.secret_scan import brain_output_has_secret

PUBLIC_CANARIES = (
    "tvk1:not-a-key",
    "Ab9Z" * 16,
    "-----BEGIN PRIVATE KEY-----",
    "A+/=" * 16,
    hashlib.sha256(b"public synthetic HB1 hex canary").hexdigest(),
    "brain-canary@example.invalid",
    "oauth_code=synthetic-public-code",
    "sk-" + "a" * 20,
)
MALFORMED_SHAPES = ("unterminated_string", "missing_closing_object")


def escaped_document(value: str, shape: str) -> str:
    """Escape every ASCII character without changing the external answer bytes."""
    escaped = "".join(f"\\u{ord(char):04x}" for char in value)
    prefix = '{"provider_note":"' + escaped
    if shape == "unterminated_string":
        return prefix
    if shape == "missing_closing_object":
        return prefix + '"'
    assert shape == "complete"
    return prefix + '"}'


@pytest.mark.parametrize("canary", PUBLIC_CANARIES)
@pytest.mark.parametrize("shape", MALFORMED_SHAPES)
def test_malformed_escaped_secret_is_detected(canary: str, shape: str) -> None:
    assert brain_output_has_secret(escaped_document(canary, shape))


@pytest.mark.parametrize("canary", PUBLIC_CANARIES)
def test_complete_escaped_secret_is_detected(canary: str) -> None:
    assert brain_output_has_secret(escaped_document(canary, "complete"))


@pytest.mark.parametrize("shape", MALFORMED_SHAPES)
def test_benign_malformed_output_is_not_a_secret(shape: str) -> None:
    assert not brain_output_has_secret(escaped_document("ordinary short field", shape))


def test_clean_forecast_output_is_not_a_secret() -> None:
    text = json.dumps(packs.forecast_answer(packs.evidence_pack()))
    assert not brain_output_has_secret(text)


@pytest.mark.parametrize("shape", MALFORMED_SHAPES)
def test_malformed_double_escaped_literal_is_not_decoded_again(shape: str) -> None:
    text = escaped_document(PUBLIC_CANARIES[-1], shape).replace("\\", "\\\\")
    assert not brain_output_has_secret(text)


@pytest.mark.parametrize("sibling", [r"\uZZZZ", r"\u12", r"\q", r"\uD800"])
def test_bad_escape_sibling_does_not_hide_valid_escaped_secret_data(sibling: str) -> None:
    text = escaped_document(PUBLIC_CANARIES[-1], "unterminated_string") + sibling
    assert brain_output_has_secret(text)


@pytest.mark.parametrize(
    "escaped",
    [
        r"\u0074vk1\u003anot-a-key",
        "Bearer" + r"\t" + "abcdefgh12345678",
        ("A+" + r"\/" + "=") * 16,
        "Bearer" + r"\r\n" + "abcdefgh12345678",
    ],
)
def test_adjacent_unicode_and_simple_escape_units_expose_the_same_marker(escaped: str) -> None:
    text = '{"provider_note":"' + escaped
    assert brain_output_has_secret(text)
