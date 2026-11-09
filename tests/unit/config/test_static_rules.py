"""Static tripwires over the configuration package: the code rules of Step 1b as tests.

These read the source of ``src/trader/config`` with ``ast`` and fail when a rule is broken:
no environment variable, no network, no YAML, explicit file encodings, no import-time side
effects, no mutable global state, no float for money, no module outside the package boundary.
"""

import ast
import tomllib
from pathlib import Path

import pytest

from tests.conftest import PROJECT_ROOT

PACKAGE = PROJECT_ROOT / "src" / "trader" / "config"
SOURCES = sorted(PACKAGE.glob("*.py"))

# Step 1b scope law: no network code, no credential handling, no provider CLI, no YAML.
BANNED_IMPORTS = frozenset(
    {
        "yaml", "ruamel", "pyyaml",  # DP-05: no settings.yaml, PyYAML excluded
        "socket", "ssl", "http", "urllib", "ftplib", "smtplib", "xmlrpc", "asyncio",  # network
        "httpx", "httpx2", "requests", "websockets", "aiohttp",  # network clients
        "subprocess", "multiprocessing",  # no provider CLI, no child process
        "winreg", "ctypes", "win32api", "win32cred", "keyring",  # no credential store
        "sqlite3", "sqlalchemy",  # reading rows is the Store's job
        "cryptography", "hashlib", "hmac", "secrets",  # no secret handling
        "tempfile", "shutil",  # the loader reads one file and writes nothing
    }
)  # fmt: skip
BANNED_PROJECT_IMPORTS = ("trader.store", "trader.adapters", "trader.agent", "trader.execution",
                          "trader.risk", "trader.admin", "trader.sys", "trader_harness",
                          "trader_dash", "trader_ctl", "trader_lab", "trader_shim")  # fmt: skip
MONEY_WORDS = (
    "price",
    "qty",
    "quantity",
    "amount",
    "balance",
    "pnl",
    "equity",
    "notional",
    "fee",
    "usd",
)


def parse(path: Path) -> ast.Module:
    return ast.parse(path.read_text(encoding="utf-8"), filename=str(path))


def test_the_package_has_sources_to_check() -> None:
    names = {path.name for path in SOURCES}
    assert {"registry.py", "keys.py", "bootstrap.py", "settings.py", "posture.py"} <= names


# E17 retained native history is a separate, finite role from the pure loader.
_NATIVE_HISTORY_BANNED = [
    "asyncio",
    "trader.risk.durable_repository",
    "trader.store.repos.configuration",
    "trader.store.runtime",
    "trader.risk.memory_store",
]
_NATIVE_HISTORY_IMPORTS = (
    "from __future__ import annotations",
    "import asyncio",
    "from typing import TYPE_CHECKING",
    "from trader.config.rows import ConfigRow",
    "from trader.config.settings import Settings, build_settings",
    "from trader.risk.durable_repository import DurableRiskRepository",
    (
        "from trader.store.repos.configuration import "
        "ConfigurationUnavailableError, NativeConfigurationRepository"
    ),
    "from trader.store.runtime import ExecutionStoreRuntime",
    "from trader_domain.risk_intent import RiskBook",
    "from trader_domain.risk_limits import RiskMethod",
)
_NATIVE_HISTORY_TYPE_IMPORT = "from trader.risk.memory_store import _Root"
_NATIVE_HISTORY_LOOP_GUARD = """
try:
    asyncio.get_running_loop()
except RuntimeError:
    pass
else:
    raise ConfigurationUnavailableError("CONFIGURATION_STARTUP_WORKER_REQUIRED")
"""


def native_history_contract_violations(tree: ast.Module) -> list[str]:
    """Positive E17 import/worker contract, not permission to perform I/O here."""
    violations: list[str] = []
    imports = [node for node in ast.walk(tree) if isinstance(node, ast.Import | ast.ImportFrom)]
    direct = [node for node in tree.body if isinstance(node, ast.Import | ast.ImportFrom)]
    type_blocks = [
        node
        for node in tree.body
        if isinstance(node, ast.If)
        and ast.dump(node.test) == ast.dump(ast.Name(id="TYPE_CHECKING", ctx=ast.Load()))
    ]
    expected_direct = [ast.parse(row).body[0] for row in _NATIVE_HISTORY_IMPORTS]
    expected_type = ast.parse(_NATIVE_HISTORY_TYPE_IMPORT).body[0]
    if [ast.dump(node) for node in direct] != [ast.dump(node) for node in expected_direct]:
        violations.append("exact module imports/names/no aliases required")
    if (
        len(type_blocks) != 1
        or type_blocks[0].orelse
        or len(type_blocks[0].body) != 1
        or ast.dump(type_blocks[0].body[0]) != ast.dump(expected_type)
        or len(imports) != len(expected_direct) + 1
    ):
        violations.append("only original TYPE-only _Root; no late imports")
    owners = [
        node
        for node in tree.body
        if isinstance(node, ast.ClassDef) and node.name == "NativeConfigurationOwner"
    ]
    constructors = [
        node
        for owner in owners
        for node in owner.body
        if isinstance(node, ast.FunctionDef) and node.name == "__init__"
    ]
    expected_guard = ast.parse(_NATIVE_HISTORY_LOOP_GUARD).body[0]
    guards = [
        node
        for ctor in constructors
        for node in ctor.body
        if isinstance(node, ast.Try) and ast.dump(node) == ast.dump(expected_guard)
    ]
    # One exact name/attribute occurrence closes aliasing, task creation and
    # additional event-loop/network uses, even outside the constructor.
    asyncio_names = [
        node for node in ast.walk(tree) if isinstance(node, ast.Name) and node.id == "asyncio"
    ]
    guard_at_original_position = (
        len(constructors) == 1
        and len(constructors[0].body) > 1
        and ast.dump(constructors[0].body[1]) == ast.dump(expected_guard)
    )
    if (
        len(owners) != 1
        or len(constructors) != 1
        or len(guards) != 1
        or len(asyncio_names) != 1
        or not guard_at_original_position
    ):
        violations.append("sole original failure-only constructor loop guard required")
    if any(
        isinstance(node, ast.Call)
        and (
            (
                isinstance(node.func, ast.Name)
                and node.func.id in {"__import__", "eval", "exec", "compile"}
            )
            or (isinstance(node.func, ast.Attribute) and node.func.attr == "import_module")
        )
        for node in ast.walk(tree)
    ):
        violations.append("dynamic imports/execution forbidden")
    return violations


@pytest.mark.parametrize("path", SOURCES, ids=lambda p: p.name)
def test_no_banned_import(path: Path) -> None:
    tree = parse(path)
    banned: list[str] = []
    for node in ast.walk(tree):
        names: list[str] = []
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            names = [node.module]
        banned.extend(
            name
            for name in names
            if name.split(".")[0] in BANNED_IMPORTS or name.startswith(BANNED_PROJECT_IMPORTS)
        )
    native_history = path.name == "native_runtime.py"
    expected = _NATIVE_HISTORY_BANNED if native_history else []
    assert banned == expected
    assert (native_history_contract_violations(tree) if native_history else []) == []


@pytest.mark.parametrize("path", SOURCES, ids=lambda p: p.name)
def test_the_environment_is_never_read(path: Path) -> None:
    """Nothing outside the rows may select a value: no ``os.environ``, no ``getenv``."""
    offenders = [
        ast.unparse(node)
        for node in ast.walk(parse(path))
        if (isinstance(node, ast.Attribute) and node.attr in {"environ", "getenv", "environb"})
        or (isinstance(node, ast.Name) and node.id in {"environ", "getenv"})
    ]
    assert offenders == []


@pytest.mark.parametrize("path", SOURCES, ids=lambda p: p.name)
def test_every_text_file_access_names_its_encoding(path: Path) -> None:
    """The Windows default is cp1256 and PYTHONUTF8 is unset: no implicit encoding anywhere."""
    offenders: list[str] = []
    for node in ast.walk(parse(path)):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        name = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")
        if name in {"open", "read_text", "write_text"} and not any(
            keyword.arg == "encoding" for keyword in node.keywords
        ):
            offenders.append(f"{path.name}:{node.lineno} {name}")
    assert offenders == []


@pytest.mark.parametrize("path", SOURCES, ids=lambda p: p.name)
def test_decoding_names_its_codec(path: Path) -> None:
    offenders = [
        f"{path.name}:{node.lineno}"
        for node in ast.walk(parse(path))
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr in {"decode", "encode"}
        and not node.args
        and not any(keyword.arg == "encoding" for keyword in node.keywords)
    ]
    assert offenders == []


@pytest.mark.parametrize("path", SOURCES, ids=lambda p: p.name)
def test_no_import_time_side_effects(path: Path) -> None:
    """Module level holds imports, definitions, constants and a ``__main__`` guard only."""
    offenders: list[str] = []
    for node in parse(path).body:
        if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant):
            continue  # the module docstring
        if isinstance(node, ast.If) and ast.unparse(node.test) in {
            "__name__ == '__main__'",
            "TYPE_CHECKING",
        }:
            continue
        allowed = (
            ast.Import, ast.ImportFrom, ast.FunctionDef, ast.ClassDef, ast.Assign, ast.AnnAssign,
        )  # fmt: skip
        if not isinstance(node, allowed) and not _is_type_alias(node):
            offenders.append(f"{path.name}:{node.lineno} {type(node).__name__}")
    assert offenders == []


def _is_type_alias(node: ast.stmt) -> bool:
    return type(node).__name__ == "TypeAlias"


MUTABLE_LITERALS = (ast.List, ast.Dict, ast.Set, ast.ListComp, ast.DictComp, ast.SetComp)
MUTABLE_CALLS = frozenset({"list", "dict", "set", "defaultdict", "OrderedDict", "Counter", "deque"})


@pytest.mark.parametrize("path", SOURCES, ids=lambda p: p.name)
def test_no_mutable_global_state(path: Path) -> None:
    offenders: list[str] = []
    for node in parse(path).body:
        if not isinstance(node, ast.Assign | ast.AnnAssign) or node.value is None:
            continue
        value = node.value
        builds_mutable = isinstance(value, MUTABLE_LITERALS) or (
            isinstance(value, ast.Call)
            and isinstance(value.func, ast.Name)
            and value.func.id in MUTABLE_CALLS
        )
        if builds_mutable:
            offenders.append(f"{path.name}:{node.lineno}")
    assert offenders == []


@pytest.mark.parametrize("path", SOURCES, ids=lambda p: p.name)
def test_no_float_for_money_or_quantities(path: Path) -> None:
    """Money and quantities are Decimal (code rule): no float on a money-like name."""
    offenders: list[str] = []
    annotation: ast.expr | None
    for node in ast.walk(parse(path)):
        if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            name, annotation = node.target.id, node.annotation
        elif isinstance(node, ast.arg):
            name, annotation = node.arg, node.annotation
        else:
            continue
        is_float = annotation is not None and "float" in ast.unparse(annotation)
        if is_float and any(word in name.lower() for word in MONEY_WORDS):
            offenders.append(f"{path.name}:{node.lineno} {name}")
    assert offenders == []


def test_the_only_float_key_is_a_ratio_not_money() -> None:
    from trader.config.keys import default_registry  # noqa: PLC0415

    floaty = [key.name for key in default_registry().keys if "float" in str(key.annotation).lower()]
    # GL 0.5: "ratios, probabilities and scores are floats"; every one of these is a fraction.
    assert floaty == [
        "sec.gov.max_loosen_step_fraction",
        "rate.ip_weight_fraction",  # BX-CFG-14, Phase 2
        "rate.order_fraction",  # BX-CFG-14, Phase 2
        "data.global_warn_frac",  # MI-Q08, Phase 3 (task T9): the stale share that degrades
        "data.global_stale_frac",  # MI-Q08: the stale share that declares a feed fault
        "data.candle_vol_tol_frac",  # MI-D03: a volume tolerance as a fraction
    ]
    assert all(name.endswith(("_fraction", "_frac")) for name in floaty)


def test_the_package_never_reads_a_clock() -> None:
    """Time is an integer ts_utc_ns supplied by the caller; this package holds no clock."""
    for path in SOURCES:
        text = path.read_text(encoding="utf-8")
        for needle in ("datetime", "time.time", "monotonic", "perf_counter", "sleep("):
            assert needle not in text, f"{path.name} mentions {needle}"


# --- the YAML decision (DP-05) -----------------------------------------------------------------
def test_no_yaml_parser_is_declared_locked_or_present_in_the_configuration_tree() -> None:
    project = tomllib.loads((PROJECT_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    declared = [
        *project["project"]["dependencies"],
        *[spec for group in project["project"]["optional-dependencies"].values() for spec in group],
    ]
    assert [spec for spec in declared if "yaml" in spec.lower() or "ruamel" in spec.lower()] == []
    for lock in (PROJECT_ROOT / "requirements.lock", PROJECT_ROOT / "requirements-dev.lock"):
        text = lock.read_text(encoding="utf-8").lower()
        assert "pyyaml" not in text
        assert "ruamel" not in text
    leftovers = [
        path.relative_to(PROJECT_ROOT).as_posix()
        for path in (PROJECT_ROOT / "config").rglob("*")
        if path.suffix.lower() in {".yaml", ".yml"}
    ]
    assert leftovers == []


def test_the_only_file_reader_is_the_bootstrap_loader() -> None:
    """The one file read at start is bootstrap.toml, through ``tomllib`` (DP-05)."""
    readers = [
        path.name
        for path in SOURCES
        if any(
            isinstance(node, ast.Attribute) and node.attr in {"read_bytes", "read_text"}
            for node in ast.walk(parse(path))
        )
    ]
    assert readers == ["bootstrap.py"]
    assert "tomllib" in (PACKAGE / "bootstrap.py").read_text(encoding="utf-8")
