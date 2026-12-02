"""An additive model closure must preserve the installed groups and old wheels."""

from pathlib import Path

import pytest
from scripts import lock
from scripts.linux_gate import venv_build_commands

from tests.conftest import PROJECT_ROOT

OLD_HASH = "a" * 64
NEW_HASH = "b" * 64
LAB_KEY = "deps/locks/lab.lock"


def _baseline(tmp_path: Path) -> Path:
    path = tmp_path / "baseline.lock"
    path.write_text(
        "\n".join(lock.GLOBAL_OPTIONS) + f"\nexisting==1.0 --hash=sha256:{OLD_HASH}\n",
        encoding="utf-8",
    )
    return path


def _pins() -> dict[str, dict[str, str]]:
    return {
        "existing": {"version": "1.0", "sha256": OLD_HASH},
        "torch": {"version": "2.9.1+cpu", "sha256": NEW_HASH},
    }


@pytest.mark.parametrize("key", [lock.RUNTIME_KEY, lock.DEV_KEY, LAB_KEY])
def test_lab_closure_can_extend_only_the_three_owning_locks(tmp_path: Path, key: str) -> None:
    assert (
        lock._lab_extension_problems(
            key,
            _pins(),
            _baseline(tmp_path),
            lab_key=LAB_KEY,
            lab_names={"existing", "torch"},
            held={},
        )
        == []
    )


@pytest.mark.parametrize("key", ["deps/locks/core.lock", "deps/locks/shim.lock"])
def test_lab_extension_cannot_increase_another_process_environment(
    tmp_path: Path,
    key: str,
) -> None:
    errors = lock._lab_extension_problems(
        key,
        _pins(),
        _baseline(tmp_path),
        lab_key=LAB_KEY,
        lab_names={"existing", "torch"},
        held={},
    )
    assert any("outside the LAB closure" in error for error in errors)


@pytest.mark.parametrize("change", ["removed", "version", "wheel", "unrelated"])
def test_extension_preserves_existing_pins_and_bounds_the_new_closure(
    tmp_path: Path,
    change: str,
) -> None:
    pins = _pins()
    if change == "removed":
        del pins["existing"]
    elif change == "version":
        pins["existing"]["version"] = "2.0"
    elif change == "wheel":
        pins["existing"]["sha256"] = NEW_HASH
    else:
        pins["unrelated"] = {"version": "1.0", "sha256": NEW_HASH}
    assert lock._lab_extension_problems(
        lock.RUNTIME_KEY,
        pins,
        _baseline(tmp_path),
        lab_key=LAB_KEY,
        lab_names={"existing", "torch"},
        held={},
    )


def test_new_lab_member_reuses_the_wheel_already_held_by_another_process(tmp_path: Path) -> None:
    path = _baseline(tmp_path)
    held = {"torch": ("2.9.1+cpu", (OLD_HASH,))}
    pins = _pins()
    assert lock._lab_extension_problems(
        LAB_KEY,
        pins,
        path,
        lab_key=LAB_KEY,
        lab_names=set(pins),
        held=held,
    )
    pins["torch"]["sha256"] = OLD_HASH
    assert (
        lock._lab_extension_problems(
            LAB_KEY,
            pins,
            path,
            lab_key=LAB_KEY,
            lab_names=set(pins),
            held=held,
        )
        == []
    )


def test_resolver_and_both_installers_use_the_same_cpu_only_wheel_page(tmp_path: Path) -> None:
    command = lock.resolve_command(Path("python"), Path("requirements.in"), Path("report.json"))
    assert command[command.index("--find-links") + 1] == lock.LAB_CPU_WHEEL_LINKS
    installs = [row for row in venv_build_commands(tmp_path, tmp_path) if "install" in row]
    assert len(installs) == 2
    for row in installs:
        assert row[row.index("--find-links") + 1] == lock.LAB_CPU_WHEEL_LINKS
        assert "--isolated" in row
        assert "--require-hashes" in row
        assert "--no-deps" in row
    dockerfile = (PROJECT_ROOT / "scripts/linux-runner.Dockerfile").read_text(encoding="utf-8")
    assert dockerfile.count(f"--find-links {lock.LAB_CPU_WHEEL_LINKS}") == 2
