"""The defaults export, the secret scanner, the error type and the row model."""

import tomllib
from decimal import Decimal
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from tests.conftest import PROJECT_ROOT
from tests.unit.config.support import valid_bootstrap
from trader.config import ConfigError, ConfigIssue, IssueKind, build_settings, default_registry
from trader.config import keys as k
from trader.config.errors import ConfigError as Error
from trader.config.export import render_defaults_toml, toml_literal, write_defaults_example
from trader.config.registry import DefaultKind
from trader.config.rows import ConfigRow, parse_row
from trader.config.secret_scan import LONG_TOKEN_MIN_CHARS, looks_like_secret, tree_has_secret
from trader.config.vocab import ActorKind, KeyClass

EXAMPLE = PROJECT_ROOT / "config" / "settings" / "defaults.export.toml"


# --- the exported defaults ---------------------------------------------------------------------
def test_the_committed_example_equals_the_rendering_of_the_registry() -> None:
    """Drift tripwire. Regenerate with: python -m trader.config.export (config/README.md)"""
    assert EXAMPLE.read_text(encoding="utf-8") == render_defaults_toml()


def test_the_example_is_valid_toml_and_holds_one_entry_per_default() -> None:
    document = tomllib.loads(EXAMPLE.read_text(encoding="utf-8"))
    assert set(document) == {"config"}
    expected = {
        key.name for key in default_registry().keys if key.default.kind is DefaultKind.VALUE
    }
    assert set(document["config"]) == expected


def test_the_example_values_equal_the_settings_defaults() -> None:
    settings = build_settings(valid_bootstrap())
    for name, value in tomllib.loads(EXAMPLE.read_text(encoding="utf-8"))["config"].items():
        actual = settings.values[name]
        if isinstance(actual, tuple):
            assert value == list(actual), name
        elif isinstance(actual, bool | int | float):
            assert value == actual, name
            assert type(value) is type(actual), name
        else:
            assert value == str(actual), name


def test_the_example_says_it_is_not_read_and_there_is_no_settings_yaml() -> None:
    text = EXAMPLE.read_text(encoding="utf-8")
    assert "does NOT read this file" in text
    assert "no settings.yaml" in text.lower() or "There is no settings.yaml" in text


def test_the_example_holds_no_secret_shaped_text() -> None:
    assert not looks_like_secret(EXAMPLE.read_text(encoding="utf-8"))


def test_the_example_is_ascii_with_lf_line_ends() -> None:
    data = EXAMPLE.read_bytes()
    assert data.isascii()
    assert b"\r" not in data
    assert data.endswith(b"\n")


def test_every_default_has_a_comment_naming_class_reach_and_source() -> None:
    lines = EXAMPLE.read_text(encoding="utf-8").splitlines()
    for key in default_registry().keys:
        if key.default.kind is not DefaultKind.VALUE:
            continue
        index = next(i for i, line in enumerate(lines) if line.startswith(f'"{key.name}" ='))
        comment = lines[index - 1]
        assert comment.startswith(f"# {key.name}: class {key.cls.value}, AI reach "), key.name
        assert key.source in comment


def test_an_unset_class_a_key_is_listed_as_unset_not_as_a_value() -> None:
    text = EXAMPLE.read_text(encoding="utf-8")
    assert "# unset by default (no seed value): universe.active_set" in text
    assert '"universe.active_set" =' not in text


def test_write_defaults_example_writes_utf8_with_lf(tmp_path: Path) -> None:
    target = tmp_path / "out.toml"
    write_defaults_example(target)
    assert target.read_bytes() == render_defaults_toml().encode("utf-8")
    assert b"\r\n" not in target.read_bytes()


@pytest.mark.parametrize(
    ("value", "text"),
    [
        (True, "true"),
        (False, "false"),
        (0, "0"),
        (60, "60"),
        (0.25, "0.25"),
        ("L1", '"L1"'),
        ("", '""'),
        ((), "[]"),
        (("a", "b"), '["a", "b"]'),
        (Decimal("1.50"), '"1.50"'),
        ('quote"and\\slash', '"quote\\"and\\\\slash"'),
    ],
)
def test_toml_literals(value: object, text: str) -> None:
    assert toml_literal(value) == text
    assert tomllib.loads(f"x = {text}")["x"] is not None


def test_a_value_without_a_toml_form_is_refused() -> None:
    with pytest.raises(TypeError):
        toml_literal(object())


# --- the secret scanner -------------------------------------------------------------------------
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


# --- the error type -----------------------------------------------------------------------------
def test_a_config_error_needs_at_least_one_issue() -> None:
    with pytest.raises(ValueError, match="at least one issue"):
        Error([])


def test_reason_codes_follow_the_issue_kinds_in_order_without_duplicates() -> None:
    error = ConfigError(
        [
            ConfigIssue(IssueKind.UNKNOWN_KEY, "a", "x"),
            ConfigIssue(IssueKind.CLASS_VIOLATION, "b", "x"),
            ConfigIssue(IssueKind.INVALID_VALUE, "c", "x"),
            ConfigIssue(IssueKind.EVIDENCE_REQUIRED, "d", "x"),
        ]
    )
    assert error.reason_codes == (
        "SYS.CONFIG_INVALID",
        "SYS.CLASS_VIOLATION",
        "SYS.EVIDENCE_REQUIRED",
    )
    assert error.kinds == {
        IssueKind.UNKNOWN_KEY,
        IssueKind.CLASS_VIOLATION,
        IssueKind.INVALID_VALUE,
        IssueKind.EVIDENCE_REQUIRED,
    }
    assert str(error).count("; ") == 3


def test_every_issue_kind_maps_to_a_gl_2_12_reason_code() -> None:
    allowed = {"SYS.CONFIG_INVALID", "SYS.CLASS_VIOLATION", "SYS.EVIDENCE_REQUIRED"}
    assert {ConfigIssue(kind, "k", "d").reason_code for kind in IssueKind} == allowed


# --- the row model -----------------------------------------------------------------------------
GOOD_ROW = {
    "key": "sec.keycheck.interval_min",
    "key_class": "H",
    "type_name": "int",
    "value_json": "15",
    "version": 1,
    "ts_utc_ns": 1_700_000_000_000_000_000,
    "actor": {"kind": "HUMAN"},
}


def test_a_database_record_with_text_enums_is_parsed() -> None:
    row = parse_row(GOOD_ROW)
    assert row.key_class is KeyClass.H
    assert row.actor.kind is ActorKind.HUMAN
    assert row.evidence_refs == ()


@pytest.mark.parametrize(
    "change",
    [
        {"version": 0},
        {"version": True},
        {"version": "1"},
        {"version": 1.0},
        {"ts_utc_ns": -1},
        {"ts_utc_ns": 1.5},
        {"ts_utc_ns": "now"},
        {"key": ""},
        {"key_class": "X"},
        {"key_class": "h"},
        {"type_name": ""},
        {"value_json": 15},
        {"actor": {"kind": "ROBOT"}},
        {"actor": {"kind": "AI"}},
        {"actor": {"kind": "HUMAN", "role": "RISK_GOVERNOR"}},
        {"evidence_refs": [""]},
        {"evidence_refs": [1]},
        {"unexpected": 1},
    ],
)
def test_a_malformed_record_is_refused_as_malformed_row(change: dict[str, object]) -> None:
    with pytest.raises(ConfigError) as caught:
        parse_row({**GOOD_ROW, **change})
    assert caught.value.kinds == {IssueKind.MALFORMED_ROW}


def test_a_record_without_a_key_is_refused_without_crashing() -> None:
    record = {name: value for name, value in GOOD_ROW.items() if name != "key"}
    with pytest.raises(ConfigError) as caught:
        parse_row(record)
    assert caught.value.issues[0].key == "<row>"


def test_a_row_is_immutable() -> None:
    row = parse_row(GOOD_ROW)
    with pytest.raises(ValueError, match="frozen"):
        row.version = 2
    assert isinstance(row, ConfigRow)


def test_the_registered_keys_all_have_a_documented_source() -> None:
    assert all(key.source for key in default_registry().keys)
    assert k.STEP_1B_KEYS


def test_the_export_command_writes_the_given_path(tmp_path: Path) -> None:
    from trader.config.export import main  # noqa: PLC0415

    target = tmp_path / "defaults.toml"
    assert main([str(target)]) == 0
    assert target.read_text(encoding="utf-8") == render_defaults_toml()


def test_a_required_key_without_a_default_is_listed_as_required() -> None:
    from tests.unit.config.support import required_int_key  # noqa: PLC0415
    from trader.config.registry import Registry  # noqa: PLC0415

    text = render_defaults_toml(Registry([required_int_key()]))
    assert "# REQUIRED_NO_DEFAULT: sec.test.required" in text
    assert '"sec.test.required" =' not in text


def test_the_module_runs_as_a_command(tmp_path: Path) -> None:
    import subprocess  # noqa: PLC0415
    import sys  # noqa: PLC0415

    target = tmp_path / "out.toml"
    done = subprocess.run(
        [sys.executable, "-m", "trader.config.export", str(target)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        cwd=PROJECT_ROOT,
    )
    assert done.returncode == 0, done.stderr
    assert target.read_text(encoding="utf-8") == render_defaults_toml()
