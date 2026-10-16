"""Names are never echoed when they look like a secret (F8, SWSC-10) and a hostile value cannot
crash the loader with a bare ``RecursionError`` (SWSC-09).

Every refusal below is a ``ConfigError`` of the kind the contract names ("all problems are
collected and raised together as one ConfigError"); a test that would see a different exception
type fails with it.
"""

import re
from collections.abc import Callable, Sequence

import pytest
from hypothesis import given
from hypothesis import strategies as st

from tests.unit.config.support import GOVERNOR, Justification, raw_row, row, valid_bootstrap
from trader.config import (
    ConfigError,
    ConfigIssue,
    ConfigRow,
    IssueKind,
    build_settings,
    default_registry,
    parse_row,
)
from trader.config import keys as k
from trader.config.secret_scan import (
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
JUSTIFIED: Justification = {"rationale": "narrowing the set", "evidence_refs": ("ev:1",)}


def refused(rows: Sequence[ConfigRow]) -> ConfigError:
    with pytest.raises(ConfigError) as caught:
        build_settings(valid_bootstrap(), rows)
    return caught.value


def nested_lists(levels: int) -> str:
    return "[" * levels + "]" * levels


def nested_objects(levels: int) -> str:
    return '{"a":' * levels + "1" + "}" * levels


# --- redact_name ---------------------------------------------------------------------------------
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


# --- ConfigIssue: the choke point -----------------------------------------------------------------
@pytest.mark.parametrize("secret", SECRET_NAMES)
def test_an_issue_never_stores_prints_or_reprs_a_secret_shaped_key(secret: str) -> None:
    issue = ConfigIssue(IssueKind.UNKNOWN_KEY, f"paths.{secret}", "not a registered key")
    assert issue.key == f"paths.{REDACTED}"
    assert secret not in str(issue)
    assert secret not in repr(issue)
    assert secret not in str(ConfigError([issue]))


def test_an_issue_with_an_ordinary_key_is_unchanged() -> None:
    issue = ConfigIssue(IssueKind.INVALID_VALUE, "sec.keycheck.interval_min", "outside the domain")
    assert issue.key == "sec.keycheck.interval_min"
    assert str(issue) == "INVALID_VALUE sec.keycheck.interval_min: outside the domain"


# --- the paths a name can take into a message ----------------------------------------------------
@pytest.mark.parametrize("secret", SECRET_NAMES)
def test_an_unknown_registry_name_is_not_echoed(secret: str) -> None:
    with pytest.raises(ConfigError) as caught:
        default_registry().resolve(secret)
    assert caught.value.kinds == {IssueKind.UNKNOWN_KEY}
    assert secret not in str(caught.value)
    assert REDACTED in str(caught.value)


@pytest.mark.parametrize("secret", SECRET_NAMES)
def test_an_unknown_config_row_key_is_not_echoed(secret: str) -> None:
    error = refused([raw_row(secret, '"x"')])
    assert error.kinds == {IssueKind.UNKNOWN_KEY}
    assert secret not in str(error)


@pytest.mark.parametrize(
    "secret", [name for name in SECRET_NAMES if not re.fullmatch(r"[a-z][a-z0-9_]{1,40}", name)]
)
def test_a_family_name_that_fails_its_pattern_is_not_echoed(secret: str) -> None:
    error = refused([raw_row(f"sec.target.{secret}", '"x"')])
    assert error.kinds == {IssueKind.UNKNOWN_KEY}
    assert secret not in str(error)


@pytest.mark.parametrize("secret", SECRET_NAMES)
def test_a_malformed_record_with_a_secret_key_is_not_echoed(secret: str) -> None:
    with pytest.raises(ConfigError) as caught:
        parse_row({"key": secret, "unexpected": 1})
    assert caught.value.kinds == {IssueKind.MALFORMED_ROW}
    assert secret not in str(caught.value)


@pytest.mark.parametrize("secret", SECRET_NAMES)
def test_ai_access_checks_do_not_echo_an_unknown_name(secret: str) -> None:
    registry = default_registry()
    with pytest.raises(ConfigError) as read:
        registry.check_ai_read(secret)
    with pytest.raises(ConfigError) as write:
        registry.check_ai_write(secret, tool="set_promotion_policy", role="RISK_GOVERNOR")
    assert secret not in str(read.value)
    assert secret not in str(write.value)


def test_a_typo_in_a_real_key_name_stays_readable() -> None:
    """Redaction is for secrets only: the usual mistake must still be findable in the message."""
    error = refused([raw_row("sec.isolation.levl", '"L1"')])
    assert "sec.isolation.levl" in str(error)


# --- the scanner looks at keys and walks without recursion ---------------------------------------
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


# --- Registry.parse_value: ConfigError, never RecursionError (SWSC-09) ----------------------------
ACTIVE_SET = k.UNIVERSE_ACTIVE_SET


@pytest.mark.parametrize("levels", [MAX_TREE_DEPTH + 1, 100, 990, 1000, 5000, 30_000])
@pytest.mark.parametrize("shape", [nested_lists, nested_objects])
def test_a_deeply_nested_value_is_a_malformed_row_not_a_crash(
    levels: int, shape: Callable[[int], str]
) -> None:
    text = shape(levels)
    with pytest.raises(ConfigError) as caught:
        default_registry().parse_value(ACTIVE_SET, text)
    assert caught.value.kinds == {IssueKind.MALFORMED_ROW}


@pytest.mark.parametrize("levels", [1, 2, MAX_TREE_DEPTH])
def test_a_shallow_nesting_is_judged_by_the_type_of_the_key(levels: int) -> None:
    with pytest.raises(ConfigError) as caught:
        default_registry().parse_value(ACTIVE_SET, nested_lists(levels))
    assert caught.value.kinds <= {IssueKind.WRONG_TYPE, IssueKind.INVALID_VALUE}
    assert IssueKind.MALFORMED_ROW not in caught.value.kinds


def test_a_poison_class_a_row_is_reported_with_the_other_problems() -> None:
    """A stored hostile value must not stop the loader from reporting everything else."""
    poison = row(ACTIVE_SET, nested_lists(5000), version=1, actor=GOVERNOR, **JUSTIFIED)
    other = row(k.SEC_KEYCHECK_INTERVAL_MIN, '"sixty"')
    error = refused([poison, other])
    assert error.kinds == {IssueKind.MALFORMED_ROW, IssueKind.WRONG_TYPE}
    assert {issue.key for issue in error.issues} == {
        ACTIVE_SET.name,
        k.SEC_KEYCHECK_INTERVAL_MIN.name,
    }


def test_the_documented_value_shapes_are_all_within_the_depth_limit() -> None:
    """No registered key needs more than a list of strings, so the limit rejects nothing real."""
    registry = default_registry()
    assert registry.parse_value(ACTIVE_SET, '["BTCUSDT", "ETHUSDT"]') == ("BTCUSDT", "ETHUSDT")
    assert registry.parse_value(k.TRIGGER_SESSION_FILTER_WINDOWS, '["13:00-21:00"]') == (
        "13:00-21:00",
    )
