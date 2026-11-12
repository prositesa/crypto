"""LAB-1, LAB-3, LAB-5 and LAB-6 of .cache/p12-design/PLAN.md BT0 over ``src/trader_lab``.

Plain AST functions, so the same code runs on the real tree and on violating source strings.
The rules grant nothing: they add no source-policy or grant exception and read no file but
the Python sources they are handed.

* LAB-1 (law S6, determinism): no ``random``, ``secrets``, ``uuid`` or ``numpy.random``; no
  ``hash()`` or ``id()``; no ``math.exp/log/pow/erf`` family and no ``statistics.NormalDist``;
  no host entropy; a directory listing only lexically inside ``sorted(...)``.
* LAB-3 (law S5, same code): no function or class defined under the name of a public L0
  kernel. Instance methods and classmethods are reached through their owner and are not a
  second kernel; a module-level, nested or ``@staticmethod`` definition is.
* LAB-5 (law S9, INV-17): no ``bench`` import, name, attribute, parameter or string key.
  ``benchmarks`` (the BT13 module) is another word and stays legal.
* LAB-6: the filesystem is written only by ``src/trader_lab/bundle.py``.

Known limits, stated instead of hidden: LAB-1 does not follow a listing stored in a variable
and sorted later (sort it where it is read), and LAB-6 cannot see a write through a file
object another module opened.
"""

import ast
import re
from collections.abc import Callable, Iterable, Mapping
from typing import Final

from tests.architecture.rules.sources import Resolver, Scanner, Violation, parse_source

LAB_ROOT: Final = "src/trader_lab"
L0_ROOT: Final = "src/trader_domain"
WRITE_HOMES: Final = frozenset({f"{LAB_ROOT}/bundle.py"})
"""LAB-6: the only files of the lab that may write the filesystem."""

BANNED_MODULES: Final = ("random", "secrets", "uuid", "numpy.random")
BANNED_NAMES: Final = frozenset(
    {
        "hash",
        "id",
        "builtins.hash",
        "builtins.id",
        "math.exp",
        "math.exp2",
        "math.expm1",
        "math.log",
        "math.log1p",
        "math.log2",
        "math.log10",
        "math.pow",
        "math.erf",
        "math.erfc",
        "statistics.NormalDist",
        "os.urandom",
        "os.getrandom",
    }
)
"""S6: floats use + - * / sqrt and fsum only; exp and ln exist only in Decimal; lab_rng only."""
_DYNAMIC_IMPORTS: Final = frozenset(
    {"importlib.import_module", "__import__", "builtins.__import__"}
)
LISTING_FUNCTIONS: Final = frozenset(
    {"os.listdir", "os.scandir", "os.walk", "os.fwalk", "glob.glob", "glob.iglob"}
)
LISTING_METHODS: Final = frozenset({"iterdir", "glob", "rglob"})

_BENCH_TEXT: Final = re.compile(r"(?<![A-Za-z0-9_])bench(?![A-Za-z0-9_])", re.IGNORECASE)

_WRITE_MODE: Final = re.compile(r"[wax+]")
_MODE_SHAPE: Final = re.compile(r"[rwaxbtU+]+")
_OPEN_FUNCTIONS: Final = frozenset({"open", "builtins.open", "io.open", "codecs.open"})
_MODULE_OPENS: Final = frozenset({"gzip.open", "bz2.open", "lzma.open", "tarfile.open"})
"""Module-level ``open(path, mode)`` functions reached by attribute: the mode is argument 1."""
_VALUE_REPLACES: Final = frozenset({"dataclasses.replace", "copy.replace"})
"""One-argument ``replace`` functions that copy a value and never touch the filesystem."""
_WRITE_MODULES: Final = ("shutil", "tempfile")
_WRITE_FUNCTIONS: Final = frozenset(
    {
        "os.replace",
        "os.rename",
        "os.renames",
        "os.remove",
        "os.unlink",
        "os.rmdir",
        "os.removedirs",
        "os.mkdir",
        "os.makedirs",
        "os.truncate",
        "os.link",
        "os.symlink",
        "os.mkfifo",
    }
)
_WRITE_METHODS: Final = frozenset(
    {
        "write_text",
        "write_bytes",
        "touch",
        "mkdir",
        "unlink",
        "rmdir",
        "rename",
        "symlink_to",
        "hardlink_to",
    }
)
_OS_READ_FLAGS: Final = frozenset(
    {"O_RDONLY", "O_CLOEXEC", "O_DIRECTORY", "O_NOFOLLOW", "O_BINARY", "O_NOATIME"}
)

_Definition = ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef
_Parents = dict[ast.AST, ast.AST]
_Rule = Callable[[ast.Module, str, Resolver, _Parents, frozenset[str]], list[Violation]]


def kernel_names_of(sources: Mapping[str, str]) -> frozenset[str]:
    """Every public module-level function and class name of the given L0 sources."""
    names: set[str] = set()
    for label in sorted(sources):
        for node in parse_source(sources[label], label).body:
            if isinstance(node, _Definition) and not node.name.startswith("_"):
                names.add(node.name)
    return frozenset(names)


def _parents(tree: ast.Module) -> _Parents:
    return {child: node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}


def _imported(tree: ast.Module) -> frozenset[str]:
    """The names ``tree`` binds by an absolute import."""
    bound: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            bound.update(alias.asname or alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0:
            bound.update(alias.asname or alias.name for alias in node.names)
    return frozenset(bound)


def _root(node: ast.expr) -> str | None:
    """The plain name a dotted chain starts at, or None (a call, a subscript, a literal)."""
    while isinstance(node, ast.Attribute):
        node = node.value
    return node.id if isinstance(node, ast.Name) else None


def _in_module(name: str, modules: Iterable[str]) -> bool:
    return any(name == module or name.startswith(f"{module}.") for module in modules)


def _import_targets(tree: ast.Module) -> list[tuple[int, str]]:
    """(line, dotted target) of every absolute import: the module and each imported member."""
    targets: list[tuple[int, str]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            targets.extend((node.lineno, alias.name) for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            targets.append((node.lineno, node.module))
            targets.extend((node.lineno, f"{node.module}.{alias.name}") for alias in node.names)
    return targets


def _sorted_inline(node: ast.AST, parents: _Parents, resolver: Resolver) -> bool:
    """True if ``node`` is an argument, at any depth, of a ``sorted(...)`` expression."""
    child = node
    while (parent := parents.get(child)) is not None:
        if isinstance(parent, ast.stmt):
            return False
        if (
            isinstance(parent, ast.Call)
            and child is not parent.func
            and resolver.qualified(parent.func) in {"sorted", "builtins.sorted"}
        ):
            return True
        child = parent
    return False


def _dynamic_import(node: ast.Call, label: str) -> list[Violation]:
    first = node.args[0] if node.args else None
    if not (isinstance(first, ast.Constant) and isinstance(first.value, str)):
        return [Violation(label, node.lineno, "LAB-1", "dynamic import of an unknown module")]
    if _in_module(first.value, BANNED_MODULES):
        return [Violation(label, node.lineno, "LAB-1", f"banned module {first.value}")]
    return []


def _lab1(
    tree: ast.Module, label: str, resolver: Resolver, parents: _Parents, kernels: frozenset[str]
) -> list[Violation]:
    del kernels
    findings: list[Violation] = []
    for line, target in _import_targets(tree):
        if _in_module(target, BANNED_MODULES):
            findings.append(Violation(label, line, "LAB-1", f"banned module {target}"))
        elif target in BANNED_NAMES:
            findings.append(Violation(label, line, "LAB-1", f"banned call {target}"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Name | ast.Attribute) and isinstance(node.ctx, ast.Load):
            name = resolver.qualified(node)
            if name in BANNED_NAMES:
                findings.append(Violation(label, node.lineno, "LAB-1", f"banned call {name}"))
            elif name is not None and _in_module(name, BANNED_MODULES):
                findings.append(Violation(label, node.lineno, "LAB-1", f"banned module {name}"))
            elif isinstance(node, ast.Attribute) and node.attr == "__hash__":
                findings.append(Violation(label, node.lineno, "LAB-1", "banned call __hash__"))
        if not isinstance(node, ast.Call):
            continue
        name = resolver.qualified(node.func)
        if name in _DYNAMIC_IMPORTS:
            findings.extend(_dynamic_import(node, label))
        listing = name in LISTING_FUNCTIONS or (
            isinstance(node.func, ast.Attribute) and node.func.attr in LISTING_METHODS
        )
        if listing and not _sorted_inline(node, parents, resolver):
            shown = name or ast.unparse(node.func)
            findings.append(
                Violation(label, node.lineno, "LAB-1", f"unsorted directory listing {shown}")
            )
    return findings


def _is_static(node: _Definition, resolver: Resolver) -> bool:
    return any(
        resolver.qualified(decorator) in {"staticmethod", "builtins.staticmethod"}
        for decorator in node.decorator_list
    )


def _lab3(
    tree: ast.Module, label: str, resolver: Resolver, parents: _Parents, kernels: frozenset[str]
) -> list[Violation]:
    findings: list[Violation] = []
    for node in ast.walk(tree):
        if isinstance(node, _Definition) and node.name in kernels:
            method = isinstance(parents.get(node), ast.ClassDef) and not isinstance(
                node, ast.ClassDef
            )
            if not method or _is_static(node, resolver):
                findings.append(
                    Violation(label, node.lineno, "LAB-3", f"L0 kernel {node.name} defined again")
                )
        elif isinstance(node, ast.Assign) and isinstance(node.value, ast.Lambda):
            findings.extend(
                Violation(label, node.lineno, "LAB-3", f"L0 kernel {target.id} defined again")
                for target in node.targets
                if isinstance(target, ast.Name) and target.id in kernels
            )
    return findings


def _is_bench(identifier: str) -> bool:
    return any(part.lower() == "bench" for part in re.split(r"[_.]", identifier))


def _docstrings(tree: ast.Module) -> set[ast.AST]:
    found: set[ast.AST] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Module | _Definition) and node.body:
            first = node.body[0]
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant):
                found.add(first.value)
    return found


def _identifiers(node: ast.AST) -> list[str]:
    found: list[str | None] = []
    if isinstance(node, ast.Name):
        found = [node.id]
    elif isinstance(node, ast.Attribute):
        found = [node.attr]
    elif isinstance(node, ast.arg | ast.keyword):
        found = [node.arg]
    elif isinstance(node, ast.alias):
        found = [node.name, node.asname]
    elif isinstance(node, ast.ImportFrom):
        found = [node.module]
    elif isinstance(node, _Definition):
        found = [node.name]
    return [name for name in found if name]


def _lab5(
    tree: ast.Module, label: str, resolver: Resolver, parents: _Parents, kernels: frozenset[str]
) -> list[Violation]:
    del resolver, parents, kernels
    docstrings = _docstrings(tree)
    findings: list[Violation] = []
    for node in ast.walk(tree):
        line = getattr(node, "lineno", 1)
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            if node not in docstrings and _BENCH_TEXT.search(node.value):
                findings.append(Violation(label, line, "LAB-5", "bench string"))
            continue
        findings.extend(
            Violation(label, line, "LAB-5", f"bench name {identifier}")
            for identifier in _identifiers(node)
            if _is_bench(identifier)
        )
    return findings


def _mode_of(node: ast.Call, *, function: bool) -> ast.expr | None:
    """The mode expression of an open call: second argument of a function, first of a method."""
    for keyword in node.keywords:
        if keyword.arg == "mode":
            return keyword.value
    position = 1 if function else 0
    return node.args[position] if position < len(node.args) else None


def _open_writes(node: ast.Call, *, function: bool) -> str | None:
    mode = _mode_of(node, function=function)
    if mode is None:
        return None
    if not (isinstance(mode, ast.Constant) and isinstance(mode.value, str)):
        return "open with a mode that is not a literal"
    access = re.split(r"[:|]", mode.value)[0]  # tarfile: "r:xz" reads, "w:gz" writes
    return f"open in mode {mode.value!r}" if _WRITE_MODE.search(access) else None


def _imported_open_writes(node: ast.Call) -> str | None:
    """An ``open`` reached through an imported name that is no known module function.

    It is either a method of an imported object (``OUT.open('w')``, mode first) or a function
    of an imported module (``mod.open(path, 'w')``, mode second), so both places are judged.
    """
    if any(keyword.arg == "mode" for keyword in node.keywords):
        return _open_writes(node, function=True)
    first = node.args[0] if node.args else None
    text = first.value if isinstance(first, ast.Constant) else None
    if isinstance(text, str) and _MODE_SHAPE.fullmatch(text):
        return _open_writes(node, function=False)
    if len(node.args) > 1:
        return _open_writes(node, function=True)
    if first is None or isinstance(text, str):
        return None  # no mode at all, or one literal path: the default mode reads
    return "open with a mode that is not a literal"


def _os_open_writes(node: ast.Call) -> bool:
    flags = node.args[1] if len(node.args) > 1 else None
    if flags is None:
        return True
    seen = {
        part.attr if isinstance(part, ast.Attribute) else part.id
        for part in ast.walk(flags)
        if isinstance(part, ast.Attribute | ast.Name)
    }
    names = {name for name in seen if name.startswith("O_")}
    return not names or not names <= _OS_READ_FLAGS


def _method_write(
    node: ast.Call, func: ast.Attribute, name: str | None, *, imported_root: bool
) -> str | None:
    """What a method call (or a module function reached by attribute) writes, or None.

    An imported receiver is no excuse: ``OUT.write_text(...)`` on an imported path constant is
    the likeliest real shape of a lab write outside the bundle.
    """
    attr = func.attr
    if attr == "open":
        if name in _MODULE_OPENS:
            return _open_writes(node, function=True)
        return _imported_open_writes(node) if imported_root else _open_writes(node, function=False)
    if attr in _WRITE_METHODS:
        return f".{attr}()"
    if attr == "replace" and len(node.args) == 1 and not node.keywords:
        if name in _VALUE_REPLACES:
            return None
        return ".replace(target)"  # str.replace needs two arguments; Path.replace takes one
    return None


def _write_of(node: ast.Call, resolver: Resolver, imported: frozenset[str]) -> str | None:
    """What ``node`` writes to the filesystem, or None."""
    name = resolver.qualified(node.func)
    if name in _OPEN_FUNCTIONS:
        return _open_writes(node, function=True)
    if name == "os.open":
        return "os.open with write flags" if _os_open_writes(node) else None
    if name is not None and (name in _WRITE_FUNCTIONS or _in_module(name, _WRITE_MODULES)):
        return name
    if isinstance(node.func, ast.Attribute):
        return _method_write(node, node.func, name, imported_root=_root(node.func) in imported)
    return None


def _lab6(
    tree: ast.Module, label: str, resolver: Resolver, parents: _Parents, kernels: frozenset[str]
) -> list[Violation]:
    del parents, kernels
    if label in WRITE_HOMES:
        return []
    findings = [
        Violation(label, line, "LAB-6", f"write module {target}")
        for line, target in _import_targets(tree)
        if _in_module(target, _WRITE_MODULES)
    ]
    imported = _imported(tree)
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            written = _write_of(node, resolver, imported)
            if written is not None:
                findings.append(Violation(label, node.lineno, "LAB-6", f"file write {written}"))
    return findings


RULES: Final[tuple[_Rule, ...]] = (_lab1, _lab3, _lab5, _lab6)


def lab_scanner(kernels: frozenset[str]) -> Scanner:
    """The scanner of all four rules, bound to the L0 kernel names LAB-3 protects."""

    def scan_lab_static(tree: ast.Module, label: str) -> list[Violation]:
        resolver, parents = Resolver(tree), _parents(tree)
        return sorted(
            {finding for rule in RULES for finding in rule(tree, label, resolver, parents, kernels)}
        )

    return scan_lab_static
