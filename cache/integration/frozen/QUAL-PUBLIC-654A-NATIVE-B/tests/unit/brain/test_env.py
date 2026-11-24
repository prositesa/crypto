"""B6 local environment preflight; no accounts, files or processes are opened."""

import dataclasses
from pathlib import Path
from typing import Final

import pytest

from trader_domain.brain_specs import CLAUDE_SPEC, CODEX_SPEC, GROK_SPEC, ProviderSpec
from trader_harness.supervisor.env import build_env

HOME: Final = Path("/accounts/one")
RUN: Final = Path("/runs/request-one")


def test_the_whole_grok_environment_is_explicit_constants(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("XAI_API_KEY", "GH_TOKEN", "HTTP_PROXY", "PYTHONPATH", "GROK_MEMORY"):
        monkeypatch.setenv(name, "poisoned-parent")
    assert build_env(GROK_SPEC, HOME, RUN) == {
        "PATH": "/data/bin/grok_cli/1.0.52/bin:/usr/bin:/bin",
        "HOME": "/accounts/one",
        "LANG": "C.UTF-8",
        "LC_ALL": "C.UTF-8",
        "TZ": "UTC",
        "TERM": "dumb",
        "NO_COLOR": "1",
        "TMPDIR": "/runs/request-one/tmp",
        "GROK_DISABLE_AUTOUPDATER": "1",
        "GROK_MEMORY": "0",
    }


def test_claude_requires_the_explicit_timeout_value() -> None:
    with pytest.raises(ValueError, match="api_timeout_ms"):
        build_env(CLAUDE_SPEC, HOME, RUN)
    env = build_env(CLAUDE_SPEC, HOME, RUN, api_timeout_ms=140_000)
    assert env["API_TIMEOUT_MS"] == "140000"
    assert env["HOME"] == "/accounts/one"
    assert env["CLAUDE_CONFIG_DIR"] == "/accounts/one/.claude"


@pytest.mark.parametrize("timeout", [0, -1, True])
def test_timeout_values_are_strict_positive_integers(timeout: int) -> None:
    with pytest.raises(ValueError, match="positive integer"):
        build_env(CLAUDE_SPEC, HOME, RUN, api_timeout_ms=timeout)


@pytest.mark.parametrize(
    "name", ["XAI_API_KEY", "xai_api_key", "OPENAI_BASE_URL", "LD_PRELOAD", "XDG_CONFIG_HOME"]
)
def test_a_mutated_spec_cannot_smuggle_parent_or_key_names(name: str) -> None:
    spec = dataclasses.replace(GROK_SPEC, env_required=(*GROK_SPEC.env_required, (name, "x")))
    with pytest.raises(ValueError, match="forbidden environment names"):
        build_env(spec, HOME, RUN)


def test_duplicate_environment_names_are_not_silently_overwritten() -> None:
    spec = dataclasses.replace(GROK_SPEC, env_required=(*GROK_SPEC.env_required, ("HOME", "/x")))
    with pytest.raises(ValueError, match="occurs twice"):
        build_env(spec, HOME, RUN)


@pytest.mark.parametrize(
    ("home", "run"),
    [
        (Path("relative"), RUN),
        (HOME, Path("relative")),
        (Path("/accounts/../other"), RUN),
        (HOME, Path("/runs/../other")),
        (Path("/accounts/bad\x00name"), RUN),
        (HOME, Path("/runs/bad\x00name")),
    ],
)
def test_paths_are_absolute_values_without_traversal_or_nul(home: Path, run: Path) -> None:
    with pytest.raises(ValueError, match="absolute without traversal or NUL"):
        build_env(GROK_SPEC, home, run)


@pytest.mark.parametrize("spec", [GROK_SPEC, CODEX_SPEC])
def test_each_result_is_a_fresh_dictionary(spec: ProviderSpec) -> None:
    first = build_env(spec, HOME, RUN)
    first["HOME"] = "/tampered"
    assert build_env(spec, HOME, RUN)["HOME"] == "/accounts/one"


def test_no_path_is_resolved_inspected_or_created(monkeypatch: pytest.MonkeyPatch) -> None:
    def forbidden(*_args: object, **_kwargs: object) -> object:
        pytest.fail("environment preflight must not touch account paths")

    for name in ("resolve", "stat", "lstat", "mkdir", "open"):
        monkeypatch.setattr(Path, name, forbidden)
    assert build_env(CODEX_SPEC, HOME, RUN)["CODEX_HOME"] == "/accounts/one/.codex"
