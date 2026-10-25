"""Static guards on the Vault package: what its source may and may not contain.

Each guard is an AST scan with a function that takes source text, so the tests at the end can show
that the scan really fails on a violating snippet.
"""

import ast
import hashlib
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
            assert documented_vault_owner(path.name, docstring), path.name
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


def _qualified(node: ast.AST, bindings: dict[str, set[str]]) -> set[str]:
    if isinstance(node, ast.Name):
        return bindings.get(node.id, {node.id})
    if isinstance(node, ast.Attribute):
        return {f"{name}.{node.attr}" for name in _qualified(node.value, bindings)}
    return set()


def _scope_nodes(scope: ast.AST) -> list[ast.AST]:
    result: list[ast.AST] = []
    stack = list(reversed(list(ast.iter_child_nodes(scope))))
    boundaries = (
        ast.FunctionDef,
        ast.AsyncFunctionDef,
        ast.ClassDef,
        ast.Lambda,
        ast.ListComp,
        ast.SetComp,
        ast.DictComp,
        ast.GeneratorExp,
    )
    while stack:
        node = stack.pop()
        result.append(node)
        if isinstance(node, boundaries):
            headers: list[ast.AST] = []
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                headers.extend(node.decorator_list)
                headers.extend(node.args.defaults)
                headers.extend(value for value in node.args.kw_defaults if value is not None)
            elif isinstance(node, ast.ClassDef):
                headers.extend(node.decorator_list)
                headers.extend(node.bases)
                headers.extend(node.keywords)
            elif isinstance(node, ast.Lambda):
                headers.extend(node.args.defaults)
                headers.extend(value for value in node.args.kw_defaults if value is not None)
            elif isinstance(node, (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)):
                # The first iterable executes outside the comprehension scope.
                headers.append(node.generators[0].iter)
            stack.extend(reversed(headers))
        else:
            stack.extend(reversed(list(ast.iter_child_nodes(node))))
    return result


def _assigned_aliases(target: ast.AST, value: ast.AST) -> list[tuple[str, ast.AST]]:
    if isinstance(target, ast.Name):
        return [(target.id, value)]
    if isinstance(target, (ast.Tuple, ast.List)) and isinstance(value, (ast.Tuple, ast.List)):
        return [
            pair
            for left, right in zip(target.elts, value.elts, strict=False)
            for pair in _assigned_aliases(left, right)
        ]
    return []


def _bound_names(node: ast.AST) -> list[str]:
    if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
        return [node.id]
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        return [node.name]
    if isinstance(node, (ast.ExceptHandler, ast.MatchAs, ast.MatchStar)) and node.name:
        return [node.name]
    return []


def _import_bindings(node: ast.AST) -> dict[str, set[str]]:
    if isinstance(node, ast.Import):
        return {
            alias.asname or alias.name.split(".")[0]: {
                alias.name if alias.asname else alias.name.split(".")[0]
            }
            for alias in node.names
        }
    if isinstance(node, ast.ImportFrom) and node.module:
        return {alias.asname or alias.name: {f"{node.module}.{alias.name}"} for alias in node.names}
    return {}


def _local_bindings(scope: ast.AST, nodes: list[ast.AST]) -> dict[str, set[str]]:
    local: dict[str, set[str]] = {}
    for node in nodes:
        for name in _bound_names(node):
            local.setdefault(name, set())
        for name, origins in _import_bindings(node).items():
            local.setdefault(name, set()).update(origins)
    if isinstance(scope, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
        args = scope.args
        for argument in (*args.posonlyargs, *args.args, *args.kwonlyargs):
            local.setdefault(argument.arg, set())
        for extra in (args.vararg, args.kwarg):
            if extra is not None:
                local.setdefault(extra.arg, set())
    return local


def _alias_equations(nodes: list[ast.AST]) -> list[tuple[str, ast.AST]]:
    equations: list[tuple[str, ast.AST]] = []
    for node in nodes:
        if isinstance(node, ast.Assign):
            equations.extend(
                pair for target in node.targets for pair in _assigned_aliases(target, node.value)
            )
        elif isinstance(node, (ast.AnnAssign, ast.NamedExpr)) and node.value is not None:
            equations.extend(_assigned_aliases(node.target, node.value))
    return equations


def _declared_origins(
    nodes: list[ast.AST], inherited: dict[str, set[str]], module: dict[str, set[str]]
) -> dict[str, set[str]]:
    result: dict[str, set[str]] = {}
    for node in nodes:
        if isinstance(node, ast.Global):
            source = module
        elif isinstance(node, ast.Nonlocal):
            source = inherited
        else:
            continue
        for name in node.names:
            result.setdefault(name, set()).update(source.get(name, set()))
    return result


def _scope_uses(
    scope: ast.AST, inherited: dict[str, set[str]], module: dict[str, set[str]] | None = None
) -> list[tuple[ast.AST, set[str]]]:
    nodes = _scope_nodes(scope)
    local = _local_bindings(scope, nodes)
    for name, origins in _declared_origins(nodes, inherited, module or {}).items():
        local.setdefault(name, set()).update(origins)
    equations = _alias_equations(nodes)
    # Union origins conservatively; reassignment cannot erase a native writer.
    # Independent lexical locals/parameters shadow only inherited bindings.
    for _ in range(len(equations) + 1):
        bindings = {**inherited, **local}
        changed = False
        for name, value in equations:
            before = len(local.setdefault(name, set()))
            local[name].update(_qualified(value, bindings))
            changed = changed or before != len(local[name])
        if not changed:
            break
    bindings = {**inherited, **local}
    module_bindings = bindings if isinstance(scope, ast.Module) else module
    result: list[tuple[ast.AST, set[str]]] = [
        (node, _qualified(node, bindings))
        for node in nodes
        if isinstance(node, (ast.Name, ast.Attribute))
    ]
    for node in nodes:
        if isinstance(
            node,
            (
                ast.FunctionDef,
                ast.AsyncFunctionDef,
                ast.ClassDef,
                ast.Lambda,
                ast.ListComp,
                ast.SetComp,
                ast.DictComp,
                ast.GeneratorExp,
            ),
        ):
            parent = (
                inherited
                if isinstance(scope, ast.ClassDef)
                and isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda))
                else bindings
            )
            result.extend(_scope_uses(node, parent, module_bindings))
    return result


def _io_bindings(tree: ast.Module) -> list[tuple[ast.AST, set[str]]]:
    merged: dict[ast.AST, set[str]] = {}
    for node, origins in _scope_uses(tree, {}):
        merged.setdefault(node, set()).update(origins)
    return list(merged.items())


def _verified_masker_replacements(tree: ast.Module) -> set[ast.Call]:
    # Existing, independently reviewed pure string replacement only. This is a
    # call identity allowlist, never an allowance for a filename or annotation.
    expected = "afc3e118974818e0f501ccc3b3e8f1fd038e6cc34ae7b11fdb889cb34338bfcc"
    methods = [
        method
        for cls in tree.body
        if isinstance(cls, ast.ClassDef) and cls.name == "Masker"
        for method in cls.body
        if isinstance(method, ast.FunctionDef) and method.name == "mask"
    ]
    allowed: set[ast.Call] = set()
    for method in methods:
        encoded = ast.dump(method, include_attributes=False).encode("utf-8")
        if hashlib.sha256(encoded).hexdigest() != expected:
            continue
        allowed.update(
            node
            for node in ast.walk(method)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and isinstance(node.func.value, ast.Name)
            and node.func.value.id == "text"
            and node.func.attr == "replace"
        )
    return allowed


def linux_file_writes(source: str) -> list[str]:
    tree = ast.parse(source)
    found: list[str] = []
    uses = dict(_io_bindings(tree))
    verified_string_calls = _verified_masker_replacements(tree)
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        names = uses.get(node.func, set())
        found.extend(sorted(names & (LINUX_WRITE_APIS | {"open"})))
        if (
            isinstance(node.func, ast.Attribute)
            and node.func.attr in LINUX_PATH_WRITE_METHODS
            and node not in verified_string_calls
        ):
            found.append(node.func.attr)
    return found


def linux_forbidden_uses(source: str) -> set[str]:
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
    return {
        name for _, names in _io_bindings(ast.parse(source)) for name in names if name in forbidden
    } | (imported_modules(source) & forbidden)


def documented_vault_owner(name: str, docstring: str) -> bool:
    if "Owner:" not in docstring and "Owner document:" not in docstring:
        return False
    if name not in LINUX_MIGRATED_DOCS:
        return "Filled in: Phase 2" in docstring
    if name in {"__main__.py", "console.py"} and "Filled in: Phase 2" in docstring:
        return True
    if "Linux" in docstring and "L6" in docstring:
        return True
    return name == "vaultkey.py" and all(
        value in docstring
        for value in (
            "linux-design/result.json",
            "VAULT DESIGN FOR LINUX sections 4 and 11",
            "Q-SI3-1/A3",
            "until SI9",
        )
    )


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
    calls: list[tuple[str, str]] = []
    for path in package_files():
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for function in ast.walk(tree):
            if isinstance(function, ast.FunctionDef):
                calls.extend(
                    (path.name, function.name)
                    for node in ast.walk(function)
                    if isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Attribute)
                    and node.func.attr == "render_text"
                )
    assert calls == [("vault_commands.py", "_new_key")]


def test_linux_vault_does_not_read_environment_or_spawn_or_open_a_network() -> None:
    for path in package_files():
        source = path.read_text(encoding="utf-8")
        assert banned_imports(source) == set(), path.name
        assert linux_forbidden_uses(source) == set(), path.name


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
            "import cryptography.hazmat.primitives.ciphers_extra\n"
            "import cryptography.hazmat.primitives.kdf_extra"
        )
        == set()
    )


@pytest.mark.parametrize(
    "source",
    [
        "def leak(fd, value):\n    from os import write as spill\n    spill(fd, value)",
        (
            "def leak(fd, value):\n    import os as local\n"
            "    alias = local.write\n    alias(fd, value)"
        ),
        (
            "def outer():\n    def deferred(fd, value):\n"
            "        import os as local\n        local.write(fd, value)"
        ),
    ],
)
def test_linux_write_fence_catches_local_and_deferred_aliases(source: str) -> None:
    assert linux_file_writes(source)


@pytest.mark.parametrize(
    "source",
    [
        "def leak():\n    import os as local\n    local.getenv('VAULT_KEY')",
        "def leak():\n    from os import getenv as read\n    read('VAULT_KEY')",
    ],
)
def test_linux_environment_fence_catches_local_aliases_independently(source: str) -> None:
    assert linux_forbidden_uses(source) == {"os.getenv"}
    assert linux_file_writes(source) == []


@pytest.mark.parametrize(
    "source",
    [
        "def reader(fd, size):\n    from os import read as receive\n    return receive(fd, size)",
        "def reader(fd, size):\n    import os as local\n    return local.read(fd, size)",
        (
            "import os as local\ndef unrelated(local):\n"
            "    return local.getenv('ordinary object method')"
        ),
    ],
)
def test_linux_fences_preserve_native_readers_and_lexical_parameter_shadowing(source: str) -> None:
    assert linux_file_writes(source) == []
    assert linux_forbidden_uses(source) == set()


def test_sibling_scope_alias_cannot_erase_a_deferred_native_writer() -> None:
    source = (
        "def bad(fd, value):\n    from os import write as action\n    action(fd, value)\n"
        "def good(value):\n    from math import floor as action\n    return action(value)"
    )
    assert linux_file_writes(source) == ["os.write"]


@pytest.mark.parametrize(
    "docstring",
    ["Linux", "Linux L6", "Owner: SECURITY\nLinux", "Owner document: SECURITY\nFilled in: Phase 2"],
)
def test_linux_module_ownership_requires_both_owner_and_documented_stage(docstring: str) -> None:
    assert not documented_vault_owner("filevault.py", docstring)


def test_linux_module_owner_keeps_phase2_and_exact_a3_interim_authority() -> None:
    assert documented_vault_owner("secret.py", "Owner document: SECURITY\nFilled in: Phase 2")
    assert documented_vault_owner(
        "filevault.py", "Owner document: Linux plan L6\nLinux L6 component"
    )
    authority = (
        "Owner: linux-design/result.json, VAULT DESIGN FOR LINUX sections 4 and 11;\n"
        "Q-SI3-1/A3 retains this program-owned implementation until SI9 migration."
    )
    assert documented_vault_owner("vaultkey.py", authority)
    assert not documented_vault_owner("unrelated.py", authority)


@pytest.mark.parametrize(
    "source",
    [
        (
            "import os as local\ndef leak(fd, value):\n    global local\n"
            "    local.write(fd, value)\n    local = value"
        ),
        (
            "def outer():\n    import os as local\n    def leak(fd, value):\n"
            "        nonlocal local\n        local.write(fd, value)\n"
            "        local = value\n    return leak"
        ),
    ],
)
def test_declared_global_and_nonlocal_native_writers_keep_their_inherited_origin(
    source: str,
) -> None:
    assert linux_file_writes(source) == ["os.write"]


@pytest.mark.parametrize(
    "source",
    [
        (
            "import os as local\ndef leak(value):\n    global local\n"
            "    local.getenv('VAULT_KEY')\n    local = value"
        ),
        (
            "def outer():\n    import os as local\n    def leak(value):\n"
            "        nonlocal local\n        local.getenv('VAULT_KEY')\n"
            "        local = value\n    return leak"
        ),
    ],
)
def test_declared_global_and_nonlocal_environment_reads_keep_their_origin(source: str) -> None:
    assert linux_forbidden_uses(source) == {"os.getenv"}
    assert linux_file_writes(source) == []


def test_explicit_global_uses_module_origin_instead_of_an_enclosing_parameter() -> None:
    source = (
        "import os as local\n"
        "def outer(local):\n"
        "    def leak(value):\n"
        "        global local\n"
        "        local.getenv('VAULT_KEY')\n"
        "        local = value\n"
        "    return leak"
    )
    assert linux_forbidden_uses(source) == {"os.getenv"}


def test_verified_native_masker_string_replacement_is_not_a_filesystem_write() -> None:
    source = (PACKAGE / "scrub.py").read_text(encoding="utf-8")
    assert linux_file_writes(source) == []


@pytest.mark.parametrize(
    "appended",
    [
        "\nimport os\ndef leak(fd, value):\n    os.write(fd, value)\n",
        ("\nfrom pathlib import Path\ndef leak(path, value):\n    Path(path).write_bytes(value)\n"),
        "\ndef leak(path, destination):\n    path.replace(destination)\n",
    ],
)
def test_masker_call_exception_cannot_hide_another_native_or_path_writer(appended: str) -> None:
    source = (PACKAGE / "scrub.py").read_text(encoding="utf-8")
    assert linux_file_writes(source + appended)


def test_changing_the_verified_masker_method_revokes_its_single_call_exception() -> None:
    source = (PACKAGE / "scrub.py").read_text(encoding="utf-8")
    original = "    def mask(self, text: str) -> str:"
    assert source.count(original) == 1
    changed = source.replace(original, original + "\n        changed_body = True", 1)
    assert "replace" in linux_file_writes(changed)


def test_an_arbitrary_string_annotation_does_not_grant_a_replace_exception() -> None:
    source = "def unrelated(text: str) -> str:\n    return text.replace('a', 'b')"
    assert linux_file_writes(source) == ["replace"]
