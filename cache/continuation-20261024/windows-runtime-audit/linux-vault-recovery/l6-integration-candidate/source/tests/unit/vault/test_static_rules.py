"""Static guards on the Vault package: what its source may and may not contain.

Each guard is an AST scan with a function that takes source text, so the tests at the end can show
that the scan really fails on a violating snippet.
"""

import ast
from pathlib import Path

import pytest

from tests.conftest import PROJECT_ROOT

SRC = PROJECT_ROOT / "src"
PACKAGE = SRC / "trader" / "admin" / "vault"
WINDOWS_MODULE = "windows.py"
LINUX_FILE_MODULE = "filevault.py"
LINUX_MIGRATED_DOCS = frozenset(
    {
        "fileformat.py",
        "vaultkey.py",
        "filevault.py",
        "process_guard.py",
        "production.py",
        "vault_commands.py",
        "__main__.py",
        "console.py",
    }
)

NETWORK_AND_PROCESS_MODULES = frozenset(
    {
        "socket", "ssl", "http", "urllib.request", "urllib.error", "httpx", "httpx2", "httpcore",
        "requests", "aiohttp", "websockets", "ftplib", "smtplib", "subprocess", "multiprocessing",
        "asyncio.subprocess", "webbrowser", "xmlrpc",
    }
)  # fmt: skip
FILE_WRITE_CALLS = frozenset({"open", "write_text", "write_bytes", "touch", "mkdir"})
ENVIRONMENT_READS = frozenset({"os.getenv", "os.environ"})


def package_files() -> list[Path]:
    return sorted(path for path in PACKAGE.rglob("*.py"))


def imported_modules(source: str) -> set[str]:
    modules: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            modules.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            modules.add(node.module)
            modules.update(f"{node.module}.{alias.name}" for alias in node.names)
    return modules


def banned_imports(source: str) -> set[str]:
    return {
        module
        for module in imported_modules(source)
        if any(module == b or module.startswith(f"{b}.") for b in NETWORK_AND_PROCESS_MODULES)
    }


def call_names(source: str) -> list[str]:
    """The last name of every call: ``a.b.write_bytes(x)`` gives ``write_bytes``."""
    names: list[str] = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name):
                names.append(node.func.id)
            elif isinstance(node.func, ast.Attribute):
                names.append(node.func.attr)
    return names


def private_bytes_calls(source: str) -> list[ast.Call]:
    return [
        node
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "private_bytes"
    ]


def environment_reads(source: str) -> list[str]:
    found: list[str] = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
            dotted = f"{node.value.id}.{node.attr}"
            if dotted in ENVIRONMENT_READS:
                found.append(dotted)
    return found


def encodings_of_private_bytes(source: str) -> list[str]:
    encodings: list[str] = []
    for call in private_bytes_calls(source):
        first = call.args[0] if call.args else None
        encodings.append(ast.unparse(first) if first is not None else "<keyword>")
    return encodings


# -- the guards on the real package ----------------------------------------------------------


def test_the_scan_sees_the_package() -> None:
    names = {path.name for path in package_files()}
    assert {"secret.py", "vault.py", "windows.py", "keypairs.py", "commands.py"} <= names


def test_only_the_windows_module_imports_the_credential_manager_apis() -> None:
    importers = {
        path.name
        for path in (SRC / "trader").rglob("*.py")
        if imported_modules(path.read_text(encoding="utf-8")) & {"win32cred", "win32crypt"}
    }
    assert importers <= {WINDOWS_MODULE}, "AR-B-01-VAULT: only trader.admin may import win32cred"
    assert importers == {WINDOWS_MODULE}


def test_no_module_of_the_package_touches_the_network_or_starts_a_process() -> None:
    found = {
        path.name: banned_imports(path.read_text(encoding="utf-8")) for path in package_files()
    }
    assert {name: modules for name, modules in found.items() if modules} == {}


def test_nothing_in_the_package_prints() -> None:
    for path in package_files():
        assert "print" not in call_names(path.read_text(encoding="utf-8")), path.name


def test_only_the_dpapi_store_writes_files() -> None:
    # Retain the original Windows rule; the new descriptor writer has its own exact fence below.
    writers = {
        path.name
        for path in package_files()
        if path.name != LINUX_FILE_MODULE
        and set(call_names(path.read_text(encoding="utf-8"))) & FILE_WRITE_CALLS
    }
    assert writers == {WINDOWS_MODULE}
    windows = ast.parse((PACKAGE / WINDOWS_MODULE).read_text(encoding="utf-8"))
    store = next(
        node
        for node in ast.walk(windows)
        if isinstance(node, ast.ClassDef) and node.name == "DpapiFileStore"
    )
    outside = [
        node.lineno
        for node in ast.walk(windows)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr in {"write_bytes", "write_text", "open"}
        and not (store.lineno <= node.lineno <= (store.end_lineno or store.lineno))
    ]
    assert outside == []


def test_the_only_file_the_package_writes_holds_dpapi_output() -> None:
    source = (PACKAGE / WINDOWS_MODULE).read_text(encoding="utf-8")
    tree = ast.parse(source)
    writes = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "write_bytes"
    ]
    assert len(writes) == 1
    assert ast.unparse(writes[0].args[0]) == "bytes(blob)"
    assert "CryptProtectData" in source.split("temporary.write_bytes")[0].rsplit("def write", 1)[1]


def test_no_secret_is_read_from_the_environment() -> None:
    for path in package_files():
        assert environment_reads(path.read_text(encoding="utf-8")) == [], path.name


def test_a_private_key_is_serialised_only_as_der_pkcs8_and_only_to_memory() -> None:
    all_calls = {
        path.name: encodings_of_private_bytes(path.read_text(encoding="utf-8"))
        for path in package_files()
    }
    assert {name: calls for name, calls in all_calls.items() if calls} == {
        "keypairs.py": ["Encoding.DER"]
    }
    source = (PACKAGE / "keypairs.py").read_text(encoding="utf-8")
    assert "PrivateFormat.PKCS8" in source
    assert "NoEncryption()" in source
    assert "PrivateFormat.TraditionalOpenSSL" not in source
    assert "Encoding.PEM, PrivateFormat" not in source


def test_no_function_is_named_like_an_export_of_a_private_key_or_a_trade() -> None:
    forbidden_words = ("export_private", "private_pem", "dump_private", "reveal_private")
    trade_verbs = ("place", "submit", "cancel", "modify", "close", "withdraw")
    for path in package_files():
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.FunctionDef | ast.ClassDef):
                lowered = node.name.lower()
                assert not any(word in lowered for word in forbidden_words), node.name
                assert not any(lowered.startswith(f"{verb}_") for verb in trade_verbs), (
                    f"{path.name}: {node.name}"
                )


def test_every_module_names_its_owner_document_and_phase() -> None:
    for path in package_files():
        docstring = ast.get_docstring(ast.parse(path.read_text(encoding="utf-8"))) or ""
        if path.name in LINUX_MIGRATED_DOCS:
            assert "Linux" in docstring, path.name
            continue
        assert "Owner document:" in docstring, path.name
        assert "Filled in: Phase 2" in docstring, path.name


# -- the scans can fail ------------------------------------------------------------------------


def test_the_import_scan_flags_a_network_import() -> None:
    assert banned_imports("import socket\nfrom urllib.request import urlopen\nimport json") == {
        "socket",
        "urllib.request",
        "urllib.request.urlopen",
    }
    assert banned_imports("import json\nfrom urllib.parse import quote") == set()


def test_the_call_scan_flags_print_and_writes() -> None:
    names = call_names("print(x)\nPath(p).write_bytes(b)\nopen(f, 'w')")
    assert {"print", "write_bytes", "open"} <= set(names)


def test_the_environment_scan_flags_a_read() -> None:
    assert environment_reads("import os\nx = os.getenv('A')\ny = os.environ['B']") == [
        "os.getenv",
        "os.environ",
    ]
    assert environment_reads("x = 1") == []


def test_the_private_bytes_scan_flags_a_pem_export() -> None:
    bad = "k.private_bytes(Encoding.PEM, PrivateFormat.PKCS8, NoEncryption())"
    assert encodings_of_private_bytes(bad) == ["Encoding.PEM"]
    assert encodings_of_private_bytes("k.private_bytes(encoding=Encoding.PEM)") == ["<keyword>"]


@pytest.mark.parametrize("module", ["win32cred", "win32crypt"])
def test_the_importer_scan_flags_both_apis(module: str) -> None:
    assert imported_modules(f"import {module}") == {module}
    assert imported_modules(f"from {module} import CredRead") == {module, f"{module}.CredRead"}


LINUX_WRITE_APIS = frozenset(
    {
        "os.open",
        "os.write",
        "os.replace",
        "os.rename",
        "os.unlink",
        "os.remove",
        "os.mkdir",
        "os.rmdir",
        "os.link",
        "os.symlink",
        "os.fchmod",
        "os.chmod",
        "os.fsync",
        "os.fdatasync",
        "os.truncate",
        "os.ftruncate",
    }
)
LINUX_PATH_WRITE_METHODS = frozenset(
    {
        "write_bytes",
        "write_text",
        "touch",
        "mkdir",
        "unlink",
        "replace",
        "rename",
        "rmdir",
        "symlink_to",
        "hardlink_to",
        "chmod",
    }
)


def _qualified(node: ast.AST, bindings: dict[str, str]) -> str:
    if isinstance(node, ast.Name):
        return bindings.get(node.id, node.id)
    if isinstance(node, ast.Attribute):
        return f"{_qualified(node.value, bindings)}.{node.attr}"
    return ""


def _io_bindings(tree: ast.Module) -> dict[str, str]:
    bindings: dict[str, str] = {}
    for node in tree.body:
        if isinstance(node, ast.Import):
            bindings.update(
                {alias.asname or alias.name.split(".")[0]: alias.name for alias in node.names}
            )
        elif isinstance(node, ast.ImportFrom) and node.module:
            bindings.update(
                {alias.asname or alias.name: f"{node.module}.{alias.name}" for alias in node.names}
            )
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    bindings[target.id] = _qualified(node.value, bindings)
                elif isinstance(target, ast.Tuple) and isinstance(node.value, ast.Tuple):
                    for left, right in zip(target.elts, node.value.elts, strict=True):
                        if isinstance(left, ast.Name):
                            bindings[left.id] = _qualified(right, bindings)
    return bindings


def linux_file_writes(source: str) -> list[str]:
    tree = ast.parse(source)
    bindings = _io_bindings(tree)
    found = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        name = _qualified(node.func, bindings)
        if name in LINUX_WRITE_APIS or name == "open":
            found.append(name)
        elif isinstance(node.func, ast.Attribute) and node.func.attr in LINUX_PATH_WRITE_METHODS:
            found.append(node.func.attr)
    return found


def linux_crypto_imports(source: str) -> set[str]:
    prefixes = ("cryptography.hazmat.primitives.ciphers", "cryptography.hazmat.primitives.kdf")
    return {
        name
        for name in imported_modules(source)
        if any(name == prefix or name.startswith(prefix + ".") for prefix in prefixes)
    }


def test_linux_filevault_is_the_only_new_native_filesystem_writer() -> None:
    writers = {
        path.name
        for path in package_files()
        if path.name != WINDOWS_MODULE and linux_file_writes(path.read_text(encoding="utf-8"))
    }
    assert writers == {"filevault.py"}


def test_only_the_linux_fileformat_facade_imports_aead_and_kdf() -> None:
    importers = {
        path.name
        for path in package_files()
        if linux_crypto_imports(path.read_text(encoding="utf-8"))
    }
    assert importers == {"fileformat.py"}


def test_only_the_explicit_new_key_handler_exports_vault_key_text() -> None:
    calls = []
    for path in package_files():
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for function in ast.walk(tree):
            if isinstance(function, ast.FunctionDef):
                for node in ast.walk(function):
                    if (
                        isinstance(node, ast.Call)
                        and isinstance(node.func, ast.Attribute)
                        and node.func.attr == "render_text"
                    ):
                        calls.append((path.name, function.name))
    assert calls == [("vault_commands.py", "_new_key")]


def test_linux_vault_does_not_read_environment_or_spawn_or_open_a_network() -> None:
    forbidden = {
        "os.getenv",
        "os.environ",
        "os.system",
        "os.popen",
        "os.fork",
        "os.posix_spawn",
        "os.posix_spawnp",
        "os.execv",
        "os.execve",
        "os.execvp",
        "os.execvpe",
        "os.spawnl",
        "os.spawnv",
    }
    for path in package_files():
        source = path.read_text(encoding="utf-8")
        tree = ast.parse(source)
        bindings = _io_bindings(tree)
        assert banned_imports(source) == set(), path.name
        assert not (imported_modules(source) & forbidden), path.name
        assert (
            not {
                _qualified(node, bindings)
                for node in ast.walk(tree)
                if isinstance(node, (ast.Attribute, ast.Name))
            }
            & forbidden
        ), path.name


@pytest.mark.parametrize(
    "source",
    [
        "import os\nwrite = os.write\nwrite(fd, value)",
        "from os import replace as commit\ncommit(a, b)",
        "import os\nwriter, sync = os.write, os.fsync\nwriter(fd, value)",
        "Path(p).write_bytes(value)",
    ],
)
def test_linux_write_fence_catches_direct_alias_and_path_writes(source: str) -> None:
    assert linux_file_writes(source)


@pytest.mark.parametrize(
    "module",
    ["cryptography.hazmat.primitives.ciphers.aead", "cryptography.hazmat.primitives.kdf.hkdf"],
)
def test_linux_crypto_fence_rejects_each_family_and_preserves_near_prefixes(module: str) -> None:
    assert linux_crypto_imports(f"import {module}") == {module}
    assert (
        linux_crypto_imports(
            "import cryptography.hazmat.primitives.ciphers_extra\nimport cryptography.hazmat.primitives.kdf_extra"
        )
        == set()
    )
