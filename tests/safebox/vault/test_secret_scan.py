"""Original portable scanner, name and iterative depth controls in the own package."""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from trader_safebox.vault.secret_scan import (
    LONG_TOKEN_MIN_CHARS,
    MAX_TREE_DEPTH,
    REDACTED,
    TreeTooDeepError,
    looks_like_secret,
    redact_name,
    tree_has_secret,
)

SECRET_NAMES = [
    "A" * 64,
    "k" * 41,
    "sk-" + "a" * 30,
    "api_key=abc",
    "Bearer abcdefgh12345678",
    "-----BEGIN PRIVATE KEY-----",
    "a1" * 32,
]


@pytest.mark.parametrize(
    "text",
    [
        "A" * 64,
        "a1" * 32,
        "x" * LONG_TOKEN_MIN_CHARS,
        "-----BEGIN PRIVATE KEY-----",
        "-----begin rsa private key-----",
        "GET /fapi/v1/order?symbol=BTCUSDT&signature=abcdef",
        "X-MBX-APIKEY: abc",
        "Authorization: Bearer abcdefgh12345678",
        "api_key=value",
        "API-KEY: value",
        "apikey : value",
        "secret=value",
        "password: hunter2",
        "passwd=x",
        "token=abc",
        "sk-abcdefghijklmnopqrstuv",
        "AKIAABCDEFGHIJKLMNOP",
    ],
)
def test_secret_shapes_are_recognised(text: str) -> None:
    assert looks_like_secret(text)


@pytest.mark.parametrize(
    "text",
    [
        "",
        "L1",
        "BTCUSDT",
        "13:00-21:00",
        "C:/Users/test/AppData/Local/trader/data",
        "binance_trade_key",
        "0.0.0.dev0",
        "x" * (LONG_TOKEN_MIN_CHARS - 1),
        "01ARZ3NDEKTSV4RRFFQ69G5FAV",  # a ULID (26 characters)
        "TRD-01ARZ3NDEKTSV4RRFFQ69G5FAV",  # a client order id (30 characters)
        "the key was rotated",
        "tokens per window",
        "Service Unavailable",
    ],
)
def test_ordinary_values_are_not_flagged(text: str) -> None:
    assert not looks_like_secret(text)


def test_the_scanner_walks_nested_values() -> None:
    secret = "B" * 50
    assert tree_has_secret({"a": [{"b": (secret,)}]})
    assert tree_has_secret([1, 2.5, None, True, {"k": secret}])
    assert not tree_has_secret({"a": [1, 2, {"b": ("ok",)}], "c": None})
    assert not tree_has_secret(12345)


@given(st.text(alphabet=st.characters(whitelist_categories=("Ll", "Lu", "Nd", "Zs")), max_size=39))
def test_short_text_without_markers_is_never_flagged_by_the_length_rule(text: str) -> None:
    # Short words may still match a marker such as "token="; they cannot match with no "=" or ":".
    if "=" not in text and ":" not in text and "-----" not in text and "sk-" not in text:
        assert not looks_like_secret(text)


@pytest.mark.parametrize("secret", SECRET_NAMES)
def test_a_secret_shaped_name_is_redacted_whole_or_by_segment(secret: str) -> None:
    assert looks_like_secret(secret)  # the premise: the scanner recognises each of them
    assert redact_name(secret) == REDACTED
    assert redact_name(f"paths.{secret}") == f"paths.{REDACTED}"
    assert redact_name(f"{secret}.x.y") == f"{REDACTED}.x.y"
    assert secret not in redact_name(f"a.{secret}.b")


@pytest.mark.parametrize(
    "name", ["paths.data_dir", "sec.isolation.levl", "mystery.key", "", "x", "universe.active_set"]
)
def test_an_ordinary_name_is_returned_unchanged(name: str) -> None:
    assert redact_name(name) == name


def test_a_pattern_that_spans_a_dot_is_redacted_as_a_whole() -> None:
    """A bearer token whose own dots split it: no single segment matches, the whole name does."""
    name = "Bearer a.b.c.defghijk"
    assert looks_like_secret(name)
    assert not any(looks_like_secret(part) for part in name.split("."))
    assert redact_name(name) == REDACTED


@given(st.text(max_size=80))
def test_the_redacted_name_never_looks_like_a_secret(name: str) -> None:
    assert not looks_like_secret(redact_name(name))


def test_a_secret_used_as_a_mapping_key_is_found() -> None:
    assert tree_has_secret({"A" * 64: 1})
    assert tree_has_secret([{"ok": [{"B" * 50: None}]}])
    assert not tree_has_secret({"ok": {"fine": ["x", 1, None]}})


def nest(levels: int) -> list[object]:
    node: list[object] = []
    for _ in range(levels - 1):
        node = [node]
    return node


def test_the_deepest_accepted_tree_has_exactly_the_limit_of_containers() -> None:
    assert MAX_TREE_DEPTH == 8
    assert not tree_has_secret(nest(MAX_TREE_DEPTH))
    with pytest.raises(TreeTooDeepError):
        tree_has_secret(nest(MAX_TREE_DEPTH + 1))


@pytest.mark.parametrize("levels", [MAX_TREE_DEPTH + 1, 990, 1000, 5000, 100_000])
def test_a_deep_tree_is_refused_without_a_recursion_error(levels: int) -> None:
    with pytest.raises(TreeTooDeepError):
        tree_has_secret(nest(levels))


def test_depth_is_refused_even_when_a_secret_is_present() -> None:
    """Whether a secret shows up first must not decide the exception type."""
    deep: object = [["A" * 64, nest(MAX_TREE_DEPTH + 2)]]
    with pytest.raises(TreeTooDeepError):
        tree_has_secret(deep)
