"""Small direct LAB-1/3/5/6 checks (BT0-b and its approved skeptic correction).

These checks inspect syntax, using the shared import-name Resolver. They do not follow
assignment aliases, infer receiver types, census data members or validate their own tables.
LAB-1 keeps the named S6 hazards and dynamic-code refusal. LAB-3 compares module-level
public definitions with L0. LAB-5 rejects literal bench.* keys. LAB-6 confines explicit file
writes to bundle.py, while permitting bounded read-only opens elsewhere.

The existing import graph still enforces no network/no DB; uid lab and the OS boundary are
separate protections. Rerun hashes and shell equivalence prove behavior these scans cannot.
"""

import ast
from collections.abc import Mapping
from typing import Final

from tests.architecture.rules.sources import (
    Resolver,
    Scanner,
    Violation,
    argument,
    has_star_expansion,
    parse_source,
)

LAB_ROOT: Final = "src/trader_lab"
L0_ROOT: Final = "src/trader_domain"
_BANNED_MODULES: Final = frozenset({"random", "secrets", "uuid", "numpy", "importlib"})
_BANNED_NAMES: Final = frozenset(
    {
        "hash",
        "id",
        "pow",
        "__import__",
        "eval",
        "exec",
        "compile",
        "__builtins__",
        "math.exp",
        "math.log",
        "math.pow",
        "math.erf",
        "statistics.NormalDist",
    }
)
_LISTINGS: Final = frozenset({"os.listdir", "os.scandir", "glob.glob", "glob.iglob"})
_LISTING_METHODS: Final = frozenset({"iterdir", "glob", "rglob"})
_ORDERED_CALLS: Final = frozenset(
    {
        "list",
        "tuple",
        "enumerate",
        "iter",
        "zip",
        "map",
        "filter",
        "sum",
        "bytes",
        "bytearray",
        "str",
        "repr",
        "dict.fromkeys",
        "functools.reduce",
    }
)
_READ_MODES: Final = frozenset({"r", "rb", "rt", "br", "tr"})
_READ_FLAGS: Final = frozenset(
    {
        "os.O_RDONLY",
        "os.O_DIRECTORY",
        "os.O_NOFOLLOW",
        "os.O_CLOEXEC",
        "os.O_NONBLOCK",
        "os.O_PATH",
        "os.O_NOCTTY",
    }
)
_OPENERS: Final = frozenset(
    {
        "open",
        "io.open",
        "io.FileIO",
        "codecs.open",
        "os.fdopen",
        "gzip.open",
        "gzip.GzipFile",
        "bz2.open",
        "bz2.BZ2File",
        "lzma.open",
        "lzma.LZMAFile",
        "zipfile.ZipFile",
        "zipfile.PyZipFile",
        "tarfile.open",
        "tarfile.TarFile",
    }
)
_WRITE_MODULES: Final = frozenset({"shutil", "tempfile", "shelve", "dbm"})
_DATABASE_MODULES: Final = frozenset({"sqlite3", "shelve", "dbm"})
_WRITERS: Final = frozenset(
    {
        "os.write",
        "os.writev",
        "os.pwrite",
        "os.rename",
        "os.replace",
        "os.remove",
        "os.unlink",
        "os.mkdir",
        "os.makedirs",
        "os.rmdir",
        "os.removedirs",
        "os.link",
        "os.symlink",
        "os.mkfifo",
        "os.mknod",
        "os.truncate",
        "os.ftruncate",
        "os.chmod",
        "os.fchmod",
        "os.chown",
        "os.fchown",
        "os.utime",
        "sqlite3.connect",
        "sqlite3.Connection",
        "logging.FileHandler",
        "logging.handlers.RotatingFileHandler",
        "logging.handlers.TimedRotatingFileHandler",
    }
)
_WRITE_METHODS: Final = frozenset(
    {
        "write",
        "writelines",
        "write_text",
        "write_bytes",
        "mkdir",
        "touch",
        "rename",
        "unlink",
        "rmdir",
        "extract",
        "extractall",
        "truncate",
        "tofile",
        "dump",
    }
)
_DEFINITION = ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef


def kernel_names_of(sources: Mapping[str, str]) -> frozenset[str]:
    """Public module-level L0 functions/classes, without a pinned name census."""
    return frozenset(
        node.name
        for label, source in sources.items()
        for node in parse_source(source, label).body
        if isinstance(node, _DEFINITION) and not node.name.startswith("_")
    )


def _imports(node: ast.Import | ast.ImportFrom) -> tuple[str, ...]:
    if isinstance(node, ast.Import):
        return tuple(alias.name for alias in node.names)
    module = node.module or ""
    return (module, *(f"{module}.{alias.name}" for alias in node.names))


def _name(node: ast.expr, resolver: Resolver) -> str:
    return (resolver.qualified(node) or "").removeprefix("builtins.")


def _direct_set(node: ast.expr, resolver: Resolver) -> bool:
    return isinstance(node, ast.Set | ast.SetComp) or (
        isinstance(node, ast.Call) and _name(node.func, resolver) in {"set", "frozenset"}
    )


def _ordered_inputs(node: ast.AST, resolver: Resolver) -> list[ast.expr]:
    if isinstance(node, ast.For | ast.AsyncFor | ast.comprehension):
        return [node.iter]
    if isinstance(node, ast.YieldFrom | ast.Starred | ast.FormattedValue):
        return [node.value]
    if isinstance(node, ast.Assign) and any(
        isinstance(target, ast.Tuple | ast.List) for target in node.targets
    ):
        return [node.value]
    if isinstance(node, ast.Call):
        name = _name(node.func, resolver)
        if (
            name in _ORDERED_CALLS
            or name.startswith("itertools.")
            or (isinstance(node.func, ast.Attribute) and node.func.attr in {"join", "extend"})
        ):
            return list(node.args)
    return []


def _integer_power(node: ast.BinOp | ast.AugAssign) -> bool:
    if not isinstance(node, ast.BinOp):
        return False
    return (
        isinstance(node.left, ast.Constant)
        and type(node.left.value) is int
        and isinstance(node.right, ast.Constant)
        and type(node.right.value) is int
        and node.right.value >= 0
    )


def _sorted_directly(node: ast.Call, parents: dict[ast.AST, ast.AST], resolver: Resolver) -> bool:
    parent = parents.get(node)
    return (
        isinstance(parent, ast.Call)
        and _name(parent.func, resolver) == "sorted"
        and bool(parent.args)
        and parent.args[0] is node
    )


def _listing(call: ast.Call, parents: dict[ast.AST, ast.AST], resolver: Resolver) -> str | None:
    name = _name(call.func, resolver)
    method = call.func.attr if isinstance(call.func, ast.Attribute) else ""
    if name in {"os.walk", "os.fwalk"} or (method == "walk" and name != "ast.walk"):
        return "directory walk contains unsorted child listings"
    if (name in _LISTINGS or method in _LISTING_METHODS) and not _sorted_directly(
        call, parents, resolver
    ):
        return "directory listing must be consumed directly by sorted"
    return None


def _lab1(node: ast.AST, parents: dict[ast.AST, ast.AST], resolver: Resolver) -> str | None:
    detail = None
    if isinstance(node, ast.Import | ast.ImportFrom):
        banned = next(
            (
                name
                for name in _imports(node)
                if name.split(".")[0] in _BANNED_MODULES or name in _BANNED_NAMES
            ),
            None,
        )
        if banned is not None:
            detail = f"S6/dynamic-code import {banned}"
        if isinstance(node, ast.ImportFrom) and any(alias.name == "*" for alias in node.names):
            detail = "star import hides the direct import boundary"
    elif isinstance(node, ast.Name | ast.Attribute):
        name = _name(node, resolver)
        if name in _BANNED_NAMES or name == "sys.modules" or name.startswith("__builtins__."):
            detail = f"S6/dynamic-code reference {name}"
    elif (
        isinstance(node, ast.BinOp | ast.AugAssign)
        and isinstance(node.op, ast.Pow)
        and not _integer_power(node)
    ):
        detail = "power may use platform libm; use the explicit Decimal context"
    elif isinstance(node, ast.Call):
        detail = _listing(node, parents, resolver)
    if any(_direct_set(value, resolver) for value in _ordered_inputs(node, resolver)):
        detail = "direct set iteration in an ordered output path"
    return detail


def _read_flags(node: ast.expr | None, resolver: Resolver) -> bool:
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
        return _read_flags(node.left, resolver) and _read_flags(node.right, resolver)
    if isinstance(node, ast.Constant):
        return type(node.value) is int and node.value == 0
    return node is not None and _name(node, resolver) in _READ_FLAGS


def _read_mode(call: ast.Call, position: int) -> bool:
    if has_star_expansion(call):
        return False
    mode = argument(call, position, "mode")
    return mode is None or (isinstance(mode, ast.Constant) and mode.value in _READ_MODES)


def _opener(call: ast.Call, resolver: Resolver) -> str | None:
    name = _name(call.func, resolver)
    method = call.func.attr if isinstance(call.func, ast.Attribute) else ""
    if name == "os.open":
        if has_star_expansion(call) or not _read_flags(argument(call, 1, "flags"), resolver):
            return "os.open flags are not explicitly read-only"
    elif name in _OPENERS:
        if not _read_mode(call, 1):
            return f"write or unknown mode in {name}"
    elif method == "open":
        position = 1 if len(call.args) > 1 else 0
        if not _read_mode(call, position):
            return "write or unknown mode in .open"
    return None


def _lab6(call: ast.Call, resolver: Resolver) -> str | None:
    name = _name(call.func, resolver)
    method = call.func.attr if isinstance(call.func, ast.Attribute) else ""
    if name in _WRITERS or name.split(".")[0] in _WRITE_MODULES:
        return f"filesystem writer {name}"
    if method in _WRITE_METHODS:
        return f"file-writing method .{method}"
    if (
        method == "replace"
        and name not in {"dataclasses.replace", "copy.replace"}
        and (
            (len(call.args) == 1 and not call.keywords)
            or (not call.args and any(key.arg == "target" for key in call.keywords))
        )
    ):
        return "path-shaped .replace(target)"
    if (
        method == "copy"
        and name != "copy.copy"
        and (call.args or any(key.arg == "target" for key in call.keywords))
    ):
        return "path-shaped .copy(target)"
    if name == "logging.basicConfig" and any(key.arg == "filename" for key in call.keywords):
        return "file logging outside bundle.py"
    return _opener(call, resolver)


def _writer_import(node: ast.AST, label: str) -> str | None:
    if isinstance(node, ast.Import | ast.ImportFrom):
        modules = {name.split(".")[0] for name in _imports(node)}
        if modules & _DATABASE_MODULES:
            return "lab database import"
        if label != f"{LAB_ROOT}/bundle.py" and modules & _WRITE_MODULES:
            return "filesystem writer import"
    return None


def _docstrings(tree: ast.Module) -> set[ast.AST]:
    found: set[ast.AST] = set()
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Module | ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef)
            and node.body
            and isinstance(node.body[0], ast.Expr)
            and isinstance(node.body[0].value, ast.Constant)
            and isinstance(node.body[0].value.value, str)
        ):
            found.add(node.body[0].value)
    return found


def lab_scanner(kernels: frozenset[str]) -> Scanner:
    """Direct syntax checks over supplied lab sources; no policy/grant exception is added."""

    def scan_lab_static(tree: ast.Module, label: str) -> list[Violation]:
        resolver = Resolver(tree)
        parents = {child: node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}
        findings = [
            Violation(label, definition.lineno, "LAB-3", f"L0 definition {definition.name}")
            for definition in tree.body
            if isinstance(definition, _DEFINITION) and definition.name in kernels
        ]
        docstrings = _docstrings(tree)
        for node in ast.walk(tree):
            line = getattr(node, "lineno", 1)
            detail = _lab1(node, parents, resolver)
            if detail is not None:
                findings.append(Violation(label, line, "LAB-1", detail))
            if isinstance(node, ast.Constant) and node not in docstrings:
                value = node.value
                if (isinstance(value, str) and value.startswith("bench.")) or (
                    isinstance(value, bytes) and value.startswith(b"bench.")
                ):
                    findings.append(Violation(label, node.lineno, "LAB-5", "bench.* key"))
            if (
                label != f"{LAB_ROOT}/bundle.py"
                and isinstance(node, ast.Call)
                and (write := _lab6(node, resolver)) is not None
            ):
                findings.append(Violation(label, node.lineno, "LAB-6", write))
            if (import_write := _writer_import(node, label)) is not None:
                findings.append(Violation(label, line, "LAB-6", import_write))
        return sorted(set(findings))

    return scan_lab_static
