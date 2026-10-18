"""The repository skeleton and ARCHITECTURE.md section 6 (AR-R-01, AR-R-02, AR-P-01) agree.

Two lists are checked against the tree: the package and directory lists below, and the listing of
the document itself, which the tests at the end of this file read. Step 1b departs from the first
listing of section 6 in two ways (``trader.config`` as the home of ``Config``; ``scripts/``,
``deps/``, ``config/``, ``requirements-dev.lock`` and ``tests/architecture/``); AR-R-02 records
both, so a departure that is not in the document fails here (review finding F5). The lists in this
file still hold the tree, not the document: the document is checked by the last four tests.
"""

import fnmatch
import importlib
import re
import shutil
import subprocess
from typing import TYPE_CHECKING

import pytest

from tests.conftest import PROJECT_ROOT

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

SRC = PROJECT_ROOT / "src"

TOP_LEVEL_PACKAGES = (
    "trader_domain",
    "trader",
    "trader_harness",
    "trader_shim",
    "trader_ctl",
    "trader_dash",
    "trader_lab",
    # the safe box (.cache/si-design/PLAN.md task SI0; ARCHITECTURE section 6, AR-R-02 (e))
    "trader_safebox",
)

# Every package of the layout in ARCHITECTURE.md section 6 (placeholders, AR-A-02). Step 1b adds
# `trader.config` (the schema and loader have a package of their own: AR-R-02 (a)).
EXPECTED_PACKAGES = (
    *TOP_LEVEL_PACKAGES,
    "trader.config",
    "trader.store",
    "trader.bus",
    "trader.sys",
    "trader.marketdata",
    "trader.intel",
    "trader.risk",
    "trader.execution",
    "trader.recon",
    "trader.adapters",
    "trader.adapters.base",
    "trader.adapters.binance",
    "trader.adapters.paper",
    "trader.adapters.sim",
    "trader.agent",
    "trader.tools",
    "trader.learn",
    "trader.admin",
    "trader_harness.providers",
    "trader_harness.providers.claude",
    "trader_harness.providers.chatgpt",
    "trader_harness.providers.gemini",
    "trader_harness.providers.local",
    "trader_harness.supervisor",
)

TEST_DIRECTORIES = (
    "unit",
    "contract",
    "integration",
    "sim",
    "probes",
    "security",
    "soak",
    "architecture",
)

OWNER_RE = re.compile(r"Owner document:\s+\S")
PHASE_RE = re.compile(r"Filled in:.*Phase\s+\d+", re.DOTALL)


@pytest.mark.parametrize("name", EXPECTED_PACKAGES)
def test_package_imports_and_names_owner_document_and_phase(name: str) -> None:
    module = importlib.import_module(name)
    doc = module.__doc__
    assert doc, f"{name} has no module docstring"
    assert OWNER_RE.search(doc), f"{name}: docstring must name the owner document"
    assert PHASE_RE.search(doc), f"{name}: docstring must name the phase that fills it"


def test_every_source_directory_is_a_regular_package() -> None:
    """No implicit namespace package may hide a missing __init__.py."""
    missing = [
        directory.relative_to(SRC).as_posix()
        for directory in SRC.rglob("*")
        if directory.is_dir()
        and "__pycache__" not in directory.parts
        and not directory.name.endswith(".egg-info")
        and not (directory / "__init__.py").is_file()
    ]
    assert missing == []


def test_expected_packages_exist_and_no_stray_top_level_package() -> None:
    """A new top-level package must be added to the owner document and to this list first."""
    found = {
        init.parent.relative_to(SRC).as_posix().replace("/", ".")
        for init in SRC.rglob("__init__.py")
    }
    assert set(EXPECTED_PACKAGES) - found == set()
    assert {name for name in found if "." not in name} == set(TOP_LEVEL_PACKAGES)


@pytest.mark.parametrize("name", TOP_LEVEL_PACKAGES)
def test_top_level_package_is_typed(name: str) -> None:
    assert (SRC / name / "py.typed").is_file()


@pytest.mark.parametrize("name", TEST_DIRECTORIES)
def test_test_tree_directory_exists(name: str) -> None:
    assert (PROJECT_ROOT / "tests" / name / "__init__.py").is_file()


def test_directory_marker_is_applied_automatically(request: pytest.FixtureRequest) -> None:
    assert request.node.get_closest_marker("unit") is not None


@pytest.mark.parametrize(
    "relative",
    [
        "pyproject.toml",
        "requirements.lock",
        "requirements-dev.lock",
        "bootstrap.example.toml",
        ".gitignore",
        ".gitattributes",
        ".editorconfig",
        "config/settings",
        "scripts/lock.py",
        "deps/lock-manifest.json",
        "docs/evidence/step-1b/environment.md",
    ],
)
def test_scaffold_artifact_exists(relative: str) -> None:
    assert (PROJECT_ROOT / relative).exists()


def test_gitignore_keeps_secrets_data_and_environment_out_of_the_tree() -> None:
    lines = {
        line.strip()
        for line in (PROJECT_ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
    }
    required = {".venv/", ".cache/", ".env", "*.pem", "*.key", "*.db", "*.db-wal", "bootstrap.toml"}
    assert required <= lines


# --- what git itself ignores (SWSC-12: the lines above were claimed, not proven) ---------------
GIT_TIMEOUT_S = 60
# Names that must never reach a commit. Each is checked with `git check-ignore`.
MUST_BE_IGNORED = (
    "secrets.json", "secrets.toml", "secrets.yaml", "secrets.yml", "secret.txt", "secret.ini",
    "my_secrets_prod.json", "config/secrets.json", "api_keys.txt", "api_key.json", "apikey.txt",
    "binance-api-key.cfg", "binance_api_keys.csv", "token.txt", "tokens.txt", "token.json",
    "tokens.toml", "token_binance.json", "password.txt", "passwords.csv", "passwd.conf",
    "credentials.json", "credential.yml", "binance.secret", "wallet.keystore",
    "core.db.writer-lock", "data/core.db.writer-lock", ".env", ".env.local", "prod.env",
    "id_rsa", "server.pem", "exchange.key", "bootstrap.toml", "config/settings/local.toml",
    "config/settings/binance.local.toml", "secrets/anything.json", "core.db", "core.db-wal",
    "_wf/step-1b.js", ".claude/settings.local.json",
)  # fmt: skip
# Names that look sensitive but are source or documents: ignoring them would lose work silently.
MUST_NOT_BE_IGNORED = (
    "src/trader/config/secret_scan.py", "tests/unit/config/test_secret_scan.py",
    "src/trader/admin/secrets.py", "tests/unit/config/test_secret_scan.pyi",
    "docs/SECRET_HANDLING.md", "bootstrap.example.toml", "pyproject.toml",
    "deps/release-ages.json", "deps/lock-manifest.json", "requirements.lock",
    "config/settings/defaults.export.toml",
)  # fmt: skip
SOURCE_SUFFIXES = frozenset(
    {".py", ".pyi", ".md", ".toml", ".json", ".lock", ".txt", ".cfg", ".ini", ".yml", ".yaml"}
)
GENERATED_DIRECTORIES = frozenset(
    {
        ".venv",
        ".git",
        ".cache",
        "__pycache__",
        ".hypothesis",
        ".pytest_cache",
        ".import_linter_cache",
        "_wf",
    }
)
# Local state of a development tool that .gitignore ignores on purpose ("Claude Code local
# state"): Claude Code writes this file when the user allows a command for this project. It is the
# user's own permission file, neither product nor source; MUST_BE_IGNORED keeps it ignored.
LOCAL_TOOL_STATE = frozenset({".claude/settings.local.json"})


def _ignored_by_git(tmp_path: "Path", names: "Sequence[str]") -> set[str]:
    """The subset of ``names`` that the project's .gitignore ignores, asked of git itself.

    A scratch repository gets a copy of .gitignore, so the answer does not depend on the state of
    the project's own repository, on what is tracked, or on the user's global ignore file.
    """
    git = shutil.which("git")
    assert git is not None, "git is needed to check .gitignore (the project is a git repository)"
    repository = tmp_path / "repository"
    repository.mkdir()
    base = [
        git,
        "-c",
        f"core.excludesFile={tmp_path / 'no-global-excludes'}",
        "-C",
        str(repository),
    ]
    subprocess.run(
        [*base, "init", "--quiet"], check=True, capture_output=True, timeout=GIT_TIMEOUT_S
    )
    (repository / ".gitignore").write_bytes((PROJECT_ROOT / ".gitignore").read_bytes())
    # NUL-separated bytes both ways: text mode would turn LF into CR LF on Windows and git would
    # then look for paths that end in a carriage return.
    done = subprocess.run(
        [*base, "check-ignore", "--no-index", "--stdin", "-z"],
        input="\0".join(names).encode("utf-8") + b"\0",
        capture_output=True,
        check=False,
        timeout=GIT_TIMEOUT_S,
    )
    assert done.returncode in {0, 1}, done.stderr  # 1: none of the names is ignored
    return {item.decode("utf-8") for item in done.stdout.split(b"\0") if item}


def test_git_ignores_every_secret_key_and_runtime_file_name(tmp_path: "Path") -> None:
    ignored = _ignored_by_git(tmp_path, MUST_BE_IGNORED)
    assert sorted(set(MUST_BE_IGNORED) - ignored) == []


def test_git_does_not_ignore_source_files_with_a_secret_like_name(tmp_path: "Path") -> None:
    ignored = _ignored_by_git(tmp_path, MUST_NOT_BE_IGNORED)
    assert sorted(ignored) == []


def test_git_ignores_no_file_that_the_tree_holds_except_generated_ones(tmp_path: "Path") -> None:
    present: list[str] = []
    for directory, subdirectories, files in PROJECT_ROOT.walk():
        subdirectories[:] = [name for name in subdirectories if name not in GENERATED_DIRECTORIES]
        present += [
            (directory / name).relative_to(PROJECT_ROOT).as_posix()
            for name in files
            if (directory / name).suffix in SOURCE_SUFFIXES
        ]
    present = [name for name in present if name not in LOCAL_TOOL_STATE]
    assert present, "the walk found no source file"
    assert sorted(_ignored_by_git(tmp_path, present)) == []


def test_the_secret_name_check_can_fail(tmp_path: "Path") -> None:
    """A name that no rule covers is reported as not ignored (the check is not a rubber stamp)."""
    assert _ignored_by_git(tmp_path, ["notes.txt", "secrets.json"]) == {"secrets.json"}


def test_no_env_file_or_key_material_is_present_in_the_tree() -> None:
    suspicious = ("*.env", ".env", ".env.*", "*.pem", "*.key", "*.p12", "*.pfx", "id_ed25519*")
    pruned = {".venv", ".cache", ".git"}
    hits: list[Path] = []
    for directory, subdirectories, files in PROJECT_ROOT.walk():
        subdirectories[:] = [name for name in subdirectories if name not in pruned]
        hits += [
            directory / name
            for name in files
            if any(fnmatch.fnmatch(name, pattern) for pattern in suspicious)
        ]
    assert hits == []


# --- the listing of ARCHITECTURE.md section 6 itself (review finding F5) ---------------------
ARCHITECTURE = PROJECT_ROOT / "docs" / "ARCHITECTURE.md"
# Directories of the project root that are not part of the product layout: virtual environment,
# caches, version control, and the workflow scripts that built the documents (README RD-S-03).
NOT_PRODUCT_DIRECTORIES = frozenset({"_wf"})


def _section_6() -> str:
    text = ARCHITECTURE.read_text(encoding="utf-8")
    start = text.index("## 6. Repository layout")
    return text[start : text.index("\n## 7.", start)]


def _words(text: str) -> set[str]:
    return set(re.findall(r"[A-Za-z0-9_.\-]+", text))


def test_section_6_names_every_package_and_test_directory_of_the_tree() -> None:
    words = _words(_section_6())
    names = {package.rsplit(".", 1)[-1] for package in EXPECTED_PACKAGES} | set(TEST_DIRECTORIES)
    assert sorted(names - words) == []


def test_section_6_names_every_top_level_directory_and_file_of_the_tree() -> None:
    words = _words(_section_6())
    present = {
        entry.name
        for entry in PROJECT_ROOT.iterdir()
        if not entry.name.startswith(".") and entry.name not in NOT_PRODUCT_DIRECTORIES
    }
    assert sorted(name for name in present if name not in words and name != "__pycache__") == []


def test_section_6_records_where_config_lives_and_why_the_listing_differs() -> None:
    section = _section_6()
    assert "AR-R-02" in section
    assert "src/trader/config/" in section
    assert (SRC / "trader" / "config" / "__init__.py").is_file()
    assert "Sys, Config" not in section, "the listing still places Config under sys/"


def test_section_6_lists_the_lock_files_the_tree_holds() -> None:
    section = _section_6()
    for lock in sorted(PROJECT_ROOT.glob("requirements*.lock")):
        assert lock.name in section
    for group_lock in sorted((PROJECT_ROOT / "deps" / "locks").glob("*.lock")):
        assert group_lock.stem in section, f"the group {group_lock.stem} is not named in AR-R-02"
