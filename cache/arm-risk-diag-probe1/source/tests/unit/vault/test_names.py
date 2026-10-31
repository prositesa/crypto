"""Entry names, namespaces and targets: one pattern with the configuration, nothing echoed."""

import re
import string

import pytest
from hypothesis import given
from hypothesis import strategies as st

from tests.unit.vault.support import canary
from trader.admin.vault.errors import InvalidNameError
from trader.admin.vault.vault import (
    DEFAULT_NAMESPACE,
    ENTRY_NAME_PATTERN,
    NAMESPACE_PATTERN,
    target_name,
    validate_entry_name,
    validate_namespace,
)
from trader.config import keys as config_keys

VALID_NAMES = ["ab", "binance_read", "a" * 41, "key_x_private", "fred_api_key_2"]
INVALID_NAMES = [
    "",
    "a",  # one character is below the pattern
    "a" * 42,  # one character above
    "Binance",  # upper case
    "1abc",  # starts with a digit
    "_abc",
    "ab-cd",  # hyphen
    "ab.cd",  # dot
    "ab cd",
    "ab/cd",
    "ab\\cd",
    "abc\n",  # a trailing newline must not slip through "$"
    "abc\x00",
    f"{chr(0x430)}bc",  # a Cyrillic "a" that looks like a Latin one
    "ab*",
]


def test_the_entry_name_pattern_is_the_one_the_configuration_uses_for_target_names() -> None:
    assert ENTRY_NAME_PATTERN == config_keys._TARGET_NAME


@pytest.mark.parametrize("name", VALID_NAMES)
def test_valid_entry_names_are_accepted(name: str) -> None:
    assert validate_entry_name(name) == name


@pytest.mark.parametrize("name", INVALID_NAMES)
def test_invalid_entry_names_are_refused(name: str) -> None:
    with pytest.raises(InvalidNameError):
        validate_entry_name(name)


@given(name=st.text(max_size=60))
def test_the_validator_agrees_with_an_independent_regular_expression(name: str) -> None:
    expected = re.fullmatch(r"[a-z][a-z0-9_]{1,40}", name) is not None
    try:
        validate_entry_name(name)
    except InvalidNameError:
        assert not expected
    else:
        assert expected


@pytest.mark.parametrize("bad", [None, 5, b"abc", ["abc"]])
def test_a_non_string_name_is_refused_not_crashed_on(bad: object) -> None:
    with pytest.raises(InvalidNameError):
        validate_entry_name(bad)  # type: ignore[arg-type]


def test_a_refused_name_is_not_echoed() -> None:
    typed_by_mistake = canary("Secret-")
    with pytest.raises(InvalidNameError) as caught:
        validate_entry_name(typed_by_mistake)
    assert typed_by_mistake not in str(caught.value)
    assert typed_by_mistake not in repr(caught.value)
    with pytest.raises(InvalidNameError) as caught_namespace:
        validate_namespace(typed_by_mistake)
    assert typed_by_mistake not in str(caught_namespace.value)


@pytest.mark.parametrize(
    "namespace", [DEFAULT_NAMESPACE, "trader-test-0123456789abcdef", "abc", "a.b_c-d"]
)
def test_valid_namespaces_are_accepted(namespace: str) -> None:
    assert validate_namespace(namespace) == namespace


@pytest.mark.parametrize(
    "namespace",
    ["", "ab", "Trader", "trader/x", "trader*", "trader desktop", "t" * 65, "-abc", "abc\n"],
)
def test_invalid_namespaces_are_refused(namespace: str) -> None:
    with pytest.raises(InvalidNameError):
        validate_namespace(namespace)


def test_a_namespace_cannot_carry_a_wildcard_or_a_separator() -> None:
    allowed = set(string.ascii_lowercase + string.digits + "_.-")
    assert not {"*", "/", "\\", " "} & allowed
    assert re.fullmatch(NAMESPACE_PATTERN, "ab*") is None


def test_a_target_is_namespace_slash_name() -> None:
    assert target_name("trader-desktop", "binance_read") == "trader-desktop/binance_read"
    with pytest.raises(InvalidNameError):
        target_name("Bad", "binance_read")
    with pytest.raises(InvalidNameError):
        target_name("trader-desktop", "Bad")


def test_two_namespaces_never_share_a_target() -> None:
    assert target_name("trader-test-aaa", "x_y") != target_name("trader-test-aab", "x_y")
