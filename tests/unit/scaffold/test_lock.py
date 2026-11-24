"""Hash-pinned, wheels-only, multi-architecture Linux lock files (SECURITY.md section 11,
runtime.md RT-D13, VP-08; the Linux re-lock of task L1, 2026-10-15)."""

import json
import platform
import re
import subprocess
import tomllib
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from scripts import lock as lock_module
from scripts.lock import (
    ANY_ARCH,
    ARCHES,
    DEV_LOCK,
    DROPPED_ON_LINUX,
    GLOBAL_OPTIONS,
    GROUP_LOCK_DIR,
    HEADER_LINES,
    MANIFEST,
    RUNTIME_LOCK,
    WINDOWS_ONLY_NAMES,
    Layout,
    LockedPackage,
    LockError,
    Pin,
    PinChangeRequest,
    Wheel,
    all_lock_files,
    canonical,
    check_linux_wheels,
    check_manifest,
    check_pyproject,
    expected_set_problems,
    merge,
    parse_cutoff,
    parse_lock,
    platform_problems,
    render_lock,
    requirements_of,
    resolve_arch,
    resolve_command,
    verify,
    wheel_arch,
    wheel_problems,
    young_wheels,
)
from scripts.lock import main as lock_main

from tests.conftest import PROJECT_ROOT

HASH_A = "a" * 64
HASH_B = "b" * 64
OPTIONS = "\n".join(GLOBAL_OPTIONS)
# The pins of DEPLOYMENT_DESKTOP.md section 2, as the document spells them -> lock name.
DOCUMENTED_PINS = {
    r"Pydantic": ("pydantic", "2.13.5"),
    r"SQLAlchemy Core": ("sqlalchemy", "2.1.3"),
    r"FastAPI": ("fastapi", "0.142.2"),
    r"`uvicorn`": ("uvicorn", "0.54.0"),
    r"`websockets`": ("websockets", "17.2"),
    r"`httpx2`": ("httpx2", "2.13.1"),
    r"`mcp`": ("mcp", "2.3.0"),
    r"`cryptography`": ("cryptography", "50.0.2"),
    # Row "Step 1b additions" of the same table (the pins that the table did not hold before).
    r"`alembic`": ("alembic", "1.20.0"),
    r"`numpy`": ("numpy", "2.5.3"),
    r"`pytest`": ("pytest", "9.1.1"),
    r"`hypothesis`": ("hypothesis", "6.168.5"),
    r"`coverage`": ("coverage", "7.16.2"),
    r"`pytest-cov`": ("pytest-cov", "7.1.0"),
    r"`mypy`": ("mypy", "2.4.0"),
    r"`ruff`": ("ruff", "0.16.10"),
    r"`import-linter`": ("import-linter", "2.15"),
    r"`setuptools`": ("setuptools", "84.0.0"),
}
STARLETTE_FLOOR = (0, 48, 0)
# The Linux targets of the manifest (L1): the pinned python:3.14-slim-trixie of both containers.
TARGET_PYTHON = "3.14.8"
TARGET_PIP = "26.2.1"
TARGET_GLIBC = "2.41"


def _lock_text(*requirements: str, options: str = OPTIONS) -> str:
    return options + "\n\n" + "\n".join(requirements) + "\n"


def _pin(name: str = "demo", version: str = "1.0", *hashes: str) -> str:
    chosen = hashes or (HASH_A,)
    return f"{name}=={version} " + " ".join(f"--hash=sha256:{h}" for h in chosen)


def test_parse_accepts_a_minimal_valid_lock() -> None:
    parsed = parse_lock(_lock_text(_pin("Demo_Pkg", "1.0", HASH_A, HASH_B)))
    assert parsed == {"demo-pkg": ("1.0", (HASH_A, HASH_B))}


def test_parse_accepts_continuation_lines_and_comments() -> None:
    text = (
        OPTIONS + "\n# a comment\n"
        f"demo==1.0 \\\n    --hash=sha256:{HASH_A} \\\n    --hash=sha256:{HASH_B}\n"
    )
    assert parse_lock(text) == {"demo": ("1.0", (HASH_A, HASH_B))}


@pytest.mark.parametrize(
    ("label", "text"),
    [
        ("range instead of exact pin", _lock_text(f"demo>=1.0 --hash=sha256:{HASH_A}")),
        ("compatible release", _lock_text(f"demo~=1.0 --hash=sha256:{HASH_A}")),
        ("no hash", _lock_text("demo==1.0")),
        ("short hash", _lock_text("demo==1.0 --hash=sha256:abc")),
        ("md5 instead of sha256", _lock_text(f"demo==1.0 --hash=md5:{'a' * 32}")),
        ("uppercase hex", _lock_text(f"demo==1.0 --hash=sha256:{'A' * 64}")),
        ("direct url", _lock_text(f"demo @ https://x.invalid/demo.whl --hash=sha256:{HASH_A}")),
        ("editable", _lock_text("-e ./demo")),
        ("duplicate", _lock_text(_pin("demo"), _pin("Demo"))),
        (
            "extra index",
            _lock_text(_pin(), options=OPTIONS + "\n--extra-index-url https://x.invalid"),
        ),
        ("missing require-hashes", _lock_text(_pin(), options="--only-binary=:all:")),
        ("missing only-binary", _lock_text(_pin(), options="--require-hashes")),
        ("no-binary", _lock_text(_pin(), options=OPTIONS + "\n--no-binary=:all:")),
        ("empty", OPTIONS + "\n"),
        ("dangling continuation", OPTIONS + "\ndemo==1.0 \\\n"),
    ],
)
def test_parse_rejects_anything_that_is_not_a_wheel_only_hash_pin(label: str, text: str) -> None:
    with pytest.raises(LockError):
        parse_lock(text)
    assert label


def test_repository_lock_files_verify() -> None:
    assert verify() == []


def test_every_lock_file_exists_and_sets_the_global_options() -> None:
    files = [RUNTIME_LOCK, DEV_LOCK, *sorted(GROUP_LOCK_DIR.glob("*.lock"))]
    assert len(files) >= 3
    for path in files:
        lines = set(path.read_text(encoding="utf-8").splitlines())
        assert set(GLOBAL_OPTIONS) <= lines, path.name


def test_manifest_lists_only_wheels() -> None:
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    wheels = [
        wheel["wheel"]
        for rows in manifest["locks"].values()
        for row in rows
        for wheel in row["wheels"]
    ]
    assert wheels
    assert all(wheel.endswith(".whl") for wheel in wheels)
    assert manifest["installer"] == "pip"


def _direct_requirements() -> list[str]:
    with (PROJECT_ROOT / "pyproject.toml").open("rb") as handle:
        project = tomllib.load(handle)["project"]
    return [
        *project["dependencies"],
        *(req for group in project["optional-dependencies"].values() for req in group),
    ]


def _lock_versions(*paths: Path) -> dict[str, str]:
    versions: dict[str, str] = {}
    for path in paths:
        text = path.read_text(encoding="utf-8")
        versions |= {name: version for name, (version, _) in parse_lock(text).items()}
    return versions


def test_every_exact_pin_of_pyproject_is_the_locked_version() -> None:
    locked = _lock_versions(DEV_LOCK)
    for requirement in _direct_requirements():
        match = re.fullmatch(r"([A-Za-z0-9._-]+)==(\S+)", requirement)
        if match is None:
            continue
        assert locked.get(canonical(match[1])) == match[2], requirement


def test_starlette_floor_of_the_deployment_document_holds() -> None:
    version = _lock_versions(RUNTIME_LOCK)["starlette"]
    assert tuple(int(part) for part in version.split(".")[:3]) >= STARLETTE_FLOOR


def test_locked_versions_equal_the_pins_of_deployment_desktop_section_2() -> None:
    document = (PROJECT_ROOT / "docs" / "DEPLOYMENT_DESKTOP.md").read_text(encoding="utf-8")
    locked = _lock_versions(DEV_LOCK)
    for label, (name, version) in DOCUMENTED_PINS.items():
        assert re.search(rf"{label}\s+(?:Core\s+)?{re.escape(version)}", document), (
            f"{label} {version} not found in DEPLOYMENT_DESKTOP.md"
        )
        assert locked[name] == version


def test_development_tools_are_not_in_the_runtime_lock() -> None:
    runtime = _lock_versions(RUNTIME_LOCK)
    dev = _lock_versions(DEV_LOCK)
    tools = {"pytest", "hypothesis", "mypy", "ruff", "import-linter", "coverage", "pytest-cov"}
    assert tools.isdisjoint(runtime)
    assert tools <= set(dev)
    assert runtime.items() <= dev.items()


def test_group_locks_are_subsets_of_the_runtime_lock() -> None:
    runtime = _lock_versions(RUNTIME_LOCK)
    for path in sorted(GROUP_LOCK_DIR.glob("*.lock")):
        assert _lock_versions(path).items() <= runtime.items(), path.name


def test_shim_environment_stays_small() -> None:
    """AR-R-01 / RT-D13: the shim imports no database, dashboard or lab dependency."""
    shim = set(_lock_versions(GROUP_LOCK_DIR / "shim.lock"))
    assert {"mcp", "pydantic"} <= shim
    assert shim.isdisjoint({"sqlalchemy", "alembic", "numpy", "fastapi", "websockets"})


def test_lab_environment_has_numpy_and_no_database_driver() -> None:
    lab = set(_lock_versions(GROUP_LOCK_DIR / "lab.lock"))
    assert "numpy" in lab
    assert lab.isdisjoint({"sqlalchemy", "alembic", "httpx2", "websockets"})


# --- exact pins in pyproject.toml itself (review findings F11 and SWSC-06) -----------------------
# The lock files are generated from pyproject.toml. A range there lets a regeneration move a
# package without any edit, and a loose build backend is fetched without a hash.
def _pyproject_text(
    *,
    backend: tuple[str, ...] = ("setuptools==84.0.0",),
    base: tuple[str, ...] = ("pydantic==2.14.0",),
    dash: tuple[str, ...] = ("fastapi==0.143.0", "starlette==1.7.0"),
    dev: tuple[str, ...] = ("pytest==9.1.1", "setuptools==84.0.0"),
) -> str:
    """A small pyproject.toml. A JSON array of strings is also a TOML array of strings."""
    return "\n".join(
        [
            "[build-system]",
            f"requires = {json.dumps(list(backend))}",
            'build-backend = "setuptools.build_meta"',
            "",
            "[project]",
            'name = "demo"',
            'version = "0"',
            f"dependencies = {json.dumps(list(base))}",
            "",
            "[project.optional-dependencies]",
            f"dash = {json.dumps(list(dash))}",
            f"dev = {json.dumps(list(dev))}",
            "",
        ]
    )


def _problems_of_pyproject(tmp_path: Path, text: str) -> list[str]:
    path = tmp_path / "pyproject.toml"
    path.write_text(text, encoding="utf-8")
    return check_pyproject(path)


def test_a_pyproject_of_exact_pins_is_accepted(tmp_path: Path) -> None:
    assert _problems_of_pyproject(tmp_path, _pyproject_text()) == []


@pytest.mark.parametrize(
    ("label", "changes", "needle"),
    [
        ("range in the base set", {"base": ("pydantic>=2.14.0",)}, "pydantic>=2.14.0"),
        ("range in a group", {"dash": ("fastapi>=0.143.0", "starlette==1.7.0")}, "fastapi>="),
        ("the starlette floor", {"dash": ("fastapi==0.143.0", "starlette>=0.48.0")}, "starlette>="),
        ("compatible release", {"dev": ("pytest~=9.1", "setuptools==84.0.0")}, "pytest~="),
        ("upper bound only", {"dev": ("pytest<10", "setuptools==84.0.0")}, "pytest<10"),
        ("an extra", {"base": ("pydantic[email]==2.14.0",)}, "pydantic[email]"),
        ("a marker", {"dev": ("pytest==9.1.1; os_name == 'nt'", "setuptools==84.0.0")}, "os_name"),
        ("a direct url", {"base": ("pkg @ https://x.invalid/pkg.whl",)}, "https://x.invalid"),
        ("no version at all", {"base": ("pydantic",)}, "'pydantic'"),
        ("spaces around ==", {"base": ("pydantic == 2.14.0",)}, "pydantic == 2.14.0"),
        ("build backend range", {"backend": ("setuptools>=84",)}, "setuptools>=84"),
        (
            "build backend differs from the dev pin",
            {"backend": ("setuptools==83.0.0",)},
            "not the same pin",
        ),
        ("no build backend", {"backend": ()}, "build backend would be unpinned"),
    ],
)
def test_a_pyproject_with_a_loose_requirement_is_refused(
    tmp_path: Path, label: str, changes: dict[str, tuple[str, ...]], needle: str
) -> None:
    problems = _problems_of_pyproject(tmp_path, _pyproject_text(**changes))
    assert any(needle in problem for problem in problems), (label, problems)


def test_an_unreadable_pyproject_is_a_problem_not_a_crash(tmp_path: Path) -> None:
    assert check_pyproject(tmp_path / "missing.toml")
    assert _problems_of_pyproject(tmp_path, "this is [not toml")


def test_every_requirement_of_the_repository_pyproject_is_an_exact_pin() -> None:
    assert check_pyproject(PROJECT_ROOT / "pyproject.toml") == []
    found = requirements_of(PROJECT_ROOT / "pyproject.toml")
    assert any(where == "[build-system] requires" for where, _ in found)
    assert len(found) >= len(_direct_requirements())


def test_starlette_is_pinned_exactly_to_the_locked_version() -> None:
    """F11: the documented floor stays met, and a regeneration cannot move the package."""
    locked = _lock_versions(RUNTIME_LOCK)["starlette"]
    assert f"starlette=={locked}" in _direct_requirements()
    assert not any(
        req.startswith("starlette") and "==" not in req for req in _direct_requirements()
    )


# --- the manifest equals the lock files (review finding SWSC-06, mutation L2) ---------------------
TARGETS = {
    arch: {"image": f"sha256:{arch}", "python": TARGET_PYTHON, "pip": TARGET_PIP, "glibc": "2.41"}
    for arch in ARCHES
}


def _manifest_case(
    tmp_path: Path, *, version: str = "1.0", name: str = "demo", **wheel: str
) -> tuple[Path, dict[str, Path]]:
    """One lock file with one pin ``demo==1.0`` and a manifest whose row can be altered."""
    lock = tmp_path / "demo.lock"
    lock.write_text(_lock_text(_pin("demo", "1.0", HASH_A)), encoding="utf-8")
    entry = {"wheel": "demo-1.0-py3-none-any.whl", "sha256": HASH_A, "arch": ANY_ARCH, **wheel}
    manifest_row = {"name": name, "version": version, "wheels": [entry]}
    manifest = tmp_path / "lock-manifest.json"
    document = {"targets": TARGETS, "locks": {"demo.lock": [manifest_row]}}
    manifest.write_text(json.dumps(document), encoding="utf-8")
    return manifest, {"demo.lock": lock}


def test_a_manifest_that_matches_its_lock_file_is_accepted(tmp_path: Path) -> None:
    manifest, locks = _manifest_case(tmp_path)
    assert check_manifest(manifest, locks) == []


@pytest.mark.parametrize(
    ("label", "changes"),
    [
        ("wrong sha256", {"sha256": HASH_B}),
        ("wrong version", {"version": "1.1", "wheel": "demo-1.1-py3-none-any.whl"}),
        ("another package's name", {"name": "other"}),
        ("wheel of another package", {"wheel": "other-1.0-py3-none-any.whl"}),
        ("wheel of another version", {"wheel": "demo-2.0-py3-none-any.whl"}),
        ("not a wheel", {"wheel": "demo-1.0.tar.gz"}),
        ("a sha256 that is not hex", {"sha256": "z" * 64}),
        ("a pure wheel labelled for one arch", {"arch": "x86_64"}),
        ("a Windows wheel", {"wheel": "demo-1.0-cp314-cp314-win_amd64.whl", "arch": "x86_64"}),
        (
            "one arch only",
            {"wheel": "demo-1.0-cp314-cp314-manylinux_2_17_x86_64.whl", "arch": "x86_64"},
        ),
    ],
)
def test_a_manifest_that_disagrees_with_its_lock_file_is_refused(
    tmp_path: Path, label: str, changes: dict[str, str]
) -> None:
    manifest, locks = _manifest_case(tmp_path, **changes)
    assert check_manifest(manifest, locks), label


@pytest.mark.parametrize(
    "targets",
    [
        None,
        {"x86_64": TARGETS["x86_64"]},
        {**TARGETS, "armv7l": TARGETS["x86_64"]},
        {**TARGETS, "aarch64": {**TARGETS["aarch64"], "glibc": "2.42"}},
        {**TARGETS, "aarch64": {**TARGETS["aarch64"], "image": ""}},
    ],
)
def test_the_manifest_must_name_exactly_both_targets(tmp_path: Path, targets: object) -> None:
    manifest, locks = _manifest_case(tmp_path)
    document = json.loads(manifest.read_text(encoding="utf-8"))
    document["targets"] = targets
    manifest.write_text(json.dumps(document), encoding="utf-8")
    assert any("targets" in problem for problem in check_manifest(manifest, locks))


def test_a_lock_hash_without_a_manifest_wheel_is_refused(tmp_path: Path) -> None:
    """The hashes of a pin and the wheels of its manifest row are compared as SETS."""
    manifest, locks = _manifest_case(tmp_path)
    locks["demo.lock"].write_text(_lock_text(_pin("demo", "1.0", HASH_A, HASH_B)), encoding="utf-8")
    assert any("sha256 set" in problem for problem in check_manifest(manifest, locks))


def test_two_hashes_match_two_wheels_in_any_order(tmp_path: Path) -> None:
    lock = tmp_path / "demo.lock"
    lock.write_text(_lock_text(_pin("demo", "1.0", HASH_B, HASH_A)), encoding="utf-8")
    wheels = [
        {"wheel": "demo-1.0-cp314-cp314-manylinux_2_17_x86_64.whl", "sha256": HASH_A,
         "arch": "x86_64"},
        {"wheel": "demo-1.0-cp314-cp314-manylinux_2_17_aarch64.whl", "sha256": HASH_B,
         "arch": "aarch64"},
    ]  # fmt: skip
    manifest = tmp_path / "lock-manifest.json"
    document = {"targets": TARGETS, "locks": {"demo.lock": [
        {"name": "demo", "version": "1.0", "wheels": wheels}]}}  # fmt: skip
    manifest.write_text(json.dumps(document), encoding="utf-8")
    assert check_manifest(manifest, {"demo.lock": lock}) == []


def test_a_manifest_row_without_a_pin_and_a_pin_without_a_row_are_refused(tmp_path: Path) -> None:
    manifest, locks = _manifest_case(tmp_path)
    locks["demo.lock"].write_text(_lock_text(_pin("other", "1.0")), encoding="utf-8")
    problems = check_manifest(manifest, locks)
    assert any("demo is only in the manifest" in problem for problem in problems)
    assert any("other is only in the lock file" in problem for problem in problems)


def test_a_manifest_and_a_lock_file_set_that_differ_are_refused(tmp_path: Path) -> None:
    manifest, locks = _manifest_case(tmp_path)
    extra = tmp_path / "extra.lock"
    extra.write_text(_lock_text(_pin()), encoding="utf-8")
    assert any(
        "no entry for this lock file" in p
        for p in check_manifest(manifest, {**locks, "extra.lock": extra})
    )
    assert any("does not exist" in p for p in check_manifest(manifest, {}))


@pytest.mark.parametrize(
    "text", ["not json", "[]", "{}", '{"locks": []}', '{"locks": {"demo.lock": 7}}']
)
def test_a_malformed_manifest_is_a_problem_not_a_crash(tmp_path: Path, text: str) -> None:
    manifest, locks = _manifest_case(tmp_path)
    manifest.write_text(text, encoding="utf-8")
    assert check_manifest(manifest, locks)


def test_a_manifest_cutoff_must_be_an_absolute_utc_instant(tmp_path: Path) -> None:
    manifest, locks = _manifest_case(tmp_path)
    document = json.loads(manifest.read_text(encoding="utf-8"))
    document["uploaded_prior_to"] = "P14D"
    manifest.write_text(json.dumps(document), encoding="utf-8")
    assert any("uploaded_prior_to" in problem for problem in check_manifest(manifest, locks))
    document["uploaded_prior_to"] = "2026-09-25T00:00:00Z"
    manifest.write_text(json.dumps(document), encoding="utf-8")
    assert check_manifest(manifest, locks) == []


def _repository_lock_files() -> dict[str, Path]:
    return {path.relative_to(PROJECT_ROOT).as_posix(): path for path in all_lock_files()}


def test_the_repository_manifest_equals_the_repository_lock_files() -> None:
    assert check_manifest(MANIFEST, _repository_lock_files()) == []
    assert set(json.loads(MANIFEST.read_text(encoding="utf-8"))["locks"]) == set(
        _repository_lock_files()
    )


def test_one_altered_hash_in_the_repository_manifest_is_reported(tmp_path: Path) -> None:
    document = json.loads(MANIFEST.read_text(encoding="utf-8"))
    row = document["locks"]["requirements.lock"][0]
    wheel = row["wheels"][0]
    wheel["sha256"] = "0" * 64 if wheel["sha256"] != "0" * 64 else "1" * 64
    altered = tmp_path / "lock-manifest.json"
    altered.write_text(json.dumps(document), encoding="utf-8")
    problems = check_manifest(altered, _repository_lock_files())
    assert any(row["name"] in problem and "sha256" in problem for problem in problems)


def test_verify_includes_the_pyproject_and_manifest_checks(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("scripts.lock.check_pyproject", lambda _path: ["planted pyproject problem"])
    monkeypatch.setattr("scripts.lock.check_manifest", lambda _p, _l: ["planted manifest problem"])
    assert {"planted pyproject problem", "planted manifest problem"} <= set(verify())


# --- the release-age cutoff handed to pip (review finding SWSC-05) --------------------------------
@pytest.mark.parametrize("text", ["2026-09-25T00:00:00Z", "2026-02-28T23:59:59Z"])
def test_a_cutoff_is_an_absolute_utc_instant(text: str) -> None:
    assert parse_cutoff(text) == text


@pytest.mark.parametrize(
    "text",
    [
        "P14D",
        "14",
        "2026-09-25",
        "2026-09-25 00:00:00Z",
        "2026-09-25T00:00:00",
        "2026-13-01T00:00:00Z",
        "2026-02-30T00:00:00Z",
        "2026-09-25T25:00:00Z",
        "",
        " 2026-09-25T00:00:00Z",
    ],
)
def test_anything_else_is_refused_as_a_cutoff(text: str) -> None:
    with pytest.raises(LockError):
        parse_cutoff(text)


def test_the_resolution_command_carries_the_cutoff_only_when_one_is_given(tmp_path: Path) -> None:
    plain = resolve_command(Path("python"), tmp_path / "in.txt", tmp_path / "report.json")
    cut = resolve_command(
        Path("python"),
        tmp_path / "in.txt",
        tmp_path / "report.json",
        constraints_file=tmp_path / "c.txt",
        uploaded_prior_to="2026-09-25T00:00:00Z",
    )
    assert "--uploaded-prior-to" not in plain
    assert cut[cut.index("--uploaded-prior-to") + 1] == "2026-09-25T00:00:00Z"
    assert cut[cut.index("-c") + 1] == str(tmp_path / "c.txt")
    for command in (plain, cut):  # the cutoff never weakens the wheels-only resolution
        assert {"--only-binary=:all:", "--dry-run", "--isolated", "--no-cache-dir"} <= set(command)


def _no_subprocess(*_args: object, **_kwargs: object) -> subprocess.CompletedProcess[str]:
    raise AssertionError("a refused resolution must not run pip")


def test_resolve_refuses_a_bad_cutoff_before_it_touches_the_network_or_the_files(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(subprocess, "run", _no_subprocess)
    before = {path: path.read_bytes() for path in [*all_lock_files(), MANIFEST]}
    with pytest.raises(LockError, match="cutoff"):
        resolve_arch("x86_64", python=Path("no-such-python"), uploaded_prior_to="P14D")
    assert before == {path: path.read_bytes() for path in before}


def test_the_cutoff_belongs_to_resolve_only() -> None:
    with pytest.raises(SystemExit) as caught:
        lock_main(["verify", "--uploaded-prior-to", "2026-09-25T00:00:00Z"])
    assert caught.value.code == 2


# --- resolution only on Linux, on the named machine, with glibc 2.41 (L1) -------------------------
def test_the_target_platform_passes_the_guard() -> None:
    for arch in ARCHES:
        assert platform_problems("Linux", arch, ("glibc", "2.41"), arch) == []


@pytest.mark.parametrize(
    ("system", "machine", "libc", "arch", "needle"),
    [
        ("Windows", "AMD64", ("", ""), "x86_64", "Linux only"),
        ("Darwin", "arm64", ("", ""), "aarch64", "Linux only"),
        ("Linux", "x86_64", ("glibc", "2.41"), "aarch64", "on that machine"),
        ("Linux", "x86_64", ("glibc", "2.36"), "x86_64", "glibc 2.41"),
        ("Linux", "x86_64", ("musl", "1.2"), "x86_64", "glibc 2.41"),
        ("Linux", "armv7l", ("glibc", "2.41"), "armv7l", "unknown architecture"),
    ],
)
def test_resolve_is_refused_off_its_target(
    system: str, machine: str, libc: tuple[str, str], arch: str, needle: str
) -> None:
    assert any(needle in problem for problem in platform_problems(system, machine, libc, arch))


def test_resolve_refuses_to_run_on_windows_before_pip(monkeypatch: pytest.MonkeyPatch) -> None:
    """A resolution on Windows would evaluate the win32 markers (pywin32, colorama)."""
    monkeypatch.setattr(platform, "system", lambda: "Windows")
    monkeypatch.setattr(platform, "machine", lambda: "AMD64")
    monkeypatch.setattr(platform, "libc_ver", lambda: ("", ""))
    monkeypatch.setattr(subprocess, "run", _no_subprocess)
    with pytest.raises(LockError, match="Linux only"):
        resolve_arch("x86_64", python=Path("python"))


# --- the Windows-only distributions are refused everywhere (L1) --------------------------------
def test_the_windows_only_names() -> None:
    assert frozenset({"pywin32", "pywin32-ctypes", "pypiwin32"}) == WINDOWS_ONLY_NAMES
    assert {"pywin32", "colorama", "pyside6", "shiboken6"} <= DROPPED_ON_LINUX


@pytest.mark.parametrize("requirement", ["pywin32==312", "pywin32-ctypes==0.2.3", "PyPiWin32==223"])
def test_a_windows_only_requirement_is_refused_in_pyproject(
    tmp_path: Path, requirement: str
) -> None:
    problems = _problems_of_pyproject(tmp_path, _pyproject_text(dash=(requirement,)))
    assert any("Windows-only" in problem for problem in problems)


def test_a_windows_only_distribution_is_refused_in_the_manifest() -> None:
    wheel = {"wheel": "pywin32-312-py3-none-any.whl", "sha256": HASH_A, "arch": "any"}
    rows = [{"name": "pywin32", "version": "312", "wheels": [wheel]}]
    assert any("Windows-only" in problem for problem in check_linux_wheels({"x.lock": rows}))


def test_the_repository_holds_no_windows_only_distribution() -> None:
    names = {name for path in all_lock_files() for name in parse_lock(path.read_text("utf-8"))}
    assert names.isdisjoint(DROPPED_ON_LINUX)
    assert not (GROUP_LOCK_DIR / "ui-shell.lock").exists()


# --- the wheel tags of a Linux lock (L1) -------------------------------------------------------
COVERAGE_WHEEL = (
    "coverage-7.16.2-cp314-cp314-manylinux1_x86_64.manylinux_2_28_x86_64.manylinux_2_5_x86_64.whl"
)


@pytest.mark.parametrize(
    ("wheel", "arch"),
    [
        ("cffi-2.1.1-cp314-cp314-manylinux2014_x86_64.manylinux_2_17_x86_64.whl", "x86_64"),
        ("cryptography-50.0.2-cp311-abi3-manylinux_2_34_aarch64.whl", "aarch64"),
        ("ast_serialize-0.12.1-cp39-abi3-manylinux_2_17_x86_64.manylinux2014_x86_64.whl", "x86_64"),
        (COVERAGE_WHEEL, "x86_64"),
        ("ruff-0.16.10-py3-none-manylinux_2_17_aarch64.manylinux2014_aarch64.whl", "aarch64"),
        ("pydantic-2.13.5-py3-none-any.whl", "any"),
        ("sortedcontainers-2.4.0-py2.py3-none-any.whl", "any"),
        ("edge-1.0-cp314-cp314-manylinux_2_41_aarch64.whl", "aarch64"),
        ("built-1.0-1b-cp314-cp314-manylinux_2_28_x86_64.whl", "x86_64"),
    ],
)
def test_a_linux_wheel_for_cpython_314_is_accepted(wheel: str, arch: str) -> None:
    assert wheel_problems(wheel) == []
    assert wheel_arch(wheel) == arch


@pytest.mark.parametrize(
    "wheel",
    [
        "x-1.0-cp314-cp314-win_amd64.whl",
        "x-1.0-cp314-cp314-win32.whl",
        "x-1.0-cp314-cp314-win_arm64.whl",
        "x-1.0-cp314-cp314-macosx_11_0_arm64.whl",
        "x-1.0-cp314-cp314-musllinux_1_2_x86_64.whl",
        "x-1.0-cp314-cp314-musllinux_1_2_aarch64.whl",
        "x-1.0-cp314-cp314-linux_x86_64.whl",
        "x-1.0-cp314-cp314-manylinux_2_17_armv7l.whl",
        "x-1.0-cp314-cp314-manylinux_2_17_i686.whl",
        "x-1.0-cp314-cp314-manylinux_2_42_x86_64.whl",
        "x-1.0-cp314-cp314t-manylinux_2_17_x86_64.whl",
        "x-1.0-cp313-cp313-manylinux_2_17_x86_64.whl",
        "x-1.0-cp315-abi3-manylinux_2_17_x86_64.whl",
        "x-1.0-py2-none-any.whl",
        "x-1.0-cp314-cp314-manylinux_2_17_x86_64.manylinux_2_17_aarch64.whl",
        "x-1.0-py3-none-any.manylinux_2_17_x86_64.whl",
        "x-1.0.tar.gz",
        "x-1.0-py3-any.whl",
    ],
)
def test_a_wheel_this_project_cannot_run_on_linux_is_refused(wheel: str) -> None:
    assert wheel_problems(wheel)
    with pytest.raises(LockError):
        wheel_arch(wheel)


def _row(*wheels: tuple[str, str, str]) -> dict[str, object]:
    return {
        "name": "x",
        "version": "1.0",
        "wheels": [{"wheel": w, "sha256": h, "arch": a} for w, h, a in wheels],
    }


X86 = ("x-1.0-cp314-cp314-manylinux_2_17_x86_64.whl", HASH_A, "x86_64")
ARM = ("x-1.0-cp314-cp314-manylinux_2_17_aarch64.whl", HASH_B, "aarch64")
PURE = ("x-1.0-py3-none-any.whl", HASH_A, "any")
X86_NEWER = ("x-1.0-cp314-cp314-manylinux_2_28_x86_64.whl", HASH_B, "x86_64")


@pytest.mark.parametrize(("label", "row"), [("pure", _row(PURE)), ("both arches", _row(X86, ARM))])
def test_one_pure_wheel_or_one_wheel_per_arch_is_covered(
    label: str, row: dict[str, object]
) -> None:
    assert check_linux_wheels({"x.lock": [row]}) == [], label


@pytest.mark.parametrize(
    ("label", "row"),
    [
        ("x86_64 only", _row(X86)),
        ("aarch64 only", _row(ARM)),
        ("binary on one arch, pure on the other", _row(X86, PURE)),
        ("two x86_64 wheels", _row(X86, X86_NEWER)),
        ("no wheel", _row()),
    ],
)
def test_an_architecture_without_its_wheel_is_refused(label: str, row: dict[str, object]) -> None:
    assert check_linux_wheels({"x.lock": [row]}), label


def test_the_repository_manifest_names_both_linux_targets() -> None:
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    assert set(manifest["targets"]) == set(ARCHES)
    for target in manifest["targets"].values():
        assert target["python"] == TARGET_PYTHON
        assert target["pip"] == TARGET_PIP
        assert target["glibc"] == TARGET_GLIBC
    assert check_linux_wheels(manifest["locks"]) == []


# The compiled pins named by the Linux design (runtime and dev): each needs both wheels.
COMPILED_PINS = frozenset(
    {
        "cffi", "cryptography", "pydantic-core", "websockets", "numpy", "sqlalchemy",
        "markupsafe", "rpds-py", "mypy", "ruff", "grimp", "librt", "ast-serialize",
        "coverage", "hypothesis",
    }
)  # fmt: skip


def test_every_compiled_pin_of_the_repository_has_one_hash_per_architecture() -> None:
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    rows = manifest["locks"]["requirements-dev.lock"]
    for row in rows:
        arches = sorted(wheel["arch"] for wheel in row["wheels"])
        assert arches in ([ANY_ARCH], sorted(ARCHES)), row["name"]
    binary = {row["name"] for row in rows if len(row["wheels"]) == len(ARCHES)}
    assert binary == COMPILED_PINS


def test_every_lock_file_says_it_is_a_linux_lock() -> None:
    for path in all_lock_files():
        text = path.read_text(encoding="utf-8")
        assert text.splitlines()[: len(HEADER_LINES)] == list(HEADER_LINES), path.name
        assert "win_amd64" not in text, path.name


# --- merge: two native resolutions become one multi-architecture lock (L1) -----------------------
def _resolution(
    arch: str, pins: dict[str, tuple[str, str, str]], **fields: object
) -> dict[str, Any]:
    rows = {name: {"version": v, "wheel": w, "sha256": h} for name, (v, w, h) in pins.items()}
    runtime = {n: ["core"] for n in rows}
    document: dict[str, Any] = {
        "format": 1,
        "arch": arch,
        "python": TARGET_PYTHON,
        "pip": TARGET_PIP,
        "glibc": "2.41",
        "image": f"sha256:{arch}",
        "uploaded_prior_to": "2026-10-12T00:00:00Z",
        "locks": {
            "requirements.lock": {"pins": rows, "groups_of": runtime},
            "requirements-dev.lock": {
                "pins": rows,
                "groups_of": {n: ["core", "dev"] for n in rows},
            },
            "deps/locks/core.lock": {"pins": rows, "groups_of": runtime},
        },
    }
    return document | fields


PURE_PIN = ("2.0", "purepkg-2.0-py3-none-any.whl", "c" * 64)


def _binary(arch: str, digest: str) -> tuple[str, str, str]:
    return ("1.0", f"binpkg-1.0-cp314-cp314-manylinux_2_17_{arch}.whl", digest)


def _merge_case(
    tmp_path: Path, x86: dict[str, Any], arm: dict[str, Any]
) -> tuple[Layout, dict[str, Path]]:
    layout = Layout(tmp_path)
    layout.group_lock_dir.mkdir(parents=True)
    paths = {"x86_64": tmp_path / "x86.json", "aarch64": tmp_path / "arm.json"}
    paths["x86_64"].write_text(json.dumps(x86), encoding="utf-8")
    paths["aarch64"].write_text(json.dumps(arm), encoding="utf-8")
    pyproject = _pyproject_text(base=("binpkg==1.0", "purepkg==2.0"), dash=())
    layout.pyproject.write_text(pyproject, encoding="utf-8")
    return layout, paths


def test_merge_writes_one_hash_per_architecture_and_one_for_a_pure_wheel(tmp_path: Path) -> None:
    x86 = _resolution("x86_64", {"binpkg": _binary("x86_64", HASH_A), "purepkg": PURE_PIN})
    arm = _resolution("aarch64", {"binpkg": _binary("aarch64", HASH_B), "purepkg": PURE_PIN})
    layout, paths = _merge_case(tmp_path, x86, arm)
    written = merge(layout, paths)
    assert written == ["deps/locks/core.lock", "requirements-dev.lock", "requirements.lock"]
    pins = parse_lock(layout.runtime_lock.read_text(encoding="utf-8"))
    assert pins == {"binpkg": ("1.0", (HASH_A, HASH_B)), "purepkg": ("2.0", ("c" * 64,))}
    manifest = json.loads(layout.manifest.read_text(encoding="utf-8"))
    assert manifest["targets"]["aarch64"]["image"] == "sha256:aarch64"
    assert manifest["uploaded_prior_to"] == "2026-10-12T00:00:00Z"
    assert verify(layout) == []


def test_render_lock_has_one_comment_and_one_hash_line_per_wheel() -> None:
    wheels = (
        Wheel("binpkg-1.0-cp314-cp314-manylinux_2_17_aarch64.whl", HASH_B, "aarch64"),
        Wheel("binpkg-1.0-cp314-cp314-manylinux_2_17_x86_64.whl", HASH_A, "x86_64"),
    )
    text = render_lock({"binpkg": LockedPackage("binpkg", "1.0", wheels)}, {"binpkg": ["core"]})
    body = text.splitlines()[len(HEADER_LINES) + len(GLOBAL_OPTIONS) + 1 :]
    assert body == [
        "# binpkg-1.0-cp314-cp314-manylinux_2_17_x86_64.whl  (x86_64; groups: core)",
        "# binpkg-1.0-cp314-cp314-manylinux_2_17_aarch64.whl  (aarch64; groups: core)",
        "binpkg==1.0 \\",
        f"    --hash=sha256:{HASH_A} \\",
        f"    --hash=sha256:{HASH_B}",
    ]


@pytest.mark.parametrize(
    ("label", "x86_pins", "arm_pins", "needle"),
    [
        (
            "a package on one arch only",
            {"binpkg": _binary("x86_64", HASH_A), "purepkg": PURE_PIN},
            {"binpkg": _binary("aarch64", HASH_B)},
            "only on x86_64",
        ),
        (
            "different versions",
            {"purepkg": PURE_PIN},
            {"purepkg": ("2.1", "purepkg-2.1-py3-none-any.whl", "d" * 64)},
            "different versions",
        ),
        (
            "binary on one arch, pure on the other",
            {"binpkg": _binary("x86_64", HASH_A)},
            {"binpkg": ("1.0", "binpkg-1.0-py3-none-any.whl", HASH_B)},
            "neither one pure",
        ),
        (
            "an x86_64 wheel resolved on aarch64",
            {"binpkg": _binary("x86_64", HASH_A)},
            {"binpkg": _binary("x86_64", HASH_A)},
            "does not install on aarch64",
        ),
        (
            "a Windows wheel",
            {"binpkg": ("1.0", "binpkg-1.0-cp314-cp314-win_amd64.whl", HASH_A)},
            {"binpkg": _binary("aarch64", HASH_B)},
            "win_amd64",
        ),
    ],
)
def test_merge_fails_closed_when_the_architectures_disagree(
    tmp_path: Path, label: str, x86_pins: dict[str, Any], arm_pins: dict[str, Any], needle: str
) -> None:
    x86, arm = _resolution("x86_64", x86_pins), _resolution("aarch64", arm_pins)
    layout, paths = _merge_case(tmp_path, x86, arm)
    with pytest.raises(LockError, match=needle):
        merge(layout, paths)
    assert not layout.runtime_lock.exists(), label


def test_merge_refuses_different_cutoffs_a_stale_group_lock_and_a_wrong_arch(
    tmp_path: Path,
) -> None:
    pins = {"purepkg": PURE_PIN}
    x86 = _resolution("x86_64", pins)
    arm = _resolution("aarch64", pins, uploaded_prior_to="2026-10-01T00:00:00Z")
    layout, paths = _merge_case(tmp_path, x86, arm)
    with pytest.raises(LockError, match="cutoff"):
        merge(layout, paths)
    paths["aarch64"].write_text(json.dumps(_resolution("aarch64", pins)), encoding="utf-8")
    (layout.group_lock_dir / "ui-shell.lock").write_text("x", encoding="utf-8")
    with pytest.raises(LockError, match=r"ui-shell\.lock"):
        merge(layout, paths)
    paths["aarch64"].write_text(json.dumps(_resolution("x86_64", pins)), encoding="utf-8")
    with pytest.raises(LockError, match="not 'aarch64'"):
        merge(layout, paths)


def _held_layout(tmp_path: Path) -> Layout:
    """A tree whose current locks hold purepkg 2.0 (the dev lock also the Windows-only pywin32)."""
    layout = Layout(tmp_path)
    layout.group_lock_dir.mkdir(parents=True)
    layout.pyproject.write_text(_pyproject_text(base=("purepkg==2.0",), dash=()), encoding="utf-8")
    layout.runtime_lock.write_text(_lock_text(_pin("purepkg", "2.0")), encoding="utf-8")
    (layout.group_lock_dir / "dash.lock").write_text(_lock_text(_pin("purepkg", "2.0")), "utf-8")
    dev = _lock_text(_pin("purepkg", "2.0"), _pin("pywin32", "312", HASH_B))
    layout.dev_lock.write_text(dev, encoding="utf-8")
    return layout


def _fake_linux(monkeypatch: pytest.MonkeyPatch, version: str) -> list[dict[str, str]]:
    """resolve_arch on a faked x86_64 Debian 13 whose pip resolves purepkg ``version``."""
    monkeypatch.setattr(platform, "system", lambda: "Linux")
    monkeypatch.setattr(platform, "machine", lambda: "x86_64")
    monkeypatch.setattr(platform, "libc_ver", lambda: ("glibc", "2.41"))
    monkeypatch.setattr(platform, "python_version", lambda: TARGET_PYTHON)
    monkeypatch.setattr(lock_module, "_pip_version", lambda _python: TARGET_PIP)
    seen: list[dict[str, str]] = []

    def fake_resolve(
        _python: Path,
        _requirements: list[str],
        constraints: dict[str, str] | None = None,
        _cutoff: str | None = None,
    ) -> dict[str, Pin]:
        seen.append(dict(constraints or {}))
        wheel = f"purepkg-{version}-py3-none-any.whl"
        return {"purepkg": Pin("purepkg", version, wheel, "c" * 64, None, py314_classifier=True)}

    monkeypatch.setattr(lock_module, "resolve", fake_resolve)
    return seen


def test_resolve_holds_every_version_and_keeps_windows_names_out_of_the_constraints(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    layout = _held_layout(tmp_path)
    seen = _fake_linux(monkeypatch, "2.0")
    document = resolve_arch("x86_64", layout=layout, hold_from=layout.dev_lock, image="sha256:x")
    assert set(document["locks"]) == {"requirements.lock", "requirements-dev.lock",
                                      "deps/locks/dash.lock"}  # fmt: skip
    assert document["locks"]["requirements.lock"]["pins"]["purepkg"]["version"] == "2.0"
    assert (document["arch"], document["pip"], document["image"]) == (
        "x86_64",
        TARGET_PIP,
        "sha256:x",
    )
    assert seen
    assert all(constraints == {"purepkg": "2.0"} for constraints in seen)


def test_a_held_resolution_that_moves_a_version_stops_the_re_lock(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    layout = _held_layout(tmp_path)
    _fake_linux(monkeypatch, "2.1")
    with pytest.raises(LockError, match="STOP"):
        resolve_arch("x86_64", layout=layout, hold_from=layout.dev_lock)


def test_a_held_resolution_must_equal_the_current_lock_minus_the_windows_names() -> None:
    current = {"pytest": "9.1.1", "colorama": "0.4.6", "pywin32": "312"}
    assert expected_set_problems("dev", {"pytest": "9.1.1"}, current) == []
    problems = expected_set_problems("dev", {"pytest": "9.2.0", "newdep": "1.0"}, current)
    assert any("pytest moved from 9.1.1 to 9.2.0" in problem for problem in problems)
    assert any("newdep 1.0 is new" in problem for problem in problems)
    missing = expected_set_problems("dev", {}, current)
    assert missing == ["dev: pytest 9.1.1 is missing from the resolution"]


def _maintenance_fixture(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> tuple[Layout, dict[str, Pin], list[dict[str, str]]]:
    """Controlled pip boundary; these synthetic reports are unit tests, never native evidence."""
    layout = _held_layout(tmp_path)
    _fake_linux(monkeypatch, "2.1")
    for path in layout.lock_files():
        path.write_text(
            path.read_text(encoding="utf-8") + _pin("peer", "1.0", HASH_A) + "\n",
            encoding="utf-8",
        )
    pins = {
        "purepkg": Pin(
            "purepkg", "2.1", "purepkg-2.1-py3-none-any.whl", HASH_B, None, py314_classifier=True
        ),
        "peer": Pin(
            "peer", "1.0", "peer-1.0-py3-none-any.whl", HASH_A, None, py314_classifier=True
        ),
    }
    seen: list[dict[str, str]] = []

    def boundary(
        _python: Path,
        _requirements: list[str],
        constraints: dict[str, str] | None = None,
        _cutoff: str | None = None,
    ) -> dict[str, Pin]:
        seen.append(dict(constraints or {}))
        return dict(pins)

    monkeypatch.setattr(lock_module, "resolve", boundary)
    return layout, pins, seen


def test_single_pin_maintenance_holds_other_versions_hashes_and_records_the_change(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    layout, _, seen = _maintenance_fixture(monkeypatch, tmp_path)
    before = {path: path.read_bytes() for path in layout.lock_files()}
    document = resolve_arch(
        "x86_64",
        layout=layout,
        hold_from=layout.dev_lock,
        change_pin=PinChangeRequest(("purepkg==2.1",), HASH_B),
    )
    assert document["pin_change"] == {
        "name": "purepkg",
        "from": "2.0",
        "to": "2.1",
        "sha256": HASH_B,
    }
    assert seen
    assert all(row == {"purepkg": "2.1", "peer": "1.0"} for row in seen)
    assert before == {path: path.read_bytes() for path in layout.lock_files()}


@pytest.mark.parametrize(
    ("pins", "digest", "message"),
    [
        (("newpkg==2.1",), HASH_B, "existing Linux pin"),
        (("pywin32==313",), HASH_B, "existing Linux pin"),
        (("purepkg==2.0",), HASH_B, "change the existing version"),
        (("purepkg>=2.1",), HASH_B, "exact name==version"),
        (("purepkg==2.1", "peer==1.1"), HASH_B, "exactly one"),
        (("purepkg==2.1", "purepkg==2.1"), HASH_B, "exactly one"),
        (("purepkg==2.1",), None, "exactly one"),
        (("purepkg==2.1",), "z" * 64, "exactly one"),
        ((), HASH_B, "exactly one"),
        ((), None, "exactly one"),
    ],
)
def test_single_pin_maintenance_refuses_invalid_request_before_pip(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    pins: tuple[str, ...],
    digest: str | None,
    message: str,
) -> None:
    layout, _, seen = _maintenance_fixture(monkeypatch, tmp_path)
    with pytest.raises(LockError, match=message):
        resolve_arch(
            "x86_64",
            layout=layout,
            hold_from=layout.dev_lock,
            change_pin=PinChangeRequest(pins, digest),
        )
    assert seen == []


def test_single_pin_maintenance_requires_the_held_lock(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    layout, _, seen = _maintenance_fixture(monkeypatch, tmp_path)
    with pytest.raises(LockError, match="requires --hold-from"):
        resolve_arch(
            "x86_64",
            layout=layout,
            change_pin=PinChangeRequest(("purepkg==2.1",), HASH_B),
        )
    assert seen == []


@pytest.mark.parametrize(
    "drift",
    [
        "target_absent",
        "target_old",
        "target_hash",
        "target_binary",
        "extra",
        "peer_version",
        "peer_hash",
    ],
)
def test_single_pin_maintenance_refuses_closure_version_or_hash_drift(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, drift: str
) -> None:
    layout, pins, seen = _maintenance_fixture(monkeypatch, tmp_path)
    replacement = {
        "target_old": Pin(
            "purepkg", "2.0", "purepkg-2.0-py3-none-any.whl", HASH_B, None, py314_classifier=True
        ),
        "target_hash": Pin(
            "purepkg", "2.1", "purepkg-2.1-py3-none-any.whl", HASH_A, None, py314_classifier=True
        ),
        "target_binary": Pin(
            "purepkg",
            "2.1",
            "purepkg-2.1-cp314-cp314-manylinux_2_17_x86_64.whl",
            HASH_B,
            None,
            py314_classifier=True,
        ),
        "extra": Pin(
            "extra", "1.0", "extra-1.0-py3-none-any.whl", HASH_A, None, py314_classifier=True
        ),
        "peer_version": Pin(
            "peer", "1.1", "peer-1.1-py3-none-any.whl", HASH_A, None, py314_classifier=True
        ),
        "peer_hash": Pin(
            "peer", "1.0", "peer-1.0-py3-none-any.whl", HASH_B, None, py314_classifier=True
        ),
    }
    if drift == "target_absent":
        del pins["purepkg"]
    else:
        changed = replacement[drift]
        pins[changed.name] = changed
    with pytest.raises(LockError, match="STOP, the held resolution differs"):
        resolve_arch(
            "x86_64",
            layout=layout,
            hold_from=layout.dev_lock,
            change_pin=PinChangeRequest(("purepkg==2.1",), HASH_B),
        )
    assert seen


def test_single_pin_maintenance_keeps_the_real_platform_guard(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    layout, _, seen = _maintenance_fixture(monkeypatch, tmp_path)
    monkeypatch.setattr(platform, "machine", lambda: "aarch64")
    with pytest.raises(LockError, match="must run on that machine"):
        resolve_arch(
            "x86_64",
            layout=layout,
            hold_from=layout.dev_lock,
            change_pin=PinChangeRequest(("purepkg==2.1",), HASH_B),
        )
    assert seen == []


def test_single_pin_maintenance_cli_cannot_hide_repeated_overrides(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    layout, _, seen = _maintenance_fixture(monkeypatch, tmp_path)
    code = lock_main(
        [
            "--root",
            str(tmp_path),
            "resolve",
            "--arch",
            "x86_64",
            "--hold-from",
            str(layout.dev_lock),
            "--change-pin",
            "purepkg==2.1",
            "--change-pin",
            "purepkg==2.1",
            "--change-pin-sha256",
            HASH_B,
        ]
    )
    assert code == 1
    assert "exactly one" in capsys.readouterr().err
    assert seen == []


def test_single_pin_maintenance_merge_refuses_conflicting_provenance_before_writes(
    tmp_path: Path,
) -> None:
    x86 = _resolution("x86_64", {"purepkg": PURE_PIN})
    arm = _resolution("aarch64", {"purepkg": PURE_PIN})
    x86["pin_change"] = {"name": "purepkg", "from": "1.9", "to": "2.0", "sha256": "c" * 64}
    layout, paths = _merge_case(tmp_path, x86, arm)
    before = {p: p.read_bytes() for p in layout.lock_files() if p.exists()}
    with pytest.raises(LockError, match="disagree on the declared maintenance pin"):
        merge(layout, paths)
    assert {p: p.read_bytes() for p in layout.lock_files() if p.exists()} == before
    assert not layout.manifest.exists()


def test_single_pin_maintenance_merge_preserves_the_matching_provenance(tmp_path: Path) -> None:
    x86 = _resolution("x86_64", {"purepkg": PURE_PIN})
    arm = _resolution("aarch64", {"purepkg": PURE_PIN})
    change = {"name": "purepkg", "from": "1.9", "to": "2.0", "sha256": "c" * 64}
    x86["pin_change"] = change
    arm["pin_change"] = dict(change)
    layout, paths = _merge_case(tmp_path, x86, arm)
    merge(layout, paths)
    assert json.loads(layout.manifest.read_text(encoding="utf-8"))["pin_change"] == change


@pytest.mark.parametrize(
    "tamper",
    [
        "null",
        "list",
        "missing",
        "extra",
        "name",
        "canonical",
        "from",
        "same",
        "to",
        "type",
        "hash",
        "hash_shape",
    ],
)
def test_single_pin_paired_resolution_provenance_tamper_fails_before_any_write(
    tmp_path: Path, tamper: str
) -> None:
    x86 = _resolution("x86_64", {"purepkg": PURE_PIN})
    arm = _resolution("aarch64", {"purepkg": PURE_PIN})
    declaration = _tampered_maintenance_declaration(
        {"name": "purepkg", "from": "1.9", "to": PURE_PIN[0], "sha256": PURE_PIN[2]}, tamper
    )
    x86["pin_change"] = declaration
    arm["pin_change"] = declaration
    layout, paths = _merge_case(tmp_path, x86, arm)
    before = {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}
    with pytest.raises(LockError, match="maintenance declaration"):
        merge(layout, paths)
    assert {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()} == before
    assert not layout.manifest.exists()


def _tampered_maintenance_declaration(original: dict[str, str], tamper: str) -> object:
    changes: dict[str, object] = {
        "null": None,
        "list": list(original.items()),
        "missing": {k: v for k, v in original.items() if k != "from"},
        "extra": {**original, "approved": "yes"},
        "name": {**original, "name": "absent"},
        "canonical": {**original, "name": original["name"].upper()},
        "from": {**original, "from": ">=1.9"},
        "same": {**original, "from": original["to"]},
        "to": {**original, "to": "9.9"},
        "type": {**original, "to": True},
        "hash": {**original, "sha256": HASH_B},
        "hash_shape": {**original, "sha256": "z" * 64},
    }
    return changes[tamper]


@pytest.mark.parametrize(
    "tamper",
    [
        "null",
        "list",
        "missing",
        "extra",
        "name",
        "canonical",
        "from",
        "same",
        "to",
        "type",
        "hash",
        "hash_shape",
    ],
)
def test_single_pin_manifest_provenance_tamper_is_rejected(tmp_path: Path, tamper: str) -> None:
    manifest, locks = _manifest_case(tmp_path)
    data = json.loads(manifest.read_text(encoding="utf-8"))
    data["pin_change"] = _tampered_maintenance_declaration(
        {"name": "demo", "from": "0.9", "to": "1.0", "sha256": HASH_A}, tamper
    )
    manifest.write_text(json.dumps(data), encoding="utf-8")
    problems = check_manifest(manifest, locks)
    assert problems
    assert all("maintenance declaration" in problem for problem in problems)


def test_single_pin_manifest_provenance_matches_the_actual_lock_and_legacy_stays_valid(
    tmp_path: Path,
) -> None:
    manifest, locks = _manifest_case(tmp_path)
    assert check_manifest(manifest, locks) == []
    data = json.loads(manifest.read_text(encoding="utf-8"))
    data["pin_change"] = {"name": "demo", "from": "0.9", "to": "1.0", "sha256": HASH_A}
    manifest.write_text(json.dumps(data), encoding="utf-8")
    assert check_manifest(manifest, locks) == []


# --- release age of the locked wheels (review findings SWSC-05 and SWSC-04) -----------------------
AGES = PROJECT_ROOT / "deps" / "release-ages.json"
POLICY = PROJECT_ROOT / "deps" / "release-policy.json"


def _json(path: Path) -> dict[str, Any]:
    loaded = json.loads(path.read_text(encoding="utf-8"))
    assert isinstance(loaded, dict)
    return loaded


def _locked_wheels() -> dict[tuple[str, str], tuple[str, ...]]:
    """(name, version) -> hashes of every package in every lock file."""
    wheels: dict[tuple[str, str], tuple[str, ...]] = {}
    for path in all_lock_files():
        for name, (version, hashes) in parse_lock(path.read_text(encoding="utf-8")).items():
            wheels[(name, version)] = hashes
    return wheels


def test_young_wheels_are_those_uploaded_within_the_minimum_age() -> None:
    rows: list[dict[str, Any]] = [
        {"name": "old", "version": "1", "upload_time": "2026-09-25T00:00:00.000000Z"},
        {"name": "edge", "version": "2", "upload_time": "2026-09-25T00:00:00.000001Z"},
        {"name": "new", "version": "3", "upload_time": "2026-10-08T14:34:46.864517Z"},
        {"name": "unknown", "version": "4", "upload_time": None},
    ]
    assert young_wheels(rows, "2026-10-09", 14) == {"edge==2", "new==3", "unknown==4"}
    assert young_wheels(rows, "2026-10-09", 0) == {"unknown==4"}


def _manifest_wheels() -> dict[str, str]:
    """sha256 -> wheel file name of every wheel of every manifest row."""
    manifest = _json(MANIFEST)
    return {
        wheel["sha256"]: wheel["wheel"]
        for rows in manifest["locks"].values()
        for row in rows
        for wheel in row["wheels"]
    }


def test_every_locked_wheel_file_has_one_age_record_with_its_hash() -> None:
    """One record per wheel FILE (L1): a compiled pin has one record per architecture."""
    records: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for row in _json(AGES)["wheels"]:
        records.setdefault((canonical(row["name"]), row["version"]), []).append(row)
    locked = _locked_wheels()
    assert set(records) == set(locked)
    files = _manifest_wheels()
    for key, hashes in locked.items():
        assert sorted(hashes) == sorted(row["sha256"] for row in records[key]), key
        for row in records[key]:
            assert row["wheel"] == files[row["sha256"]], key
            assert row["yanked"] is False, key
            assert row["index_sha256_matches_lock"] is True, key


def test_the_release_age_policy_names_exactly_the_wheels_younger_than_its_minimum() -> None:
    """The ratchet: a new young wheel, or one that has grown old, forces an edit of the policy."""
    policy = _json(POLICY)
    ages = _json(AGES)
    assert policy["age_reference_date"] == ages["read_on"]
    minimum = policy["min_release_age_days"]
    assert isinstance(minimum, int)
    assert minimum > 0
    young = young_wheels(ages["wheels"], ages["read_on"], minimum)
    listed = policy["young_pins"]
    assert listed == sorted(set(listed)), "young_pins must be sorted and free of duplicates"
    assert sorted(young - set(listed)) == [], "a young wheel is not in release-policy.json"
    assert sorted(set(listed) - young) == [], "release-policy.json lists a wheel that is not young"


def test_the_release_age_policy_is_the_cooldown_that_the_user_adopted() -> None:
    """Closing answer D2 (2026-10-09): a cooldown of 3 days, accepted by the user, dated."""
    policy = _json(POLICY)
    assert policy["accepted_by_user"] is True
    assert policy["accepted_on"] == "2026-10-09"
    assert policy["status"].startswith("ADOPTED 2026-10-09")
    assert policy["min_release_age_days"] == 3
    assert policy["young_pins"] == [], "the adopted cooldown leaves no young pin to list"


def test_the_linux_re_lock_moved_the_reference_to_its_index_read_and_held_every_version() -> None:
    """Keep the October re-lock history and the approved AnyIO-only amendment.

    ANYIO-4.16-20261112 moves the reference to its retained metadata read date;
    the original accepted three-day cooldown and every other pin stay unchanged.
    """
    policy = _json(POLICY)
    ages = _json(AGES)
    assert policy["accepted_by_user"] is True
    assert policy["accepted_on"] == "2026-10-09"
    assert policy["min_release_age_days"] == 3
    assert policy["age_reference_date"] == "2026-11-12"
    assert policy["uploaded_prior_to"] == "2026-11-09T00:00:00Z"
    assert "LINUX RE-LOCK 2026-10-15" in policy["status"]
    assert "no version moved" in policy["status"]
    assert "APPROVED ANYIO-4.16-20261112" in policy["status"]
    assert ages["read_on"] == "2026-11-12"
    assert _json(MANIFEST)["pin_change"] == {
        "name": "anyio",
        "from": "4.15.1",
        "to": "4.16.0",
        "sha256": "c66ae634e0b8228396b801741beb3294326d4b6102f7bba4041c0dfb58c29026",
    }
    assert [row for row in ages["wheels"] if canonical(row["name"]) == "anyio"] == [
        {
            "name": "anyio",
            "version": "4.16.0",
            "wheel": "anyio-4.16.0-py3-none-any.whl",
            "sha256": "c66ae634e0b8228396b801741beb3294326d4b6102f7bba4041c0dfb58c29026",
            "upload_time": "2026-11-01T11:20:05.590351Z",
            "yanked": False,
            "index_sha256_matches_lock": True,
        }
    ]


def test_the_age_records_say_that_their_origin_is_ratified() -> None:
    """SWSC-04 and D1: the urllib read of the index was ratified by the user on 2026-10-09."""
    ages = _json(AGES)
    assert ages["scope_status"].startswith("RATIFIED 2026-10-09")
    assert "NOT RATIFIED" not in ages["scope_status"]
    assert "urllib" in ages["provenance"]
    assert "D1/D2" in ages["scope_status"]
    assert len(ages["wheels"]) == sum(len(hashes) for hashes in _locked_wheels().values())
    assert len(ages["wheels"]) == len(_manifest_wheels())


def test_no_locked_wheel_is_younger_than_the_adopted_minimum_age() -> None:
    """The cooldown itself, not only the policy file: every locked wheel is old enough."""
    policy = _json(POLICY)
    ages = _json(AGES)
    minimum = policy["min_release_age_days"]
    assert young_wheels(ages["wheels"], policy["age_reference_date"], minimum) == set()
    locked = _locked_wheels()
    assert {(canonical(row["name"]), row["version"]) for row in ages["wheels"]} == set(locked)


def test_the_cutoff_of_the_locks_is_the_reference_date_minus_the_minimum_age() -> None:
    """The instant that pip was given, the manifest, the policy and the age records agree."""
    policy = _json(POLICY)
    manifest = _json(MANIFEST)
    cutoff = manifest["uploaded_prior_to"]
    assert cutoff == policy["uploaded_prior_to"]
    start = datetime.fromisoformat(f"{policy['age_reference_date']}T00:00:00+00:00")
    assert datetime.fromisoformat(cutoff) == start - timedelta(days=policy["min_release_age_days"])
    for row in _json(AGES)["wheels"]:
        uploaded = datetime.fromisoformat(row["upload_time"])
        assert uploaded < datetime.fromisoformat(cutoff), f"{row['name']} {row['version']}"
