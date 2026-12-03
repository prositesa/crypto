# Standalone deploy tests retain the accepted namespace convention.
# ruff: noqa: INP001
"""Core/Portal release activate/rollback creating /data/releases/current (P6R-08).

Actual temporary artifact IO with the declared synthetic command/fact/broker ports of
test_release_tool. No interpreter, selfcheck, supervisor or service runs here, so these are
artifact-transaction facts, never native activation or runtime acceptance.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from deploy.router import release_manifest as rm
from deploy.router import supervisor_image as image
from deploy.router import trader_release as release
from scripts.deploy import build_bundle as build
from tests.unit.deploy.test_bundle import EPOCH, PYPROJECT, SOURCE, TARGET, bundle, wheel
from tests.unit.deploy.test_release_tool import UnitBroker, UnitCommands, UnitFacts

if TYPE_CHECKING:
    from collections.abc import Iterator

ROOT = Path(__file__).resolve().parents[3]
FIRST = "0.0.0.dev0"
SECOND = "0.0.0.dev1"
MEASURED = (1, 1, 1, 1, 1)  # Synthetic DATA standing for the five measured P6S-21 values.


def versioned_bundle(version: str) -> bytes:
    """test_bundle.inputs with another release version; the same closed synthetic wheels."""
    name = "trader_desktop-" + version + "-py3-none-any.whl"
    pyproject = PYPROJECT.replace(
        b'version = "0.0.0.dev0"', b'version = "' + version.encode() + b'"'
    )
    files = {"pyproject.toml": pyproject, "src/trader/example.py": SOURCE}
    project = wheel(name, payload={"trader/example.py": SOURCE}, project=True)
    dependencies = {
        dependency + "-1.0-py3-none-any.whl": wheel(dependency + "-1.0-py3-none-any.whl")
        for dependency in ("dep_a", "dep_b")
    }
    lines = ["--only-binary=:all:", "--require-hashes"]
    for dependency, content in dependencies.items():
        lines.append(
            dependency.split("-")[0].replace("_", "-") + "==1.0 --hash=sha256:" + rm.digest(content)
        )
    lock = ("\n".join(lines) + "\n").encode()
    files[rm.LOCK_NAME] = lock
    snapshot = build.snapshot_of(files, "a" * 40, dirty=False)
    spec = rm.ReleaseSpec(
        "trader-desktop",
        version,
        snapshot.identity,
        EPOCH,
        TARGET,
        "0.2.0",
        (rm.SchemaRange("core.db", 0, 2), rm.SchemaRange("market.db", 0, 3)),
    )
    return build.pack_bundle(spec, snapshot, (name, project), lock, dependencies)


@pytest.fixture
def releases(tmp_path: Path) -> Iterator[release.Directory]:
    path = tmp_path / "releases"
    path.mkdir(mode=0o750)
    directory = release.Directory(path, os.getuid(), os.getgid())
    try:
        yield directory
    finally:
        directory.close()


@pytest.fixture
def measured(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(release, "activation_timing", lambda: MEASURED)


def receiver(root: release.Directory, facts: UnitFacts | None = None) -> release.Receiver:
    return release.Receiver(
        root, UnitCommands(), UnitFacts() if facts is None else facts, UnitBroker()
    )


def installed(root: release.Directory, data: bytes) -> str:
    result = receiver(root).install(data)
    assert result["state"] == "INSTALLED"
    return str(result["version"])


def link(root: release.Directory, name: str) -> str | None:
    path = root.path / name
    if not path.is_symlink():
        assert not path.exists()
        return None
    assert path.lstat().st_uid == root.owner  # The supervisor requires a deploy-owned link.
    return str(path.readlink())


# --- the P6S-21 hold --------------------------------------------------------------------------


def test_the_repository_timing_values_are_read_as_data_and_are_still_unmeasured() -> None:
    for name, keys in release.ACTIVATION_TIMING_SOURCES:
        source = (ROOT / "deploy/router" / name).read_bytes()
        assert release.timing_values(source, keys) == (None,) * len(keys)


@pytest.mark.parametrize(
    "source",
    [
        b"A = 5\n",
        b"A: int = 0\n",
        b"A = -3\n",
        b"A = True\n",
        b"A = 2.5\n",
        b"A = 5 + 5\n",
        b"A = None\nA = 5\n",
        b"A: int\n",
        b"B = 5\n",
        b"A = (\n",
    ],
)
def test_a_guessed_computed_duplicate_or_missing_value_is_refused(source: bytes) -> None:
    names = ("A",) if source != b"A = 5\n" else ("A", "B")
    with pytest.raises(release.ReleaseError, match="TIMING_SOURCE_REFUSED"):
        release.timing_values(source, names)


def test_literal_measured_values_and_none_are_accepted_exactly() -> None:
    source = b"A: Final[int | None] = 4000\nB = None\nC = 1\n"
    assert release.timing_values(source, ("A", "B", "C")) == (4000, None, 1)


def test_activation_timing_is_none_while_any_value_is_none(monkeypatch: pytest.MonkeyPatch) -> None:
    sources = {
        "sbox_release.py": b"START_CHECK_MS = 10\nBUILD_JOB_MS = 20\nEXPORT_JOB_MS = 30\n"
        b"RETIRE_JOB_MS = 40\n",
        "sbox_tls_control.py": b"TLS_INIT_MS = None\n",
    }
    monkeypatch.setattr(release, "_timing_source", lambda path: sources[path.name])
    assert release.activation_timing() is None
    sources["sbox_tls_control.py"] = b"TLS_INIT_MS = 50\n"
    assert release.activation_timing() == (10, 20, 30, 40, 50)


def test_activation_and_rollback_hold_without_measured_values(
    releases: release.Directory, monkeypatch: pytest.MonkeyPatch
) -> None:
    version = installed(releases, bundle())
    monkeypatch.setattr(release, "activation_timing", lambda: None)
    result = receiver(releases).activate(version)
    assert (result["state"], result["reason"]) == ("HOLD", "ACTIVATION_TIMING_UNQUALIFIED")
    assert receiver(releases).rollback()["reason"] == "ACTIVATION_TIMING_UNQUALIFIED"
    assert link(releases, release.CURRENT) is None
    assert link(releases, release.PREVIOUS) is None


# --- activation ---------------------------------------------------------------------------------


@pytest.mark.usefixtures("measured")
def test_activation_creates_current_atomically_after_the_install_checks(
    releases: release.Directory,
) -> None:
    version = installed(releases, bundle())
    result = receiver(releases).activate(version)
    assert result == {
        "state": "ACTIVATED",
        "reason": "VERIFIED",
        "version": version,
        "previous": None,
        "runtime": "UNKNOWN",
        "selection": "NEXT_SUPERVISOR_START",
    }
    assert link(releases, release.CURRENT) == version
    assert link(releases, release.PREVIOUS) is None
    assert not any(name.startswith(".current-") for name in releases.names())
    again = receiver(releases).activate(version)
    assert (again["state"], again["reason"]) == ("ACTIVE", "ALREADY_ACTIVE")
    # The listing still parses every record beside the deploy-owned links.
    rows = receiver(releases).listing()["releases"]
    assert isinstance(rows, list)
    assert [row["version"] for row in rows] == [version]


@pytest.mark.usefixtures("measured")
def test_a_staged_or_unknown_version_is_never_activated(releases: release.Directory) -> None:
    staged = release.Receiver(releases, UnitCommands(), None, None).install(bundle())
    assert staged["state"] == "STAGED"
    for version in (FIRST, "9.9.9"):
        result = receiver(releases).activate(version)
        assert (result["state"], result["reason"]) == ("REFUSED", "NOT_INSTALLED")
    assert link(releases, release.CURRENT) is None


@pytest.mark.usefixtures("measured")
@pytest.mark.parametrize(
    ("facts", "state", "reason"),
    [
        (None, "HOLD", "FACTS_UNKNOWN"),
        (UnitFacts(live_authorized=True), "HOLD", "LIVE_HELD"),
        (UnitFacts(schemas=(("core.db", 3), ("market.db", 0))), "REFUSED", "COMPATIBILITY_REFUSED"),
        (UnitFacts(image="0.1.0"), "REFUSED", "COMPATIBILITY_REFUSED"),
    ],
)
def test_unknown_facts_live_or_incompatibility_never_flip_current(
    releases: release.Directory, facts: UnitFacts | None, state: str, reason: str
) -> None:
    version = installed(releases, bundle())
    port = release.Receiver(releases, UnitCommands(), facts, UnitBroker())
    result = port.activate(version)
    assert (result["state"], result["reason"]) == (state, reason)
    assert link(releases, release.CURRENT) is None


@pytest.mark.usefixtures("measured")
@pytest.mark.parametrize(
    ("damage", "reason"),
    [
        ("bundle", "STAGED_BUNDLE_CHANGED"),
        ("artifact", "STAGED_ARTIFACT_CHANGED"),
        ("interpreter", "CANDIDATE_INTERPRETER_CHANGED"),
    ],
)
def test_changed_installed_bytes_refuse_activation(
    releases: release.Directory, damage: str, reason: str
) -> None:
    version = installed(releases, bundle())
    final = releases.path / version
    target = {
        "bundle": final / "bundle.tar",
        "artifact": final / "packages" / rm.LOCK_NAME,
        "interpreter": final / "venv/bin/python",
    }[damage]
    original = target.read_bytes()
    # A same-size substitution: no size bound can refuse it, only the re-run hash check.
    changed = original[:-1] + bytes([original[-1] ^ 0x01])
    assert len(changed) == len(original)
    target.chmod(0o640)
    target.write_bytes(changed)
    with pytest.raises(release.ReleaseError) as refused:
        receiver(releases).activate(version)
    assert refused.value.args == (reason,)
    assert link(releases, release.CURRENT) is None


@pytest.mark.usefixtures("measured")
def test_a_foreign_current_entry_is_refused_not_replaced(releases: release.Directory) -> None:
    version = installed(releases, bundle())
    (releases.path / release.CURRENT).mkdir(mode=0o750)
    with pytest.raises(release.ReleaseError, match="ACTIVE_LINK_REFUSED"):
        receiver(releases).activate(version)
    assert (releases.path / release.CURRENT).is_dir()


# --- rollback -----------------------------------------------------------------------------------


@pytest.mark.usefixtures("measured")
def test_rollback_without_previous_is_refused(releases: release.Directory) -> None:
    version = installed(releases, bundle())
    assert receiver(releases).activate(version)["state"] == "ACTIVATED"
    assert receiver(releases).rollback() == {"state": "REFUSED", "reason": "NO_PREVIOUS"}
    assert link(releases, release.CURRENT) == version


@pytest.mark.usefixtures("measured")
def test_second_activation_keeps_previous_and_rollback_flips_back(
    releases: release.Directory,
) -> None:
    first = installed(releases, bundle())
    second = installed(releases, versioned_bundle(SECOND))
    assert (first, second) == (FIRST, SECOND)
    assert receiver(releases).activate(first)["state"] == "ACTIVATED"
    result = receiver(releases).activate(second)
    assert (result["state"], result["previous"]) == ("ACTIVATED", first)
    assert (link(releases, release.CURRENT), link(releases, release.PREVIOUS)) == (second, first)
    back = receiver(releases).rollback()
    assert (back["state"], back["reason"], back["version"]) == ("ACTIVATED", "ROLLED_BACK", first)
    assert (link(releases, release.CURRENT), link(releases, release.PREVIOUS)) == (first, second)


@pytest.mark.usefixtures("measured")
def test_rollback_is_refused_when_the_previous_release_excludes_the_observed_schema(
    releases: release.Directory,
) -> None:
    first = installed(releases, bundle())
    second = installed(releases, versioned_bundle(SECOND))
    assert receiver(releases).activate(first)["state"] == "ACTIVATED"
    assert receiver(releases).activate(second)["state"] == "ACTIVATED"
    newer = UnitFacts(schemas=(("core.db", 3), ("market.db", 0)))
    result = release.Receiver(releases, UnitCommands(), newer, UnitBroker()).rollback()
    assert (result["state"], result["reason"]) == ("REFUSED", "COMPATIBILITY_REFUSED")
    assert (link(releases, release.CURRENT), link(releases, release.PREVIOUS)) == (second, first)


# --- the ForceCommand ---------------------------------------------------------------------------


@pytest.mark.parametrize("text", ["activate 1.0.0", "rollback"])
def test_cli_activation_holds_before_any_port_while_unmeasured(
    releases: release.Directory,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    text: str,
) -> None:
    def forbidden(*_args: object) -> None:
        raise AssertionError("an unmeasured activation consumes no Root port")

    monkeypatch.setenv("SSH_ORIGINAL_COMMAND", text)
    monkeypatch.setattr(release, "native_root", lambda: releases)
    monkeypatch.setattr(release, "activation_timing", lambda: None)
    monkeypatch.setattr(release, "NativeReleasePorts", forbidden)
    assert release.main() == 78
    assert json.loads(capsys.readouterr().out) == {
        "state": "HOLD",
        "reason": "ACTIVATION_TIMING_UNQUALIFIED",
    }


@pytest.mark.parametrize("text", ["logs", "backup", "pair", "prune --keep 3"])
def test_cli_other_runtime_verbs_stay_hold(
    releases: release.Directory,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    text: str,
) -> None:
    monkeypatch.setenv("SSH_ORIGINAL_COMMAND", text)
    monkeypatch.setattr(release, "native_root", lambda: releases)
    assert release.main() == 78
    assert json.loads(capsys.readouterr().out) == {
        "state": "HOLD",
        "reason": "NATIVE_RUNTIME_VERB_UNAVAILABLE",
    }


def test_the_supervisor_selects_the_same_link_name_and_owner() -> None:
    assert image.CURRENT == release.CURRENT
    assert image.RELEASES == release.RELEASES
    assert image.DEPLOY_UID == release.DEPLOY_UID
