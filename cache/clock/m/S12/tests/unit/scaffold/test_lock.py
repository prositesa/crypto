"""Hash-pinned, wheels-only lock files (SECURITY.md section 11, runtime.md RT-D13, VP-08)."""

import json
import re
import tomllib
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from scripts.lock import (
    DEV_LOCK,
    GLOBAL_OPTIONS,
    GROUP_LOCK_DIR,
    MANIFEST,
    RUNTIME_LOCK,
    LockError,
    all_lock_files,
    canonical,
    check_manifest,
    check_pyproject,
    generate,
    parse_cutoff,
    parse_lock,
    requirements_of,
    resolve_command,
    verify,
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
    r"`pywin32`": ("pywin32", "312"),
    r"`cryptography`": ("cryptography", "50.0.2"),
    r"PySide6": ("pyside6", "6.11.2"),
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
    wheels = [row["wheel"] for rows in manifest["locks"].values() for row in rows]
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
    locked = _lock_versions(DEV_LOCK, GROUP_LOCK_DIR / "ui-shell.lock")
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
    locked = _lock_versions(DEV_LOCK, GROUP_LOCK_DIR / "ui-shell.lock")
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
        if path.stem == "ui-shell":
            continue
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
def _manifest_case(tmp_path: Path, **row: str) -> tuple[Path, dict[str, Path]]:
    """One lock file with one pin ``demo==1.0`` and a manifest whose row can be altered."""
    lock = tmp_path / "demo.lock"
    lock.write_text(_lock_text(_pin("demo", "1.0", HASH_A)), encoding="utf-8")
    manifest_row = {
        "name": "demo",
        "version": "1.0",
        "wheel": "demo-1.0-py3-none-any.whl",
        "sha256": HASH_A,
        **row,
    }
    manifest = tmp_path / "lock-manifest.json"
    manifest.write_text(json.dumps({"locks": {"demo.lock": [manifest_row]}}), encoding="utf-8")
    return manifest, {"demo.lock": lock}


def test_a_manifest_that_matches_its_lock_file_is_accepted(tmp_path: Path) -> None:
    manifest, locks = _manifest_case(tmp_path)
    assert check_manifest(manifest, locks) == []


@pytest.mark.parametrize(
    ("label", "row"),
    [
        ("wrong sha256", {"sha256": HASH_B}),
        ("wrong version", {"version": "1.1", "wheel": "demo-1.1-py3-none-any.whl"}),
        ("another package's name", {"name": "other"}),
        ("wheel of another package", {"wheel": "other-1.0-py3-none-any.whl"}),
        ("wheel of another version", {"wheel": "demo-2.0-py3-none-any.whl"}),
        ("not a wheel", {"wheel": "demo-1.0.tar.gz"}),
        ("a sha256 that is not hex", {"sha256": "z" * 64}),
    ],
)
def test_a_manifest_that_disagrees_with_its_lock_file_is_refused(
    tmp_path: Path, label: str, row: dict[str, str]
) -> None:
    manifest, locks = _manifest_case(tmp_path, **row)
    assert check_manifest(manifest, locks), label


def test_a_manifest_with_a_second_hash_in_the_lock_is_refused(tmp_path: Path) -> None:
    manifest, locks = _manifest_case(tmp_path)
    locks["demo.lock"].write_text(_lock_text(_pin("demo", "1.0", HASH_A, HASH_B)), encoding="utf-8")
    assert check_manifest(manifest, locks)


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
    row["sha256"] = "0" * 64 if row["sha256"] != "0" * 64 else "1" * 64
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
        assert {"--only-binary=:all:", "--dry-run", "--isolated"} <= set(command)


def test_generate_refuses_a_bad_cutoff_before_it_touches_the_network_or_the_files() -> None:
    before = {path: path.read_bytes() for path in [*all_lock_files(), MANIFEST]}
    with pytest.raises(LockError, match="cutoff"):
        generate(Path("no-such-dir") / "python.exe", "P14D")  # would fail differently if it ran pip
    assert before == {path: path.read_bytes() for path in before}


def test_the_cutoff_belongs_to_generate_only() -> None:
    with pytest.raises(SystemExit) as caught:
        lock_main(["verify", "--uploaded-prior-to", "2026-09-25T00:00:00Z"])
    assert caught.value.code == 2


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


def test_every_locked_wheel_has_one_age_record_with_the_locked_hash() -> None:
    records = {(canonical(row["name"]), row["version"]): row for row in _json(AGES)["wheels"]}
    locked = _locked_wheels()
    assert set(records) == set(locked)
    for key, hashes in locked.items():
        assert hashes == (records[key]["sha256"],), key
        assert records[key]["yanked"] is False, key
        assert records[key]["index_sha256_matches_lock"] is True, key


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


def test_the_age_records_say_that_their_origin_is_ratified() -> None:
    """SWSC-04 and D1: the urllib read of the index was ratified by the user on 2026-10-09."""
    ages = _json(AGES)
    assert ages["scope_status"].startswith("RATIFIED 2026-10-09")
    assert "NOT RATIFIED" not in ages["scope_status"]
    assert "urllib" in ages["provenance"]
    assert len(ages["wheels"]) == len(_locked_wheels())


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
