"""L7: executable Windows runtime dependencies stay out of the Linux product.

Development sync/build/OpenSSH and browser encoding support remain legitimate. Ban tables,
negative fixture strings and historical docs are data, so this guard inspects actual AST use
rather than erasing every occurrence of a platform word. No filename grants a backend exception.
"""

import ast
import tomllib

import pytest

from tests.architecture.rules.imports import collect_imports
from tests.conftest import PROJECT_ROOT

CREDENTIAL_BACKENDS = frozenset({"win32cred", "win32crypt", "pywintypes"})
WINDOWS_API_MODULES = CREDENTIAL_BACKENDS | {"msvcrt", "_winapi", "winreg"}
RETIRED_BACKEND = "trader.admin.vault.windows"
RETIRED_TYPES = frozenset({"WindowsVault", "Win32CredentialBackend", "DpapiFileStore"})
RETIRED_MARKERS = frozenset({"windows_only", "windows_credman"})
PLATFORM_OPERANDS = frozenset({"sys.platform", "os.name", "platform.system()"})
WINDOWS_VALUES = frozenset({"nt", "win32", "cygwin", "Windows"})
WINDOWS_APIS = frozenset(
    {
        "ctypes.windll",
        "ctypes.wintypes",
        "ctypes.WinDLL",
        "os.O_BINARY",
        "st_file_attributes",
    }
)
DYNAMIC_LOADERS = frozenset({"__import__", "importlib.import_module"})
WINDOWS_EXECUTABLES = frozenset({"powershell", "powershell.exe", "pwsh.exe", "cmd.exe"})


# The guard observes only these exact sinks and their receiver prefixes. All
# other paths have the same irrelevant meaning; retaining arbitrary strings
# through cyclic aliases creates an unbounded language, not extra evidence.
_OTHER_ORIGIN = "<unrelated-origin>"
_MARKER_DESCENDANT = "pytest.mark.*"
_OBSERVED_ORIGINS = (
    WINDOWS_APIS
    | PLATFORM_OPERANDS
    | DYNAMIC_LOADERS
    | {"getattr", "pytest.mark"}
    | {
        f"{platform}.{method}"
        for platform in PLATFORM_OPERANDS
        for method in ("startswith", "endswith")
    }
)
_ORIGIN_PREFIXES = frozenset(
    prefix
    for origin in _OBSERVED_ORIGINS
    for index in range(1, len(origin.split(".")) + 1)
    for dotted in (".".join(origin.split(".")[:index]),)
    for prefix in (dotted, dotted.removesuffix("()"))
)


def _project_origin(origin: str) -> str:
    """Finite observation lattice; divergence cannot regain a receiver prefix."""
    if origin in _ORIGIN_PREFIXES:
        return origin
    if origin.startswith("pytest.mark."):
        return _MARKER_DESCENDANT
    return _OTHER_ORIGIN


def _origins(node: ast.AST, bindings: dict[str, set[str]]) -> set[str]:
    if isinstance(node, ast.Name):
        return bindings.get(node.id, {_project_origin(node.id)})
    if isinstance(node, ast.Attribute):
        return {_project_origin(f"{base}.{node.attr}") for base in _origins(node.value, bindings)}
    if isinstance(node, ast.Call):
        return {_project_origin(f"{base}()") for base in _origins(node.func, bindings)}
    return set()


def _bindings(tree: ast.Module) -> dict[str, set[str]]:
    """Join finite relevant origins until stable, including self/mutual aliases."""
    found: dict[str, set[str]] = {}
    assignments: list[tuple[str, ast.expr]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                top = alias.name.split(".")[0]
                found.setdefault(alias.asname or top, set()).add(
                    _project_origin(alias.name if alias.asname else top)
                )
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            for alias in node.names:
                found.setdefault(alias.asname or alias.name, set()).add(
                    _project_origin(f"{node.module}.{alias.name}")
                )
        elif isinstance(node, ast.Assign):
            assignments.extend(
                (target.id, node.value) for target in node.targets if isinstance(target, ast.Name)
            )
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.value:
            assignments.append((node.target.id, node.value))
    while True:
        changed = False
        for name, value in assignments:
            origins = _origins(value, found)
            before = set(found.get(name, set()))
            found.setdefault(name, set()).update(origins)
            changed |= before != found[name]
        if not changed:
            break
    return found


def _module_is_banned(module: str, *, product: bool) -> bool:
    top = module.partition(".")[0]
    names = WINDOWS_API_MODULES if product else CREDENTIAL_BACKENDS
    return (
        top in names
        or (product and top.startswith("win32"))
        or module == RETIRED_BACKEND
        or module.startswith(f"{RETIRED_BACKEND}.")
    )


def _has_windows_literal(node: ast.AST) -> bool:
    if isinstance(node, ast.Constant):
        return isinstance(node.value, str) and node.value in WINDOWS_VALUES
    if isinstance(node, (ast.Tuple, ast.List, ast.Set)):
        return any(_has_windows_literal(value) for value in node.elts)
    return False


def _windows_comparison(node: ast.Compare, bindings: dict[str, set[str]]) -> bool:
    operands = [node.left, *node.comparators]
    return any(_origins(value, bindings) & PLATFORM_OPERANDS for value in operands) and any(
        _has_windows_literal(value) for value in operands
    )


def _windows_call(node: ast.Call, bindings: dict[str, set[str]]) -> bool:
    origins = _origins(node.func, bindings)
    first = node.args[0] if node.args else None
    if not isinstance(first, ast.Constant) or not isinstance(first.value, str):
        return False
    return any(
        name in {f"{platform}.startswith", f"{platform}.endswith"}
        for name in origins
        for platform in PLATFORM_OPERANDS
    ) and first.value.lower().startswith(("win", "cygwin"))


def _retired_marker(node: ast.AST, bindings: dict[str, set[str]]) -> str | None:
    if (
        isinstance(node, ast.Attribute)
        and node.attr in RETIRED_MARKERS
        and any(name.startswith("pytest.mark.") for name in _origins(node, bindings))
    ):
        return node.attr
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.args:
        first = node.args[0]
        if (
            node.func.attr in {"get_closest_marker", "add_marker"}
            and isinstance(first, ast.Constant)
            and isinstance(first.value, str)
            and first.value in RETIRED_MARKERS
        ):
            return first.value
    if (
        isinstance(node, ast.Call)
        and _origins(node.func, bindings) == {"getattr"}
        and len(node.args) >= 2
        and "pytest.mark" in _origins(node.args[0], bindings)
    ):
        marker = node.args[1]
        if isinstance(marker, ast.Constant) and marker.value in RETIRED_MARKERS:
            return str(marker.value)
    return None


def _shared_uses(node: ast.AST, bindings: dict[str, set[str]], *, product: bool) -> list[str]:
    findings: list[str] = []
    if isinstance(node, ast.Call) and _origins(node.func, bindings) & DYNAMIC_LOADERS:
        first = node.args[0] if node.args else None
        if (
            isinstance(first, ast.Constant)
            and isinstance(first.value, str)
            and _module_is_banned(first.value, product=product)
        ):
            findings.append(f"{node.lineno}: imports {first.value}")
    if isinstance(node, ast.ClassDef) and node.name in RETIRED_TYPES:
        findings.append(f"{node.lineno}: retired backend {node.name}")
    if isinstance(node, ast.Name) and node.id in RETIRED_TYPES:
        findings.append(f"{node.lineno}: retired backend {node.id}")
    marker = _retired_marker(node, bindings)
    if marker is not None:
        assert isinstance(node, (ast.Attribute, ast.Call))
        findings.append(f"{node.lineno}: retired marker {marker}")
    return findings


def _windows_match(node: ast.Match, bindings: dict[str, set[str]]) -> bool:
    if not _origins(node.subject, bindings) & PLATFORM_OPERANDS:
        return False
    return any(
        isinstance(pattern, ast.MatchValue)
        and isinstance(pattern.value, ast.Constant)
        and pattern.value.value in WINDOWS_VALUES
        for case in node.cases
        for pattern in ast.walk(case.pattern)
    )


def _windows_executable(node: ast.Call) -> bool:
    first = node.args[0] if node.args else None
    if isinstance(first, (ast.List, ast.Tuple)) and first.elts:
        first = first.elts[0]
    return (
        isinstance(first, ast.Constant)
        and isinstance(first.value, str)
        and first.value.replace("\\", "/").rsplit("/", 1)[-1].lower() in WINDOWS_EXECUTABLES
    )


def _product_uses(node: ast.AST, bindings: dict[str, set[str]]) -> list[str]:
    findings: list[str] = []
    if isinstance(node, (ast.Name, ast.Attribute)) and (
        _origins(node, bindings) & WINDOWS_APIS
        or (isinstance(node, ast.Attribute) and node.attr == "st_file_attributes")
    ):
        findings.append(f"{node.lineno}: Windows API")
    if (
        isinstance(node, ast.ImportFrom)
        and node.module == "ctypes"
        and any(alias.name in {"windll", "wintypes", "WinDLL"} for alias in node.names)
    ):
        findings.append(f"{node.lineno}: Windows API")
    if isinstance(node, ast.Compare) and _windows_comparison(node, bindings):
        findings.append(f"{node.lineno}: Windows runtime branch")
    if isinstance(node, ast.Match) and _windows_match(node, bindings):
        findings.append(f"{node.lineno}: Windows runtime match")
    if isinstance(node, ast.Call) and _windows_call(node, bindings):
        findings.append(f"{node.lineno}: Windows runtime branch")
    if isinstance(node, ast.Call) and _windows_executable(node):
        findings.append(f"{node.lineno}: Windows runtime executable")
    return findings


def windows_uses(source: str, *, product: bool) -> list[str]:
    """Inspect concrete code; unresolved dynamic imports retain the separate SCOPE guard."""
    tree = ast.parse(source)
    bindings = _bindings(tree)
    imports, _unresolved = collect_imports(tree)
    findings = {
        f"{item.line}: imports {item.module}"
        for item in imports
        if _module_is_banned(item.module, product=product)
    }
    for node in ast.walk(tree):
        findings.update(_shared_uses(node, bindings, product=product))
        if product:
            findings.update(_product_uses(node, bindings))
    return sorted(findings)


def test_product_and_actual_test_tool_code_has_no_windows_runtime_backend() -> None:
    assert not (PROJECT_ROOT / "src/trader/admin/vault/windows.py").exists()
    found: dict[str, list[str]] = {}
    for directory in ("src", "tests", "scripts", "tools"):
        root = PROJECT_ROOT / directory
        for path in sorted(root.rglob("*.py")):
            uses = windows_uses(path.read_text(encoding="utf-8"), product=directory == "src")
            if uses:
                found[path.relative_to(PROJECT_ROOT).as_posix()] = uses
    assert found == {}


def test_the_retired_windows_pytest_markers_are_not_registered() -> None:
    data = tomllib.loads((PROJECT_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    markers = data["tool"]["pytest"]["ini_options"]["markers"]
    names = {marker.split(":", 1)[0].strip() for marker in markers}
    assert names.isdisjoint(RETIRED_MARKERS)


@pytest.mark.parametrize(
    "source",
    [
        "import win32cred\n",
        (
            "def leak():\n"
            "    from win32crypt import CryptUnprotectData as decrypt\n"
            "    return decrypt\n"
        ),
        "import importlib as loader\nloader.import_module('win32cred')\n",
        "import sys as host\nif host.platform == 'win32':\n    start()\n",
        "from os import name as host\nmatch host:\n    case 'nt':\n        start()\n",
        (
            "import sys\nplatform_alias = sys.platform\n"
            "if platform_alias.startswith('win'):\n    start()\n"
        ),
        "from ctypes import windll as native\nnative.crypt32\n",
        "import os\nflags = os.O_BINARY\n",
        "from os import O_BINARY as flag\nflags = flag\n",
        "value = stat.st_file_attributes\n",
        "launch(['powershell.exe', 'command'])\n",
    ],
)
def test_windows_runtime_guard_rejects_actual_imports_aliases_branches_and_apis(
    source: str,
) -> None:
    assert windows_uses(source, product=True)


@pytest.mark.parametrize(
    "source",
    [
        "from trader.admin.vault.windows import WindowsVault\n",
        "import pytest as check\n@check.mark.windows_credman\ndef test_old(): pass\n",
        "from pytest import mark as marker\n@marker.windows_only\ndef test_old(): pass\n",
        "request.node.get_closest_marker('windows_credman')\n",
        "class WindowsVault: pass\n",
    ],
)
def test_development_filename_never_exempts_a_backend_or_retired_marker(source: str) -> None:
    assert windows_uses(source, product=False)


@pytest.mark.parametrize(
    "source",
    [
        (
            "if sys.platform != 'linux' or os.name != 'posix':\n"
            "    raise RuntimeError('Linux required')\n"
        ),
        "native = sys.platform == 'linux' and os.name == 'posix'\n",
        "fixture = {'leak.py': 'import win32crypt\\n'}\n",
        "WINDOWS_ONLY_NAMES = {'pywin32', 'pywin32-ctypes'}\n",
        'message = "Windows client public-key output encoding"\n',
    ],
)
def test_linux_guards_and_negative_fixture_data_are_preserved(source: str) -> None:
    assert windows_uses(source, product=True) == []


def test_development_platform_selection_is_permitted_without_any_filename_grant() -> None:
    source = "import os\nif os.name == 'nt':\n    client = 'System32/OpenSSH/ssh.exe'\n"
    assert windows_uses(source, product=False) == []
    assert windows_uses(source, product=True)
    assert windows_uses(source + "import win32cred\n", product=False)


@pytest.mark.parametrize(
    "source",
    [
        "import win32api\n",
        "import win32api as native\nnative.GetCurrentProcess()\n",
        "import win32process\nimport win32job\n",
        "from win32com.client import Dispatch as native\n",
        "def delayed():\n    import win32security as native\n    return native\n",
        "import importlib as loader\nloader.import_module('win32api')\n",
        "__import__('win32process')\n",
    ],
)
def test_product_win32_family_is_banned_but_noncredential_development_use_is_not(
    source: str,
) -> None:
    assert windows_uses(source, product=True)
    assert windows_uses(source, product=False) == []


@pytest.mark.parametrize(
    "values", ["('win32', 'cygwin')", "['linux', 'win32']", "{'linux', 'cygwin'}"]
)
def test_product_windows_literal_membership_branch_is_not_a_platform_escape(values: str) -> None:
    source = f"import sys as host\nif host.platform in {values}:\n    start()\n"
    assert windows_uses(source, product=True)
    assert windows_uses(source, product=False) == []


@pytest.mark.parametrize(
    "source",
    [
        "import ctypes\nctypes.WinDLL('kernel32')\n",
        "import ctypes as native\nnative.WinDLL('kernel32')\n",
        "from ctypes import WinDLL\nWinDLL('kernel32')\n",
        "from ctypes import WinDLL as load\nload('kernel32')\n",
        "def delayed():\n    from ctypes import WinDLL as load\n    return load('kernel32')\n",
    ],
)
def test_product_windll_construction_direct_and_alias_forms_are_rejected(source: str) -> None:
    assert windows_uses(source, product=True)
    assert windows_uses(source, product=False) == []


@pytest.mark.parametrize(
    "source",
    [
        "import ctypes\nlibc = ctypes.CDLL(None, use_errno=True)\nlibc.prctl(4, 0, 0, 0, 0)\n",
        "from ctypes import CDLL as load\nlibc = load(None)\nlibc.prctl(4, 0)\n",
        "import ctypes\nvalue = ctypes.WinDLL_near\n",
        "import custom_win32api\nimport mywin32api\n",
        "import sys\nif sys.platform in ('linux', 'darwin'):\n    enforce()\n",
        "fixture = \"if sys.platform in ('win32', 'cygwin'): start()\"\n",
        "bans = {'win32api', 'win32cred', 'ctypes.WinDLL'}\n",
    ],
)
def test_linux_ctypes_near_prefixes_and_nonexecuted_ban_fixtures_remain_permitted(
    source: str,
) -> None:
    assert windows_uses(source, product=True) == []
    assert windows_uses(source, product=False) == []


@pytest.mark.parametrize(
    "source", ["import win32cred as native\n", "from win32crypt import CryptUnprotectData\n"]
)
def test_development_mode_keeps_credential_bans_despite_win32_tooling_permission(
    source: str,
) -> None:
    assert windows_uses(source, product=True)
    assert windows_uses(source, product=False)


@pytest.mark.parametrize(
    "source",
    [
        "alias = alias.member\n",
        "left = right.branch\nright = left.leaf\n",
        "callback = callback()\n",
        "alias = seed\n" + "alias = alias.left\nalias = alias.right\n" * 32,
    ],
)
def test_cyclic_alias_paths_reach_a_finite_non_windows_fixed_point(source: str) -> None:
    assert windows_uses(source, product=True) == []
    assert windows_uses(source, product=False) == []


@pytest.mark.parametrize(
    "source",
    [
        "import ctypes as native\nnative = native.child\nnative.WinDLL('kernel32')\n",
        "import ctypes\nleft = right\nright = left\nright = ctypes\nleft.WinDLL('kernel32')\n",
        "import sys\nhost = sys\nhost = host.child\nif host.platform == 'win32': start()\n",
        "import os\nleft = right\nright = left\nright = os\nif left.name in ('nt',): start()\n",
        (
            "import importlib\nloader = importlib\nloader = loader.child\n"
            "loader.import_module('win32cred')\n"
        ),
        (
            "import pytest\nmarker = pytest.mark.custom\nmarker = marker.tail\n"
            "@marker.windows_only\ndef test_old(): pass\n"
        ),
        "from ctypes import WinDLL\nload = load()\nload = WinDLL\nload('kernel32')\n",
    ],
)
def test_cyclic_alias_join_never_erases_a_reachable_windows_sink(source: str) -> None:
    assert windows_uses(source, product=True)


def test_finite_alias_projection_has_no_arbitrary_chain_length_cutoff() -> None:
    # Reversed declarations need a real fixed point; no iteration cap donates a pass.
    lines = ["import ctypes", "alias_0 = ctypes"]
    lines.extend(f"alias_{index} = alias_{index - 1}" for index in range(256, 0, -1))
    lines.append("alias_256.WinDLL('kernel32')")
    assert windows_uses("\n".join(lines), product=True)
