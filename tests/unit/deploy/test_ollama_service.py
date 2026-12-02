# Existing standalone IMAGE tests use namespace imports.
# ruff: noqa: INP001
"""Closed service declarations and original guards; no server/runtime acceptance."""

from __future__ import annotations

import os
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Mapping

import pytest
from deploy.router import supervisor as sup

SERVER = ("/data/bin/ollama/0.40.3/bin/ollama", "serve")
TRANSPORT = (
    "--core-frame-timeout-ms",
    "5000",
    "--attest-exchange-timeout-ms",
    "300000",
    "--cancel-timeout-ms",
    "30000",
    "--control-queue-size",
    "32",
    "--observation-max-age-ms",
    "300000",
)
# Explicit test workload, not operational defaults or native calibration.
LOCAL = (
    "--local-num-thread",
    "1",
    "--local-num-ctx",
    "4096",
    "--local-num-predict",
    "256",
    "--local-timeout-s",
    "60",
    "--local-max-response-bytes",
    "65536",
)


def _runner(provider: str, local: tuple[str, ...] = ()) -> sup.ServiceSpec:
    release = Path("/data/releases/test-current")
    return sup.ServiceSpec(
        "runner@" + provider,
        (
            str(release / "venv/bin/python"),
            "-I",
            "-B",
            "-m",
            "trader_harness.supervisor",
            "--provider",
            provider,
            *TRANSPORT,
            *local,
        ),
        release,
        (1110,),
    )


def test_server_uses_existing_identity_and_fixed_local_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("OLLAMA_HOST", "https://foreign.invalid")
    monkeypatch.setenv("OLLAMA_MODELS", "/foreign/models")
    monkeypatch.setenv("HTTPS_PROXY", "https://foreign.invalid")
    spec = sup.ServiceSpec("ollama", SERVER, Path("/"))
    assert spec.command() == (
        "/usr/bin/setpriv",
        "--reuid=1109",
        "--regid=1109",
        "--clear-groups",
        "--no-new-privs",
        "--bounding-set=-all",
        "--inh-caps=-all",
        "--ambient-caps=-all",
        "--",
        "/usr/bin/prlimit",
        "--core=0",
        "--nproc=512",
        "--",
        *SERVER,
    )
    assert spec.environment() == {
        "PATH": "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin",
        "LANG": "C.UTF-8",
        "TZ": "UTC",
        "PYTHONUTF8": "1",
        "HOME": "/data/ollama",
        "OLLAMA_HOST": "127.0.0.1:11434",
        "OLLAMA_MODELS": "/data/ollama/models",
        "OLLAMA_MAX_LOADED_MODELS": "3",
        "OLLAMA_KEEP_ALIVE": "-1",
        "OLLAMA_NUM_PARALLEL": "1",
        "OLLAMA_NO_CLOUD": "true",
        "OLLAMA_NOPRUNE": "true",
    }


@pytest.mark.parametrize(
    ("argv", "cwd", "groups", "nproc", "listener"),
    [
        ((SERVER[0], "--version"), Path("/"), (), 512, None),
        ((*SERVER, "--host", "0.0.0.0"), Path("/"), (), 512, None),  # noqa: S104 -- Refused declaration; nothing binds it.
        (("/foreign/ollama", "serve"), Path("/"), (), 512, None),
        (SERVER, Path("/data"), (), 512, None),
        (SERVER, Path("/"), (1110,), 512, None),
        (SERVER, Path("/"), (), 1024, None),
        (SERVER, Path("/"), (), 512, 3),
    ],
)
def test_server_declaration_rejects_changed_privileged_inputs(
    argv: tuple[str, ...], cwd: Path, groups: tuple[int, ...], nproc: int, listener: int | None
) -> None:
    with pytest.raises(sup.SupervisorError, match=r"^ollama service declaration refused$"):
        sup.ServiceSpec("ollama", argv, cwd, groups, nproc, listener)


def test_local_arguments_are_only_an_ollama_declaration() -> None:
    assert sup._brain_runner_shape(_runner("ollama", LOCAL))
    assert not sup._brain_runner_shape(_runner("claude_cli", LOCAL))
    # Old transport declarations retain their meaning; startup independently holds
    # an Ollama provider when any required local setting or actual producer is absent.
    assert sup._brain_runner_shape(_runner("claude_cli"))
    assert sup._brain_runner_shape(_runner("ollama"))


@pytest.mark.parametrize(
    ("index", "value"),
    [
        (1, "0"),
        (1, "17"),
        (3, "0"),
        (3, "131073"),
        (5, "0"),
        (5, "32769"),
        (7, "59"),
        (7, "901"),
        (9, "0"),
        (9, "4194305"),
        (1, "01"),
        (1, "true"),
    ],
)
def test_local_declaration_preserves_engineering_bounds(index: int, value: str) -> None:
    values = list(LOCAL)
    values[index] = value
    assert not sup._brain_runner_shape(_runner("ollama", tuple(values)))


def test_local_declaration_rejects_extra_missing_and_reordered_fields() -> None:
    assert not sup._brain_runner_shape(_runner("ollama", LOCAL[:-2]))
    assert not sup._brain_runner_shape(_runner("ollama", (*LOCAL, "--extra", "1")))
    assert not sup._brain_runner_shape(_runner("ollama", (*LOCAL[2:4], *LOCAL[:2], *LOCAL[4:])))
    spec = _runner("ollama", LOCAL)
    assert not sup._brain_runner_shape(replace(spec, argv=(*spec.argv, "--provider", "claude_cli")))


def test_server_requires_the_original_installation_lease() -> None:
    owner = sup.Supervisor.__new__(sup.Supervisor)
    owner._installation_owner = None
    owner._installation_lease = None
    with pytest.raises(
        sup.InstallationPendingError, match=r"^fresh installation observation required$"
    ):
        owner._require_installation("ollama", 0)


def test_server_is_an_original_helper_generation_consumer() -> None:
    owner = sup.Supervisor.__new__(sup.Supervisor)
    server = sup.Runtime(sup.ServiceSpec("ollama", SERVER, Path("/")))
    runner = sup.Runtime(_runner("ollama", LOCAL))
    ssh = sup.Runtime(sup.ServiceSpec("sshd", ("/usr/sbin/sshd", "-D", "-e"), Path("/")))
    owner.services = {row.spec.name: row for row in (ssh, server, runner)}
    assert owner._helper_consumers() == [server, runner]


@pytest.mark.parametrize(("name", "tracked"), [("ollama", True), ("sshd", False)])
def test_original_start_requests_retained_pidfd_only_for_new_server(
    monkeypatch: pytest.MonkeyPatch, name: str, tracked: bool
) -> None:
    owner = sup.Supervisor.__new__(sup.Supervisor)
    spec = (
        sup.ServiceSpec("ollama", SERVER, Path("/"))
        if name == "ollama"
        else sup.ServiceSpec("sshd", ("/usr/sbin/sshd", "-D", "-e"), Path("/"))
    )
    row = sup.Runtime(spec)
    owner.services = {name: row}
    owner.helper_timeout_ns = None
    owner._maintenance = False
    owner._source_migration = None
    gates: set[str] = set()
    observed: list[bool] = []

    class BeforeExecError(RuntimeError):
        pass

    def helper_gate(_self: sup.Supervisor, provider: str, _now: int) -> None:
        assert provider == name
        gates.add("helper")

    def installation_gate(_self: sup.Supervisor, provider: str, _now: int) -> None:
        assert provider == name
        gates.add("installation")

    def spawn(
        argv: tuple[str, ...],
        cwd: Path,
        env: Mapping[str, str],
        incoming: int | None,
        *,
        track_pidfd: bool = False,
    ) -> sup.Child:
        assert argv == spec.command()
        assert cwd == Path("/")
        assert env == spec.environment()
        assert incoming is None
        observed.append(track_pidfd)
        raise BeforeExecError("source control stops before process creation")

    monkeypatch.setattr(os, "geteuid", lambda: 0)
    monkeypatch.setattr(sup.Supervisor, "_require_helper_generation", helper_gate)
    monkeypatch.setattr(sup.Supervisor, "_require_installation", installation_gate)
    monkeypatch.setattr(sup, "_fork_exec", spawn)
    with pytest.raises(BeforeExecError, match="source control stops before process creation"):
        owner.start(row, 0)
    assert gates == {"helper", "installation"}
    assert observed == [tracked]
    assert row.child is None
