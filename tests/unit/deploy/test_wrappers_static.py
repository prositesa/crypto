# Standalone deploy tests use the existing namespace convention.
# ruff: noqa: INP001
"""Wrappers/health/bootstrap static security contracts; no actual credentials."""

import tomllib
from pathlib import Path

from trader.config import parse_bootstrap

ROOT = Path(__file__).resolve().parents[3]
DEPLOY = ROOT / "deploy/router"


def test_wrappers_root_only_env_i_and_no_secret_shell_handling() -> None:
    text = (DEPLOY / "wrappers.sh").read_text(encoding="utf-8")
    assert '[ "$(id -u)" -eq 0 ]' in text
    assert "exec env -i" in text
    assert "--wrapper-vault" not in text  # P6R-08: Core is keyless; no vault wrapper.
    assert "--wrapper-ctl" in text
    assert '"$mode" "$@"' in text
    unset_keys = "unset TRADER_VAULT_KEY TRADER_VAULT_KEY_NEXT\n"
    assert text.count(unset_keys) == 1
    assert "TRADER_VAULT_KEY" not in text.replace(unset_keys, "", 1)
    assert "/proc/1/environ" not in text
    docker = (DEPLOY / "Dockerfile").read_text(encoding="utf-8")
    assert "/usr/local/sbin/trader-vault" not in docker
    assert "COPY --chmod=0700 wrappers.sh /usr/local/sbin/trader-ctl" in docker


def test_safebox_init_wrapper_is_the_same_forwarding_only_root_wrapper() -> None:
    text = (DEPLOY / "wrappers.sh").read_text(encoding="utf-8")
    assert "    trader-safebox) mode=--wrapper-safebox ;;" in text
    names = [line.split(")", 1)[0].strip() for line in text.splitlines() if ") mode=" in line]
    assert names == ["trader-ctl", "trader-safebox", "trader-brain", "trader-vps-check-nokey"]
    assert "    *) printf '%s\\n' 'wrapper name refused' >&2; exit 78 ;;" in text
    docker = (DEPLOY / "Dockerfile").read_text(encoding="utf-8")
    assert "COPY --chmod=0700 wrappers.sh /usr/local/sbin/trader-safebox" in docker
    caller = (DEPLOY / "supervisor_image.py").read_text(encoding="utf-8")
    assert '"--wrapper-safebox": "safebox",' in caller
    assert 'if tuple(arguments) != ("init",):' in caller


def test_health_is_fixed_liveness_only_and_has_no_external_endpoint() -> None:
    text = (DEPLOY / "health.sh").read_text(encoding="utf-8")
    assert "exec env -i" in text
    assert "supervisor_image.py --health" in text
    assert all(
        word not in text for word in ("curl ", "wget ", "https://", "172.31.", "TRADER_VAULT_KEY")
    )
    caller = (DEPLOY / "supervisor_image.py").read_text(encoding="utf-8")
    assert "def liveness(" in caller
    assert 'run.read("status.json", MAX_META)' in caller
    assert "parent != pid" in caller
    assert "HEALTH_AGE_NS: Final = 30 * 1_000_000_000" in caller


def test_bootstrap_matches_native_disjoint_paths_and_human_portal_host() -> None:
    text = (DEPLOY / "bootstrap.example.toml").read_text(encoding="utf-8")
    value = tomllib.loads(text)
    config = parse_bootstrap(text)
    assert config.model_dump(mode="json", exclude_none=True) == value
    assert config.ipc_socket_path() == Path("/run/trader-core/core.sock")
    assert value["dashboard"] == {"host": "172.31.0.2", "port": 8443}
    assert value["ipc"] == {"kind": "unix_socket", "allowed_peer_uids": [0, 1002, 1003]}
    assert value["service"] == {"shutdown_timeout_s": 20}
    assert value["release"] == {"current": "0.0.0.dev0"}
    paths = tuple(Path(text) for text in value["paths"].values())
    for first in paths:
        assert first.is_absolute()
        for second in paths:
            assert first == second or not first.is_relative_to(second)
    assert set(value) == {"paths", "dashboard", "ipc", "release", "service"}


def test_documentation_keeps_c3_and_unimplemented_runtime_explicit() -> None:
    text = (DEPLOY / "README.md").read_text(encoding="utf-8")
    for phrase in (
        "C3 remains OPEN",
        "Config.Env",
        "HELD_RELEASE_DECLARATION_UNAVAILABLE",
        # P6-S1 delivered the watchdog poll; activation itself stays explicitly HELD.
        "symlink flip and stays HELD",
        "HELD_RELEASE_DECLARATION_REFUSED",
        "never declared: no portal listener exists",
        "runtime.heartbeat.interval_s",
        "do not authenticate the producer",
        "No image build, router deployment, official CLI download, provider call or sign-in",
        "not built or accepted",
        "Retained0.1.2 historical source",
        "Q-SI3-1/A3",
    ):
        assert phrase in text
