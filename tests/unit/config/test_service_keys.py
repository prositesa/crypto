"""L8 native configuration: private Unix startup policy and human-only heartbeat."""

import json
from pathlib import Path

import pytest

from tests.unit.config.support import (
    ANALYST,
    GOVERNOR,
    HUMAN,
    VALID_PATHS,
    bootstrap_text,
    row,
    valid_bootstrap,
)
from trader.config import (
    ConfigError,
    IssueKind,
    build_settings,
    default_registry,
    load_settings,
    parse_bootstrap,
)
from trader.config.bootstrap import SUN_PATH_MAX, ServiceSection
from trader.config.keys import RUNTIME_HEARTBEAT_INTERVAL_S
from trader.config.rows import ActorRef
from trader.config.vocab import AiReach, KeyClass


def _ipc_text(lines: str, *, kind: str = '"unix_socket"', run_dir: str | None = None) -> str:
    paths = VALID_PATHS if run_dir is None else {**VALID_PATHS, "run_dir": run_dir}
    return bootstrap_text(paths=paths, kind=kind).replace("[ipc]\n", "[ipc]\n" + lines)


def _refused(text: str) -> ConfigError:
    with pytest.raises(ConfigError) as caught:
        parse_bootstrap(text)
    return caught.value


def test_legacy_bootstrap_gains_only_frozen_safe_l8_defaults() -> None:
    config = parse_bootstrap(bootstrap_text())
    assert config.ipc.socket_path is None
    assert config.ipc_socket_path() == Path(VALID_PATHS["run_dir"]) / "core.sock"
    assert config.ipc.allowed_peer_uids == (0, 1002, 1003)
    assert type(config.ipc.allowed_peer_uids) is tuple
    assert type(config.service) is ServiceSection
    assert config.service.shutdown_timeout_s == 20
    assert type(config.service.shutdown_timeout_s) is int
    with pytest.raises(ValueError, match="frozen"):
        config.service.shutdown_timeout_s = 1
    with pytest.raises(ValueError, match="frozen"):
        config.ipc.allowed_peer_uids = (1002,)


@pytest.mark.parametrize("timeout", [1, 7, 20])
def test_service_shutdown_is_explicit_and_never_above_twenty_seconds(timeout: int) -> None:
    config = parse_bootstrap(bootstrap_text(extra=f"[service]\nshutdown_timeout_s = {timeout}\n"))
    assert config.service.shutdown_timeout_s == timeout


@pytest.mark.parametrize(
    ("literal", "kind"),
    [
        ("0", IssueKind.INVALID_VALUE),
        ("-1", IssueKind.INVALID_VALUE),
        ("21", IssueKind.INVALID_VALUE),
        ("20.0", IssueKind.WRONG_TYPE),
        ('"20"', IssueKind.WRONG_TYPE),
        ("true", IssueKind.WRONG_TYPE),
        ("[]", IssueKind.WRONG_TYPE),
    ],
)
def test_service_shutdown_refuses_wrong_types_and_out_of_range(
    literal: str, kind: IssueKind
) -> None:
    error = _refused(bootstrap_text(extra=f"[service]\nshutdown_timeout_s = {literal}\n"))
    assert error.kinds == {kind}
    assert [issue.key for issue in error.issues] == ["service.shutdown_timeout_s"]


def test_service_has_no_extra_startup_or_trading_fields() -> None:
    error = _refused(bootstrap_text(extra="[service]\ngo_live = true\n"))
    assert error.kinds == {IssueKind.UNKNOWN_KEY}
    assert [issue.key for issue in error.issues] == ["service.go_live"]


@pytest.mark.parametrize(
    ("literal", "expected"),
    [
        ("[0]", (0,)),
        ("[1002, 1003]", (1002, 1003)),
        ("[1003, 0, 1002]", (1003, 0, 1002)),
    ],
)
def test_core_peer_policy_is_only_the_explicit_privileged_subset(
    literal: str, expected: tuple[int, ...]
) -> None:
    config = parse_bootstrap(_ipc_text(f"allowed_peer_uids = {literal}\n"))
    assert config.ipc.allowed_peer_uids == expected


@pytest.mark.parametrize(
    ("literal", "kind"),
    [
        ("[]", IssueKind.INVALID_VALUE),
        ("[1002,1002]", IssueKind.INVALID_VALUE),
        ("[1000]", IssueKind.INVALID_VALUE),
        ("[1001]", IssueKind.INVALID_VALUE),
        ("[1120]", IssueKind.INVALID_VALUE),
        ("[1130]", IssueKind.INVALID_VALUE),
        ("[1134]", IssueKind.INVALID_VALUE),
        ("[0,1000]", IssueKind.INVALID_VALUE),
        ("[-1]", IssueKind.INVALID_VALUE),
        ("[0,true]", IssueKind.WRONG_TYPE),
        ('["1002"]', IssueKind.WRONG_TYPE),
        ("[1002.0]", IssueKind.WRONG_TYPE),
        ("0", IssueKind.WRONG_TYPE),
        ("true", IssueKind.WRONG_TYPE),
    ],
)
def test_invalid_or_foreign_peer_uids_never_enter_core_policy(
    literal: str, kind: IssueKind
) -> None:
    error = _refused(_ipc_text(f"allowed_peer_uids = {literal}\n"))
    assert error.kinds == {kind}
    assert all(issue.key.startswith("ipc.allowed_peer_uids") for issue in error.issues)


def test_explicit_socket_may_be_a_canonical_descendant_of_actual_run_dir() -> None:
    text = _ipc_text('socket_path = "/run/custom/deep/control.sock"\n', run_dir="/run/custom")
    config = parse_bootstrap(text)
    assert config.ipc.socket_path == "/run/custom/deep/control.sock"
    assert config.ipc_socket_path() == Path("/run/custom/deep/control.sock")
    outside = _refused(_ipc_text('socket_path = "/data/run/core.sock"\n', run_dir="/run/custom"))
    assert outside.kinds == {IssueKind.CONTRADICTION}
    assert [issue.key for issue in outside.issues] == ["ipc.socket_path"]


@pytest.mark.parametrize(
    "path",
    [
        "/data/run",
        "/data/runny/core.sock",
        "/else/core.sock",
        "relative.sock",
        "/data/run/../core.sock",
        "/data/run/./core.sock",
        "/data//run/core.sock",
        "/data/run/core.sock/",
        "/data/run/core.sock ",
        "/data/run/\x00.sock",
        "/data/run/\\sock",
    ],
)
def test_socket_name_cannot_escape_or_hide_a_noncanonical_path(path: str) -> None:
    error = _refused(_ipc_text(f"socket_path = {json.dumps(path)}\n"))
    assert error.kinds <= {IssueKind.INVALID_VALUE, IssueKind.CONTRADICTION}
    assert [issue.key for issue in error.issues] == ["ipc.socket_path"]
    assert path not in str(error)


@pytest.mark.parametrize("literal", ["true", "1", "[]"])
def test_socket_path_is_text_only(literal: str) -> None:
    assert _refused(_ipc_text(f"socket_path = {literal}\n")).kinds == {IssueKind.WRONG_TYPE}


def test_loopback_tcp_never_accepts_a_second_unix_socket_path() -> None:
    error = _refused(_ipc_text('socket_path = "/data/run/core.sock"\n', kind='"loopback_tcp"'))
    assert error.kinds == {IssueKind.CONTRADICTION}
    assert [issue.key for issue in error.issues] == ["ipc.socket_path"]
    assert parse_bootstrap(bootstrap_text(kind='"loopback_tcp"')).ipc_socket_path() is None


def test_unix_socket_limit_counts_utf8_bytes_and_its_nul() -> None:
    prefix = "/data/run/"
    remaining = SUN_PATH_MAX - 1 - len(prefix.encode("utf8"))
    accepted = prefix + "é" * (remaining // 2) + "x" * (remaining % 2)
    assert len(accepted.encode("utf8")) == SUN_PATH_MAX - 1
    config = parse_bootstrap(_ipc_text(f"socket_path = {json.dumps(accepted)}\n"))
    assert config.ipc.socket_path == accepted
    error = _refused(_ipc_text(f"socket_path = {json.dumps(accepted + 'x')}\n"))
    assert error.kinds == {IssueKind.CONTRADICTION}
    assert [issue.key for issue in error.issues] == ["ipc.socket_path"]


def test_socket_text_validation_never_resolves_or_inspects_the_filesystem(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def unexpected(_self: Path) -> None:
        raise AssertionError("bootstrap text validation touched the filesystem")

    monkeypatch.setattr(Path, "resolve", unexpected)
    monkeypatch.setattr(Path, "stat", unexpected)
    config = parse_bootstrap(_ipc_text('socket_path = "/data/run/deep/core.sock"\n'))
    assert config.ipc.socket_path == "/data/run/deep/core.sock"


def test_l8_heartbeat_uses_native_human_only_settings_key_with_five_second_default() -> None:
    key = RUNTIME_HEARTBEAT_INTERVAL_S
    registry = default_registry()
    assert key.name == "runtime.heartbeat.interval_s"
    assert key.cls is KeyClass.H
    rule = registry.rule_for(key.name)
    assert rule is not None
    assert rule.cls is KeyClass.H
    assert rule.ai_reach is AiReach.NEVER
    settings = build_settings(valid_bootstrap())
    assert settings.get(key) == 5
    assert type(settings.get(key)) is int
    assert settings.version_of(key) == 0


@pytest.mark.parametrize("seconds", [1, 5, 10, 21, 120])
def test_human_row_may_set_positive_heartbeat_without_a_shutdown_limit(seconds: int) -> None:
    key = RUNTIME_HEARTBEAT_INTERVAL_S
    settings = build_settings(valid_bootstrap(), [row(key, str(seconds), actor=HUMAN)])
    assert settings.get(key) == seconds
    assert settings.version_of(key) == 1


@pytest.mark.parametrize(
    ("literal", "kind"),
    [
        ("0", IssueKind.INVALID_VALUE),
        ("-1", IssueKind.INVALID_VALUE),
        ("true", IssueKind.WRONG_TYPE),
        ('"5"', IssueKind.WRONG_TYPE),
        ("5.0", IssueKind.WRONG_TYPE),
        ("null", IssueKind.WRONG_TYPE),
        ("[]", IssueKind.WRONG_TYPE),
    ],
)
def test_bad_heartbeat_row_is_refused_instead_of_falling_back_to_five(
    literal: str, kind: IssueKind
) -> None:
    key = RUNTIME_HEARTBEAT_INTERVAL_S
    with pytest.raises(ConfigError) as caught:
        build_settings(valid_bootstrap(), [row(key, literal)])
    assert caught.value.kinds == {kind}
    assert [issue.key for issue in caught.value.issues] == [key.name]


@pytest.mark.parametrize("actor", [GOVERNOR, ANALYST])
def test_ai_cannot_write_the_runtime_heartbeat_even_with_a_valid_value(actor: ActorRef) -> None:
    key = RUNTIME_HEARTBEAT_INTERVAL_S
    with pytest.raises(ConfigError) as caught:
        build_settings(valid_bootstrap(), [row(key, "7", actor=actor)])
    assert caught.value.kinds == {IssueKind.CLASS_VIOLATION}


def test_ai_cannot_relabel_heartbeat_as_class_a_to_get_a_write() -> None:
    key = RUNTIME_HEARTBEAT_INTERVAL_S
    with pytest.raises(ConfigError) as caught:
        build_settings(valid_bootstrap(), [row(key, "7", actor=ANALYST, key_class=KeyClass.A)])
    assert caught.value.kinds == {IssueKind.CLASS_MISMATCH, IssueKind.CLASS_VIOLATION}


def test_existing_load_settings_pipeline_joins_bootstrap_and_runtime_row(tmp_path: Path) -> None:
    path = tmp_path / "bootstrap.toml"
    text = _ipc_text('socket_path = "/data/run/service/core.sock"\nallowed_peer_uids = [0]\n')
    path.write_text(text + "[service]\nshutdown_timeout_s = 7\n", encoding="utf8")
    settings = load_settings(path, [row(RUNTIME_HEARTBEAT_INTERVAL_S, "9", actor=HUMAN)])
    assert settings.get(RUNTIME_HEARTBEAT_INTERVAL_S) == 9
    assert settings.bootstrap.ipc.allowed_peer_uids == (0,)
    assert settings.bootstrap.service.shutdown_timeout_s == 7
    assert settings.bootstrap.ipc_socket_path() == Path("/data/run/service/core.sock")
