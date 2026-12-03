# FROZEN: invariant
"""The boundary of the safe box: closure, contracts, MANIFEST and the frozen kinds (TW1-TW3).

Owner document: .cache/si-design/PLAN.md section 4.9 (the tripwires TW1 MANIFEST, TW2 CLOSURE and
TW3 CONTRACTS; "Frozen file kinds": this file is INVARIANT and "also asserts the kind tags and PIN
bindings"), section 5.1 law 5 (the safe-box rule) and task SI0.

* TW2 CLOSURE: every module of src/trader_safebox imports only itself, the standard-library
  allow-list below, ``cryptography`` and ``websockets``; read from the syntax trees, and again at
  run time in a fresh isolated interpreter (no ``trader*`` module and no other third-party module
  is loaded by importing every safe-box module). FN18 grants only the direct ``ctypes``
  import in ``process_guard.py`` for its fixed, zero-argument target hardening operation;
  ``ctypes`` remains outside the shared standard-library allow-list.
* TW3 CONTRACTS: pyproject.toml holds AR-SB-01, AR-SB-02 and AR-SB-03 with their pinned options
  and no ignored import.
* TW1 MANIFEST: src/trader_safebox/data/MANIFEST.toml lists exactly the safe-box files (the
  package, tests/safebox, tests/invariants and deps/locks/safebox.lock; MANIFEST itself excepted),
  each with its sha256, and exactly the rows of deps/locks/safebox.lock.
* Kind tags: every frozen file starts with ``# FROZEN: invariant`` or ``# FROZEN: pin <bound data
  path>``, its MANIFEST row has the same kind (and the same bound path), every file of
  tests/safebox/frozen is frozen, and a PIN's bound data is itself a MANIFEST file.

Self-contained: it reads files relative to its own path and imports no project test helper, so
it runs with tests/safebox/pytest.ini and ``--confcutdir`` as well as in the full suite.
"""

import ast
import configparser
import hashlib
import re
import subprocess
import sys
import tomllib
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
PACKAGE = "trader_safebox"
PACKAGE_DIR = ROOT / "src" / PACKAGE
MANIFEST = PACKAGE_DIR / "data" / "MANIFEST.toml"
PYPROJECT = ROOT / "pyproject.toml"
SAFEBOX_LOCK = ROOT / "deps" / "locks" / "safebox.lock"
FROZEN_DIR = ROOT / "tests" / "safebox" / "frozen"
TREES = ("src/trader_safebox", "tests/safebox", "tests/invariants")
SINGLE_FILES = ("deps/locks/safebox.lock",)
SKIPPED_PARTS = frozenset({"__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache"})
MANIFEST_PATH = "src/trader_safebox/data/MANIFEST.toml"
KINDS = frozenset({"FILE", "INVARIANT", "PIN"})
FROZEN_HEADER = re.compile(r"^# FROZEN: (?:(?P<invariant>invariant)|pin (?P<bound>\S+))$")

TRADER_PACKAGES = frozenset(
    {"trader", "trader_domain", "trader_harness", "trader_shim", "trader_ctl", "trader_dash",
     "trader_lab"}
)  # fmt: skip
THIRD_PARTY = frozenset({"cryptography", "websockets"})
LOCKED_DISTRIBUTIONS = frozenset({"cffi", "cryptography", "pycparser", "websockets"})
# The standard-library allow-list of the safe box (si-design 4.9 TW2). Absent on purpose: ctypes,
# pickle, marshal, shelve, importlib, multiprocessing, code, pdb, and every other module that
# loads code or reaches around the interpreter (the REACH_AROUND list of 4.9).
# FN18 grants ctypes only to process_guard.py; the other module imports stay closed.
STDLIB = frozenset(
    {
        "__future__", "abc", "asyncio", "base64", "binascii", "bisect", "collections",
        "contextlib", "copy", "dataclasses", "datetime", "decimal", "email", "enum", "errno",
        "fcntl", "fractions", "functools", "gc", "hashlib", "heapq", "hmac", "html", "http",
        "io", "ipaddress", "itertools", "json", "logging", "math", "operator", "os", "pathlib",
        "queue", "re", "resource", "secrets", "select", "selectors", "signal", "smtplib",
        "socket", "sqlite3", "ssl", "stat", "string", "struct", "subprocess", "sys",
        "tempfile", "textwrap", "threading", "time", "tomllib", "traceback", "types", "typing",
        "unicodedata", "urllib", "uuid", "warnings", "weakref", "zlib",
    }
)  # fmt: skip
DYNAMIC_IMPORTERS = frozenset({"__import__", "import_module"})
CHILD_TIMEOUT_S = 120


# --- TW2 CLOSURE ------------------------------------------------------------------------------


def _package_modules() -> list[Path]:
    return sorted(
        path for path in PACKAGE_DIR.rglob("*.py") if SKIPPED_PARTS.isdisjoint(path.parts)
    )


def _module_name(path: Path) -> str:
    parts = path.relative_to(PACKAGE_DIR.parent).with_suffix("").parts
    return ".".join(parts[:-1] if parts[-1] == "__init__" else parts)


def _imports(tree: ast.Module) -> list[tuple[int, str]]:
    found: list[tuple[int, str]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found += [(node.lineno, alias.name) for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            if node.level == 0 and node.module == "ctypes":
                found += [(node.lineno, f"ctypes.{alias.name}") for alias in node.names]
            else:
                found.append((node.lineno, "." if node.level else (node.module or "")))
        elif isinstance(node, ast.Call):
            called = node.func
            name = called.attr if isinstance(called, ast.Attribute) else getattr(called, "id", "")
            if name in DYNAMIC_IMPORTERS:
                found.append((node.lineno, f"<dynamic {name}>"))
    return found


def test_the_package_has_modules_to_check() -> None:
    names = {_module_name(path) for path in _package_modules()}
    assert {PACKAGE, f"{PACKAGE}.wire", f"{PACKAGE}.codes"} <= names


def _allowed_import(path: Path, name: str) -> bool:
    if name.split(".", 1)[0] in STDLIB | THIRD_PARTY | {PACKAGE}:
        return True
    return path == PACKAGE_DIR / "process_guard.py" and name == "ctypes"


def test_the_safe_box_imports_only_itself_the_stdlib_allow_list_and_its_lock() -> None:
    findings: list[str] = []
    for path in _package_modules():
        tree = ast.parse(path.read_bytes(), filename=str(path))
        findings += [
            f"{path.relative_to(ROOT).as_posix()}:{line} imports {name}"
            for line, name in _imports(tree)
            if not _allowed_import(path, name)
        ]
    assert findings == []


def test_fixed_process_guard_import_does_not_expand_the_shared_stdlib() -> None:
    assert "ctypes" not in STDLIB
    assert _allowed_import(PACKAGE_DIR / "process_guard.py", "ctypes")


def test_ctypes_stays_refused_for_every_other_safe_box_module() -> None:
    guard = PACKAGE_DIR / "process_guard.py"
    others = [path for path in _package_modules() if path != guard]
    assert others
    for path in [
        *others,
        PACKAGE_DIR / "other_guard.py",
        PACKAGE_DIR / "attestd" / "process_guard.py",
        PACKAGE_DIR / "process_guard" / "__init__.py",
    ]:
        assert not _allowed_import(path, "ctypes"), path


def test_fixed_guard_grant_preserves_other_forbidden_imports() -> None:
    guard = PACKAGE_DIR / "process_guard.py"
    for name in [
        *TRADER_PACKAGES,
        "ctypes.util",
        "_ctypes",
        "cffi",
        "importlib",
        "<dynamic __import__>",
        "<dynamic import_module>",
    ]:
        assert not _allowed_import(guard, name), name


def test_fixed_guard_grant_uses_collected_import_capabilities() -> None:
    guard = PACKAGE_DIR / "process_guard.py"
    for source, expected in [
        ("import ctypes", ["ctypes"]),
        ("from ctypes import util", ["ctypes.util"]),
        ("from ctypes import CDLL", ["ctypes.CDLL"]),
        ("from ctypes import *", ["ctypes.*"]),
        ("from ctypes import util as native", ["ctypes.util"]),
        ("from ctypes.util import find_library", ["ctypes.util"]),
        ("import ctypes.util", ["ctypes.util"]),
        ("import _ctypes", ["_ctypes"]),
        ("__import__('ctypes')", ["<dynamic __import__>"]),
        ("importlib.import_module('ctypes')", ["<dynamic import_module>"]),
    ]:
        names = [name for _, name in _imports(ast.parse(source))]
        assert names == expected
        assert all(_allowed_import(guard, name) for name in names) == (source == "import ctypes")
        assert not any(_allowed_import(PACKAGE_DIR / "bootstrap.py", name) for name in names)


def test_the_allow_lists_are_disjoint_from_the_trader_packages() -> None:
    assert not (STDLIB | THIRD_PARTY) & TRADER_PACKAGES
    assert set(sys.stdlib_module_names) >= STDLIB
    assert not THIRD_PARTY & set(sys.stdlib_module_names)


def _loaded_top_level_names(names: list[str]) -> set[str]:
    """Top-level names in ``sys.modules`` of a fresh ``python -I`` after importing ``names``."""
    code = (
        "import importlib, sys\n"
        f"for name in {names!r}:\n"
        "    importlib.import_module(name)\n"
        "print('\\n'.join(sorted(sys.modules)))\n"
    )
    compile(code, "<safebox-import-closure>", "exec")
    done = subprocess.run(
        [sys.executable, "-I", "-c", code],
        capture_output=True,
        text=True,
        encoding="utf-8",
        cwd=ROOT,
        check=False,
        timeout=CHILD_TIMEOUT_S,
    )
    assert done.returncode == 0, done.stderr
    return {name.split(".", 1)[0] for name in done.stdout.split()}


def test_importing_every_safe_box_module_loads_no_trader_and_no_other_package() -> None:
    # What the interpreter loads by itself (site, .pth hooks of the environment) is the baseline.
    baseline = _loaded_top_level_names([])
    loaded = _loaded_top_level_names(sorted(_module_name(path) for path in _package_modules()))
    assert PACKAGE in loaded
    assert loaded & TRADER_PACKAGES == set()
    added = loaded - baseline - THIRD_PARTY - {PACKAGE}
    # The standard library loads more of itself (dataclasses loads inspect, decimal loads
    # numbers); the allow-list binds the safe box's own imports (the test above), not those.
    assert sorted(added - set(sys.stdlib_module_names)) == []


# --- TW3 CONTRACTS ----------------------------------------------------------------------------


def _contracts() -> dict[str, dict[str, Any]]:
    with PYPROJECT.open("rb") as handle:
        linter = tomllib.load(handle)["tool"]["importlinter"]
    assert PACKAGE in linter["root_packages"]
    return {contract["id"]: contract for contract in linter["contracts"]}


def test_ar_sb_01_keeps_the_safe_box_off_every_trader_package() -> None:
    contract = _contracts()["AR-SB-01"]
    assert contract["type"] == "forbidden"
    assert contract["source_modules"] == [PACKAGE]
    assert set(contract["forbidden_modules"]) == TRADER_PACKAGES
    assert "ignore_imports" not in contract
    assert contract.get("allow_indirect_imports", False) is False


def test_ar_sb_02_keeps_every_trader_package_off_the_safe_box() -> None:
    contract = _contracts()["AR-SB-02"]
    assert contract["type"] == "forbidden"
    assert set(contract["source_modules"]) == TRADER_PACKAGES
    assert contract["forbidden_modules"] == [PACKAGE]
    # TMP-SB-L6 (si-design C29) does not exist yet: no import of the safe box is ignored.
    assert "ignore_imports" not in contract
    assert contract["allow_indirect_imports"] is False


def test_ar_sb_03_keeps_signing_and_mail_inside_the_safe_box() -> None:
    contract = _contracts()["AR-SB-03"]
    assert contract["type"] == "forbidden"
    assert {"cryptography", "smtplib"} <= set(contract["forbidden_modules"])
    sources = set(contract["source_modules"])
    assert PACKAGE not in sources
    assert {"trader_domain", "trader.execution", "trader.risk", "trader_dash"} <= sources
    assert "ignore_imports" not in contract


# --- TW1 MANIFEST and the frozen kinds ----------------------------------------------------------


def _manifest() -> dict[str, Any]:
    with MANIFEST.open("rb") as handle:
        document = tomllib.load(handle)
    assert document["format"] == 1
    return document


def _file_rows() -> dict[str, dict[str, str]]:
    rows: list[dict[str, str]] = _manifest()["file"]
    by_path: dict[str, dict[str, str]] = {}
    for row in rows:
        assert row["path"] not in by_path, row["path"]
        assert row["kind"] in KINDS, row
        assert ("bound" in row) == (row["kind"] == "PIN"), row
        by_path[row["path"]] = row
    return by_path


def _safe_box_files() -> set[str]:
    found = {
        path.relative_to(ROOT).as_posix()
        for tree in TREES
        for path in (ROOT / tree).rglob("*")
        if path.is_file()
        and SKIPPED_PARTS.isdisjoint(path.relative_to(ROOT).parts)
        and path.suffix != ".pyc"
    }
    return (found | set(SINGLE_FILES)) - {MANIFEST_PATH}


def _sha256(relative: str) -> str:
    return hashlib.sha256((ROOT / relative).read_bytes()).hexdigest()


def test_the_manifest_lists_exactly_the_safe_box_files() -> None:
    rows = _file_rows()
    on_disk = _safe_box_files()
    assert sorted(on_disk - set(rows)) == [], "files missing from MANIFEST.toml"
    assert sorted(set(rows) - on_disk) == [], "MANIFEST.toml rows without a file"


def test_every_safe_box_file_matches_its_manifest_sha256() -> None:
    wrong = {
        path: _sha256(path)
        for path, row in sorted(_file_rows().items())
        if (ROOT / path).is_file() and _sha256(path) != row["sha256"]
    }
    assert wrong == {}, "MANIFEST.toml sha256 differs (path: actual sha256)"


def _header(relative: str) -> re.Match[str] | None:
    with (ROOT / relative).open(encoding="utf-8") as handle:
        first = handle.readline().rstrip("\n")
    return FROZEN_HEADER.fullmatch(first)


def test_every_frozen_file_carries_the_kind_tag_of_its_manifest_row() -> None:
    for path, row in sorted(_file_rows().items()):
        header = _header(path) if path.endswith(".py") else None
        if row["kind"] == "FILE":
            assert header is None, f"{path}: a FROZEN header but MANIFEST kind FILE"
        elif row["kind"] == "INVARIANT":
            assert header is not None, f"{path}: no FROZEN header"
            assert header["invariant"], f"{path}: MANIFEST kind INVARIANT"
        else:
            assert header is not None, f"{path}: no FROZEN header"
            assert header["bound"] == row["bound"], f"{path}: MANIFEST kind PIN {row['bound']}"


def test_every_file_of_the_frozen_directory_is_frozen() -> None:
    rows = _file_rows()
    frozen = sorted(
        path.relative_to(ROOT).as_posix()
        for path in FROZEN_DIR.glob("*.py")
        if path.name != "__init__.py"
    )
    assert frozen, "the frozen directory holds no test"
    assert [path for path in frozen if rows[path]["kind"] == "FILE"] == []
    assert rows["tests/safebox/frozen/test_boundary.py"]["kind"] == "INVARIANT"


def test_every_pin_is_bound_to_a_manifest_data_file() -> None:
    rows = _file_rows()
    for path, row in rows.items():
        if row["kind"] == "PIN":
            assert row["bound"] in rows, path
            assert rows[row["bound"]]["kind"] == "FILE", path


def _lock_pins() -> dict[str, tuple[str, list[str]]]:
    logical = re.sub(r"\\\n\s*", " ", SAFEBOX_LOCK.read_text(encoding="utf-8"))
    pins: dict[str, tuple[str, list[str]]] = {}
    for line in logical.splitlines():
        match = re.fullmatch(r"(?P<name>[A-Za-z0-9._-]+)==(?P<version>\S+)(?P<rest>.*)", line)
        if match:
            hashes = re.findall(r"--hash=sha256:([0-9a-f]{64})", match["rest"])
            pins[match["name"].lower()] = (match["version"], sorted(hashes))
    return pins


def test_the_manifest_lock_rows_are_exactly_the_safe_box_lock() -> None:
    rows: list[dict[str, Any]] = _manifest()["lock"]
    manifest = {row["name"]: (row["version"], sorted(row["sha256"])) for row in rows}
    assert set(manifest) == LOCKED_DISTRIBUTIONS
    assert manifest == _lock_pins()


def test_both_frozen_suites_have_their_own_strict_ini() -> None:
    for suite in ("tests/safebox", "tests/invariants"):
        parser = configparser.ConfigParser()
        assert parser.read(ROOT / suite / "pytest.ini", encoding="utf-8")
        options = parser["pytest"]["addopts"].split()
        assert {"--strict-markers", "--strict-config", "--import-mode=importlib"} <= set(options)
