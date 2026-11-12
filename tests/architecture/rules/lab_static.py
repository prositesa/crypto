"""LAB-1, LAB-3, LAB-5 and LAB-6 of .cache/p12-design/PLAN.md BT0 over ``src/trader_lab``.

Plain AST functions, so the same code runs on the real tree and on violating source strings.
The rules grant nothing: they add no source-policy or grant exception and read no file but
the Python sources they are handed. Every table below is pinned by
tests/architecture/test_lab_static.py, and every pinned row has a control there that the
removal of that row turns RED.

LAB-1, law S6 (determinism): "Floats only with + - * / sqrt and fsum. exp and ln only in
Decimal." and "No random, secrets, uuid, hash(), id(), set iteration in output paths, unsorted
directory listings, math.exp/log/pow/erf or statistics.NormalDist".

* Refused modules: random, secrets, uuid, numpy.random, and cmath (the complex exp, log and
  trigonometry of the same libm that S6 keeps out).
* Refused names: hash, id and the builtin pow (also reached as ``builtins.<name>``),
  operator.pow, operator.ipow, os.urandom and os.getrandom; the attributes __hash__, __pow__,
  __rpow__ and __ipow__ on any receiver.
* ``math`` and ``statistics`` are closed allow-lists, S6 being an allow-list: MATH_ALLOWED and
  STATISTICS_ALLOWED name each allowed member with its reason. Every other member, a member a
  later Python adds, and the module used as a value (``m = math``, ``getattr(math, name)``)
  are refused. The statistics reasons were read from CPython 3.14 Lib/statistics.py.
* The ``**`` rule chosen: ``a ** b`` is legal only with an int literal base and an int literal
  exponent >= 0 (``10 ** 8``), which int arithmetic computes exactly. Every other ``**`` and
  every ``**=`` is refused, because a float power is the platform's libm pow. A Decimal power
  is written ``context.power(x, y)`` on the explicit Context that S6 asks for.
* Star imports are refused: the names they bind are invisible to every rule here.
* Dynamic import and dynamic code are refused whatever the argument: importlib.import_module,
  importlib.__import__, importlib.reload, importlib.util.module_from_spec, __import__,
  sys.modules, eval, exec, compile and __builtins__. A module reached that way has members no
  rule can see.
* A directory listing (os.listdir, os.scandir, glob.glob, glob.iglob, .iterdir(), .glob(),
  .rglob()) is legal only as the direct first argument of ``sorted(...)``. os.walk, os.fwalk and
  Path.walk() are refused even there: each step carries name lists that ``sorted`` does not
  reach. A listing name used other than as a direct call is refused. ast.walk is no listing.
* Set iteration: a set display, set comprehension or set()/frozenset() call is refused where it
  is iterated in order: the iterable of a for loop or comprehension, a starred item, ``yield
  from``, a tuple or list unpacking, an argument of list, tuple, enumerate, iter, zip, map,
  filter, sum, bytes, bytearray, dict.fromkeys, functools.reduce or any itertools function, and
  an argument of a ``.join`` or ``.extend`` call. ``sorted``, ``len``, ``in``, ``min``, ``max``
  and set algebra do not depend on the order and stay legal.

LAB-3, law S5 (same code). Plan text: "no function or class defined with an L0 kernel's name".
The kernel names are every public module-level def and class of src/trader_domain.

* Refused: a def, async def or class under a kernel name at module level, nested in a function,
  as a @staticmethod or as a nested class; a kernel name bound (=, annotated =, :=) to a lambda,
  to a def or class of the same module, to an object imported from outside trader_domain, or to
  a call of a CALLABLE_FACTORIES entry (functools.partial and the like) whose first argument is
  not an L0 name; a kernel name bound by an import from outside trader_domain.
* DECISION FOR THE PLAN OWNER, narrower than the plan text and recorded here, not silent:
  instance methods, classmethods and plain class attributes under a kernel name are exempt; they
  are reached through their owner. Measured reason, a static AST census of the lane head
  28df70481: the 107 L0 modules define 1952 public module-level names, and 20 of them
  (evaluate, decode, rank, to_record, from_record, content_hash and others) are already ordinary
  method names of classes under src/. A lab class could not have its own to_record or evaluate
  if the rule covered methods. A @staticmethod (decorator or staticmethod(...)) is a free
  function and stays refused. The plan owner may extend LAB-3 to methods, for example with an
  allow-list of methods that delegate to the kernel.
* The same names, generic ones included (mean, rank, encode), refuse a module-level lab helper
  of that name: that is the plan text and stays.
* A kernel name held by a parameter, a loop or with target, or the result of an ordinary call is
  a value, not a definition, and is not judged.

LAB-5, law S9 and INV-17 ("bench.* is never read"; the real key family is ``bench.``,
src/trader/config/registry.py:274). Every identifier (every str field of every AST node: names,
attributes, parameters, keywords, imports, definitions, global and nonlocal names, exception
handlers, match captures, type parameters) and every str or bytes constant except docstrings is
split into words at each character that is not an ASCII letter or digit and at camelCase
boundaries. A word equal to "bench" in any case is refused. benchmarks (the BT13 module),
Benchmark and workbench are other words.

LAB-6: the filesystem is written only by src/trader_lab/bundle.py. Everywhere else in the lab:

* the modules shutil, tempfile, shelve, dbm and logging.config are refused (import and use);
* ALWAYS_WRITERS are refused in every use, called or not: the os functions that create, change
  or remove a path or write a file descriptor, sqlite3.connect and sqlite3.Connection (the
  database file is created), logging.FileHandler and its stdlib subclasses (a subclass written
  in the lab names its base, so it is refused too), numpy.save, savez, savez_compressed and
  savetxt (numpy is the one dependency of the lab group, pyproject.toml);
* MODE_OPENERS (open, io.open, io.FileIO, codecs.open, the gzip, bz2 and lzma openers and file
  classes and their Python 3.14 compression.* twins (PEP 784) with compression.zstd's, tarfile's
  open and TarFile with the TarFile.open, taropen, gzopen, bz2open, xzopen and zstopen
  classmethods, zipfile.ZipFile and PyZipFile, os.fdopen) are judged at a direct call by their
  mode (argument 1 or ``mode=``, read from CPython 3.14 Lib): a write, append, create or update
  mode, a mode that is not a literal, or arguments that hide the mode (``*args``, ``**kwargs``)
  are refused, and so is any other use of the name (``w = open``, ``partial(open, ...)``), whose
  later mode cannot be judged. MEMMAP_OPENERS (numpy.memmap, numpy.lib.format.open_memmap and
  numpy.load) are judged the same way at their own mode place, read from numpy 2.5.3; only
  MEMMAP_READ_MODES read, and an absent mode is the signature default: numpy.memmap and
  open_memmap default to 'r+', which writes the file, numpy.load maps nothing by default.
  os.open is judged by its flags (only os.O_* names of OS_READ_FLAGS joined by ``|`` read),
  logging.basicConfig by a filename keyword;
* a method named in WRITE_METHODS, TARGET_METHODS or ``open`` is judged at a call on any
  receiver: WRITE_METHODS write (ndarray.tofile and ndarray.dump take a path, the archive
  extract and extractall write the members out; json.dump and pickle.dump share the name and
  are refused with it: they write a file object, dumps is the in-memory form);
  ``.replace(target)`` and ``.copy(target)`` in the shape of the Path methods (VALUE_REPLACES
  and VALUE_COPIES are value copies); ``.write()`` on a ZipFile; an ``.open()`` call is judged
  at both mode places: a mode-shaped literal first argument is Path.open's mode, otherwise
  argument 1 is a module open's mode, and a single non-literal argument fails closed.
  operator.methodcaller calls the method it names, so it is judged as that call, and so is a
  getattr or operator.attrgetter result that is called in place;
* the same method taken as a value and not called (``w = x.write_text``, getattr with a literal
  name, operator.attrgetter) is refused on any receiver, except FIELD_NAMES on a receiver that is
  not path-like. FIELD_NAMES are the write-method names that L0 also uses as data members
  (Candle.open, KlineBar.open, CandleData.open, the GateReport.open property, StressPosition.move
  and _Stress.move; a census of src/trader_domain that the test keeps equal to the table): the
  backtester reads them, and reading a price is no write. A path-like receiver is a name chain
  rooted at an imported name (a trader_domain name excepted: L0 does no I/O, S4), a call of a
  PATH_MODULES name or of a mode opener, ``x / y`` with a path-like left side, or a name this
  module binds (=, annotated =, := or ``with as``) to a path-like value.

Known limits, stated instead of hidden: the rules read source, not types or values.

* A FIELD_NAMES method taken as a value on a receiver of unknown type (``w = param.open``,
  ``w = self.out.move``) is not refused: it has the same syntax as ``price = bar.open``, and a
  later call ``w('w')`` is not followed. A field read through an imported constant
  (``BAR.open`` after ``from x import BAR``) is refused instead: read it through a parameter.
* Not followed: a set, ZipFile, tar or file object bound elsewhere (another module, a parameter,
  the result of an arbitrary call) and used here, so a writer handed an open file object
  (``handle.write``, csv.writer, ``print(file=...)``, numpy.lib.format.write_array) is not
  judged: that handle could only be opened for writing by bundle.py or by an opener refused
  here. Attribute names computed at run time (getattr with a non-literal name, ``vars(x)[...]``,
  ``x.__dict__[...]``); a writer reached through its own attributes (``open.__call__``,
  ``path.write_text.__get__``); a writer class another module defines; numpy and zstd reached
  through their private modules (numpy._core.memmap, numpy.lib._npyio_impl,
  numpy.lib._format_impl, compression.zstd._zstdfile).
* Rebinding a builtin name (``sorted = list``) is refused over src by ruff A001, not here.
  numpy: only numpy.random and the numpy writers above are refused here; numpy's float
  functions are kept out of the exact modules by the AR-P-12-LAB-EXACT contract of BT0, which
  this file does not own. A listing stored in a variable and sorted later is refused, not
  followed: sort it where it is read.
"""

import ast
import re
from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import dataclass
from types import MappingProxyType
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
L0_PACKAGE: Final = "trader_domain"
WRITE_HOMES: Final = frozenset({f"{LAB_ROOT}/bundle.py"})
"""LAB-6: the only files of the lab that may write the filesystem."""

# LAB-1 ------------------------------------------------------------------------------------

BANNED_MODULES: Final = ("random", "secrets", "uuid", "numpy.random", "cmath")
BANNED_NAMES: Final = frozenset(
    {"hash", "id", "pow", "operator.pow", "operator.ipow", "os.urandom", "os.getrandom"}
)
"""S6: no hash() or id(); no float power outside the ** rule; lab_rng is the only entropy."""
BANNED_DUNDERS: Final = frozenset({"__hash__", "__pow__", "__rpow__", "__ipow__"})
DYNAMIC_NAMES: Final = frozenset(
    {
        "importlib.import_module",
        "importlib.__import__",
        "importlib.reload",
        "importlib.util.module_from_spec",
        "__import__",
        "sys.modules",
        "eval",
        "exec",
        "compile",
        "__builtins__",
    }
)
MATH_ALLOWED: Final[Mapping[str, str]] = MappingProxyType(
    {
        "sqrt": "named by S6; IEEE 754 rounds it correctly on every platform",
        "fsum": "named by S6; one exactly rounded sum whatever the order",
        "isfinite": "classifies a float; no arithmetic",
        "isinf": "classifies a float; no arithmetic",
        "isnan": "classifies a float; no arithmetic",
        "inf": "a constant; no operation",
        "nan": "a constant; no operation",
        "floor": "float to int without rounding error",
        "ceil": "float to int without rounding error",
        "trunc": "float to int without rounding error",
        "fabs": "clears the sign bit; exact",
        "copysign": "copies a sign bit; exact",
        "isqrt": "int only; exact",
        "gcd": "int only; exact",
        "lcm": "int only; exact",
        "comb": "int only; exact",
        "perm": "int only; exact",
        "factorial": "int only; exact",
    }
)
STATISTICS_ALLOWED: Final[Mapping[str, str]] = MappingProxyType(
    {
        "StatisticsError": "the error class; no arithmetic",
        "mean": "sums exact fractions, then one rounding",
        "variance": "sums exact squared deviations, then one rounding",
        "pvariance": "sums exact squared deviations, then one rounding",
        "stdev": "integer square root of an exact fraction, correctly rounded",
        "pstdev": "integer square root of an exact fraction, correctly rounded",
        "median": "sorts; the mean of two middle values is + and /",
        "median_low": "sorts and picks a value; no arithmetic",
        "median_high": "sorts and picks a value; no arithmetic",
        "quantiles": "sorts; linear interpolation is + * /",
        "mode": "counts equal values; no arithmetic",
        "multimode": "counts equal values; no arithmetic",
    }
)
ALLOW_LISTED: Final[Mapping[str, Mapping[str, str]]] = MappingProxyType(
    {"math": MATH_ALLOWED, "statistics": STATISTICS_ALLOWED}
)
LISTING_FUNCTIONS: Final = frozenset({"os.listdir", "os.scandir", "glob.glob", "glob.iglob"})
LISTING_METHODS: Final = frozenset({"iterdir", "glob", "rglob"})
NESTED_LISTINGS: Final = frozenset({"os.walk", "os.fwalk"})
NESTED_LISTING_METHODS: Final = frozenset({"walk"})
NOT_LISTINGS: Final = frozenset({"ast.walk"})
SET_BUILDERS: Final = frozenset({"set", "frozenset"})
ORDERED_CONSUMERS: Final = frozenset(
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
        "dict.fromkeys",
        "functools.reduce",
    }
)
ORDERED_MODULES: Final = ("itertools",)
ORDERED_METHODS: Final = frozenset({"join", "extend"})

# LAB-3 ------------------------------------------------------------------------------------

CALLABLE_FACTORIES: Final = frozenset(
    {
        "functools.partial",
        "functools.partialmethod",
        "functools.cache",
        "functools.lru_cache",
        "functools.wraps",
        "functools.update_wrapper",
        "functools.singledispatch",
        "staticmethod",
        "classmethod",
    }
)

# LAB-5 ------------------------------------------------------------------------------------

_SEPARATOR: Final = re.compile(r"[^A-Za-z0-9]+")
_WORD: Final = re.compile(r"[A-Z]+(?=[A-Z][a-z])|[A-Z]?[a-z]+|[A-Z]+|[0-9]+")

# LAB-6 ------------------------------------------------------------------------------------

WRITE_MODULES: Final = ("shutil", "tempfile", "shelve", "dbm", "logging.config")
ALWAYS_WRITERS: Final = frozenset(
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
        "os.mknod",
        "os.mkfifo",
        "os.link",
        "os.symlink",
        "os.truncate",
        "os.ftruncate",
        "os.write",
        "os.pwrite",
        "os.writev",
        "os.pwritev",
        "sqlite3.connect",
        "sqlite3.Connection",
        "sqlite3.dbapi2.connect",
        "sqlite3.dbapi2.Connection",
        "logging.FileHandler",
        "logging.handlers.BaseRotatingHandler",
        "logging.handlers.RotatingFileHandler",
        "logging.handlers.TimedRotatingFileHandler",
        "logging.handlers.WatchedFileHandler",
        "numpy.save",
        "numpy.savez",
        "numpy.savez_compressed",
        "numpy.savetxt",
    }
)
MODE_OPENERS: Final = frozenset(
    {
        "open",
        "io.open",
        "_io.open",
        "io.FileIO",
        "_io.FileIO",
        "codecs.open",
        "gzip.open",
        "gzip.GzipFile",
        "bz2.open",
        "bz2.BZ2File",
        "lzma.open",
        "lzma.LZMAFile",
        "compression.gzip.open",
        "compression.gzip.GzipFile",
        "compression.bz2.open",
        "compression.bz2.BZ2File",
        "compression.lzma.open",
        "compression.lzma.LZMAFile",
        "compression.zstd.open",
        "compression.zstd.ZstdFile",
        "tarfile.open",
        "tarfile.TarFile",
        "tarfile.TarFile.open",
        "tarfile.TarFile.taropen",
        "tarfile.TarFile.gzopen",
        "tarfile.TarFile.bz2open",
        "tarfile.TarFile.xzopen",
        "tarfile.TarFile.zstopen",
        "zipfile.ZipFile",
        "zipfile.PyZipFile",
        "os.fdopen",
    }
)
"""Openers whose mode is argument 1 or ``mode=``; each one's default mode reads."""
MEMMAP_OPENERS: Final[Mapping[str, tuple[int, str, str | None]]] = MappingProxyType(
    {
        "numpy.memmap": (2, "mode", "r+"),
        "numpy.lib.format.open_memmap": (1, "mode", "r+"),
        "numpy.load": (1, "mmap_mode", None),
    }
)
"""numpy memory maps: (mode position, mode keyword, default mode) of the numpy 2.5.3 signatures."""
MEMMAP_READ_MODES: Final = frozenset({"r", "c", "readonly", "copyonwrite"})
"""numpy._core.memmap: 'r', and 'c' whose changes stay in memory; 'r+' and 'w+' write."""
OS_OPEN: Final = "os.open"
BASIC_CONFIG: Final = "logging.basicConfig"
ZIP_CONSTRUCTORS: Final = frozenset({"zipfile.ZipFile", "zipfile.PyZipFile"})
PATH_MODULES: Final = ("pathlib",)
"""A call of a name in these modules returns a path: a path-like receiver."""
OPEN_METHOD: Final = "open"
WRITE_METHODS: Final = frozenset(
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
        "writestr",
        "writepy",
        "copy_into",
        "move",
        "move_into",
        "tofile",
        "dump",
        "extract",
        "extractall",
    }
)
TARGET_METHODS: Final = frozenset({"replace", "copy"})
"""Path.replace(target) and Path.copy(target); str.replace and dict.copy have other shapes."""
FIELD_NAMES: Final = frozenset({"open", "move"})
"""Write-method names that are also L0 data members: a value of them is judged by its receiver."""
VALUE_REPLACES: Final = frozenset({"dataclasses.replace", "copy.replace"})
VALUE_COPIES: Final = frozenset({"copy.copy", "numpy.copy"})
NAME_GETTERS: Final = frozenset({"operator.methodcaller", "operator.attrgetter"})
METHOD_CALLER: Final = "operator.methodcaller"
OS_READ_FLAGS: Final = frozenset(
    {"O_RDONLY", "O_CLOEXEC", "O_DIRECTORY", "O_NOFOLLOW", "O_BINARY", "O_NOATIME"}
)

_WRITE_MODE: Final = re.compile(r"[wax+]")
_MODE_SHAPE: Final = re.compile(r"[rwaxbtU+]+")

_Definition = ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef
_Reference = ast.Name | ast.Attribute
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


# Shared helpers ---------------------------------------------------------------------------


def _parents(tree: ast.Module) -> _Parents:
    return {child: node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}


def _strip(name: str) -> str:
    """``builtins.open`` is ``open``: a builtin reached through its module is the same name."""
    return name.removeprefix("builtins.")


def _plain(name: str | None) -> str | None:
    return None if name is None else _strip(name)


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


def _targets_of(node: ast.Import | ast.ImportFrom) -> list[str]:
    """The dotted targets of one absolute import: the module and each imported member."""
    if isinstance(node, ast.Import):
        return [alias.name for alias in node.names]
    if node.module is None or node.level:
        return []
    members = (f"{node.module}.{alias.name}" for alias in node.names if alias.name != "*")
    return [node.module, *members]


def _import_targets(tree: ast.Module) -> list[tuple[int, str]]:
    """(line, dotted target) of every absolute import."""
    return [
        (node.lineno, target)
        for node in ast.walk(tree)
        if isinstance(node, ast.Import | ast.ImportFrom)
        for target in _targets_of(node)
    ]


def _outermost(tree: ast.Module, parents: _Parents) -> Iterator[_Reference]:
    """Every loaded name or attribute chain, each judged once at its full length."""
    for node in ast.walk(tree):
        if isinstance(node, ast.Name | ast.Attribute) and isinstance(node.ctx, ast.Load):
            parent = parents.get(node)
            if not (isinstance(parent, ast.Attribute) and parent.value is node):
                yield node


def _call_of(node: ast.expr, parents: _Parents) -> ast.Call | None:
    """The call whose function ``node`` is, or None when ``node`` is used another way."""
    parent = parents.get(node)
    return parent if isinstance(parent, ast.Call) and parent.func is node else None


def _literal(node: ast.expr) -> str | None:
    return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else None


def _lookup_name(call: ast.Call, resolver: Resolver) -> str | None:
    """``getattr(x, 'name')`` with a resolvable ``x``: the dotted name it reaches, else None."""
    if _plain(resolver.qualified(call.func)) != "getattr" or len(call.args) <= 1:
        return None
    text = _literal(call.args[1])
    base = resolver.qualified(call.args[0])
    return None if text is None or base is None else _strip(f"{base}.{text}")


# LAB-1 ------------------------------------------------------------------------------------


def _banned_core(name: str) -> str | None:
    if _in_module(name, DYNAMIC_NAMES):
        return f"dynamic import or code {name}"
    if _in_module(name, BANNED_NAMES):
        return f"banned call {name}"
    if _in_module(name, BANNED_MODULES):
        return f"banned module {name}"
    return None


def _allow_listed(name: str, *, as_value: bool) -> str | None:
    """Why ``name`` leaves the S6 allow-list of its module, or None."""
    for module, allowed in ALLOW_LISTED.items():
        if name == module:
            return f"module {module} used as a value" if as_value else None
        if name.startswith(f"{module}."):
            member = name.removeprefix(f"{module}.").split(".")[0]
            return None if member in allowed else f"{module}.{member} is outside the S6 list"
    return None


def _banned_name(name: str, *, as_value: bool) -> str | None:
    detail = _banned_core(name)
    return detail if detail is not None else _allow_listed(name, as_value=as_value)


def _banned_builtin(name: str) -> str | None:
    """A builtin of the tables reached without an import (``hash``, ``eval``, ``__builtins__``)."""
    head = name.split(".", maxsplit=1)[0]
    dotless = {entry for entry in BANNED_NAMES | DYNAMIC_NAMES if "." not in entry}
    return _banned_core(head) if head in dotless else None


def _sorted_directly(call: ast.Call, parents: _Parents, resolver: Resolver) -> bool:
    """True if ``call`` is the direct first argument of ``sorted(...)``."""
    parent = parents.get(call)
    return (
        isinstance(parent, ast.Call)
        and bool(parent.args)
        and parent.args[0] is call
        and _plain(resolver.qualified(parent.func)) == "sorted"
    )


def _listing(
    node: _Reference, name: str | None, parents: _Parents, resolver: Resolver
) -> str | None:
    attr = node.attr if isinstance(node, ast.Attribute) else None
    if name in NOT_LISTINGS:
        return None
    nested = name in NESTED_LISTINGS or attr in NESTED_LISTING_METHODS
    if not (nested or name in LISTING_FUNCTIONS or attr in LISTING_METHODS):
        return None
    shown = name or str(attr)
    call = _call_of(node, parents)
    if call is None:
        return f"directory listing {shown} used other than as a direct call"
    if nested:
        return f"directory listing {shown} carries unsorted name lists"
    return None if _sorted_directly(call, parents, resolver) else f"unsorted listing {shown}"


def _lab1_reference(
    node: _Reference, resolver: Resolver, parents: _Parents, imported: frozenset[str]
) -> str | None:
    name = _plain(resolver.qualified(node))
    if name is not None:
        through_import = _root(node) in imported
        detail = _banned_name(name, as_value=True) if through_import else _banned_builtin(name)
        if detail is not None:
            return detail
    return _listing(node, name, parents, resolver)


def _literal_power(node: ast.BinOp | ast.AugAssign) -> bool:
    """The ** rule: an int literal base and an int literal exponent >= 0, nothing else."""
    if isinstance(node, ast.AugAssign):
        return False
    left, right = node.left, node.right
    return (
        isinstance(left, ast.Constant)
        and type(left.value) is int
        and isinstance(right, ast.Constant)
        and type(right.value) is int
        and right.value >= 0
    )


def _star_import(node: ast.AST) -> bool:
    return isinstance(node, ast.ImportFrom) and any(alias.name == "*" for alias in node.names)


def _is_set(node: ast.expr, resolver: Resolver) -> bool:
    if isinstance(node, ast.Set | ast.SetComp):
        return True
    return isinstance(node, ast.Call) and _plain(resolver.qualified(node.func)) in SET_BUILDERS


def _orders_arguments(call: ast.Call, resolver: Resolver) -> bool:
    if isinstance(call.func, ast.Attribute) and call.func.attr in ORDERED_METHODS:
        return True
    name = _plain(resolver.qualified(call.func))
    return name is not None and (name in ORDERED_CONSUMERS or _in_module(name, ORDERED_MODULES))


def _iterated(node: ast.AST, resolver: Resolver) -> list[ast.expr]:
    """The expressions ``node`` iterates in order."""
    if isinstance(node, ast.For | ast.AsyncFor | ast.comprehension):
        return [node.iter]
    if isinstance(node, ast.Starred | ast.YieldFrom):
        return [node.value]
    if isinstance(node, ast.Assign) and any(
        isinstance(target, ast.Tuple | ast.List) for target in node.targets
    ):
        return [node.value]
    if isinstance(node, ast.Call) and _orders_arguments(node, resolver):
        return list(node.args)
    return []


def _lab1_shape(node: ast.AST, resolver: Resolver) -> tuple[int, str] | None:
    if isinstance(node, ast.Attribute) and node.attr in BANNED_DUNDERS:
        return node.lineno, f"banned call {node.attr}"
    if isinstance(node, ast.BinOp | ast.AugAssign) and isinstance(node.op, ast.Pow):
        return None if _literal_power(node) else (node.lineno, "** outside int literals")
    if isinstance(node, ast.ImportFrom) and _star_import(node):
        return node.lineno, f"star import from {node.module}"
    if isinstance(node, ast.Call):
        looked = _lookup_name(node, resolver)
        detail = None if looked is None else _banned_core(looked)
        return None if detail is None else (node.lineno, f"{detail} by getattr")
    return None


def _lab1_node(node: ast.AST, resolver: Resolver) -> list[tuple[int, str]]:
    found = [
        (item.lineno, "set iterated in order")
        for item in _iterated(node, resolver)
        if _is_set(item, resolver)
    ]
    shape = _lab1_shape(node, resolver)
    return found if shape is None else [*found, shape]


def _lab1(
    tree: ast.Module, label: str, resolver: Resolver, parents: _Parents, kernels: frozenset[str]
) -> list[Violation]:
    del kernels
    imported = _imported(tree)
    findings = [
        Violation(label, line, "LAB-1", detail)
        for line, target in _import_targets(tree)
        if (detail := _banned_name(_strip(target), as_value=False)) is not None
    ]
    for node in _outermost(tree, parents):
        reference = _lab1_reference(node, resolver, parents, imported)
        if reference is not None:
            findings.append(Violation(label, node.lineno, "LAB-1", reference))
    for item in ast.walk(tree):
        findings.extend(
            Violation(label, line, "LAB-1", detail) for line, detail in _lab1_node(item, resolver)
        )
    return findings


# LAB-3 ------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class _Scope:
    """What LAB-3 knows about one module."""

    resolver: Resolver
    parents: _Parents
    kernels: frozenset[str]
    defined: frozenset[str]
    imported: frozenset[str]


def _defined_names(tree: ast.Module) -> frozenset[str]:
    return frozenset(node.name for node in ast.walk(tree) if isinstance(node, _Definition))


def _calls(node: ast.expr, resolver: Resolver, name: str) -> bool:
    return isinstance(node, ast.Call) and _plain(resolver.qualified(node.func)) == name


def _from_l0(node: ast.expr, resolver: Resolver) -> bool:
    name = resolver.qualified(node)
    return name is not None and _in_module(name, (L0_PACKAGE,))


def _is_method(node: _Definition, scope: _Scope) -> bool:
    """A def directly in a class body that is no @staticmethod: reached through its owner."""
    if isinstance(node, ast.ClassDef) or not isinstance(scope.parents.get(node), ast.ClassDef):
        return False
    return not any(_is_staticmethod(item, scope.resolver) for item in node.decorator_list)


def _is_staticmethod(decorator: ast.expr, resolver: Resolver) -> bool:
    return _plain(resolver.qualified(decorator)) == "staticmethod"


def _factory_call(call: ast.Call, resolver: Resolver) -> bool:
    """A callable factory applied to anything but an L0 name (``partial(impl)``).

    A factory called with options first returns the decorator: ``lru_cache(maxsize=8)(impl)``.
    """
    func = call.func
    while isinstance(func, ast.Call):
        func = func.func
    if _plain(resolver.qualified(func)) not in CALLABLE_FACTORIES:
        return False
    return not (call.args and _from_l0(call.args[0], resolver))


def _builds_callable(value: ast.expr, scope: _Scope) -> bool:
    """True if ``value`` is a callable the lab builds or brings from outside L0."""
    if isinstance(value, ast.Lambda):
        return True
    if isinstance(value, ast.Call):
        return _factory_call(value, scope.resolver)
    if isinstance(value, ast.Name | ast.Attribute):
        if _from_l0(value, scope.resolver):
            return False
        return _root(value) in scope.defined | scope.imported
    return False


def _kernel_imports(node: ast.Import | ast.ImportFrom, kernels: frozenset[str]) -> list[str]:
    """The kernel names an import binds to something outside trader_domain."""
    found: list[str] = []
    for alias in node.names:
        source: str | None
        if isinstance(node, ast.Import):
            bound, source = alias.asname or alias.name.split(".")[0], alias.name
        else:
            bound = alias.asname or alias.name
            source = node.module if node.level == 0 else None
        if bound in kernels and (source is None or not _in_module(source, (L0_PACKAGE,))):
            found.append(bound)
    return found


def _kernel_assignments(
    node: ast.Assign | ast.AnnAssign | ast.NamedExpr, scope: _Scope
) -> list[str]:
    targets: list[ast.expr] = node.targets if isinstance(node, ast.Assign) else [node.target]
    names = [item.id for item in targets if isinstance(item, ast.Name) and item.id in scope.kernels]
    value = node.value
    if not names or value is None:
        return []
    in_class = isinstance(scope.parents.get(node), ast.ClassDef)
    if in_class and not _calls(value, scope.resolver, "staticmethod"):
        return []  # a class attribute is reached through its owner, like a method
    return names if _builds_callable(value, scope) else []


def _kernel_bindings(node: ast.AST, scope: _Scope) -> list[str]:
    """The kernel names ``node`` defines again."""
    if isinstance(node, _Definition):
        refused = node.name in scope.kernels and not _is_method(node, scope)
        return [node.name] if refused else []
    if isinstance(node, ast.Import | ast.ImportFrom):
        return _kernel_imports(node, scope.kernels)
    if isinstance(node, ast.Assign | ast.AnnAssign | ast.NamedExpr):
        return _kernel_assignments(node, scope)
    return []


def _lab3(
    tree: ast.Module, label: str, resolver: Resolver, parents: _Parents, kernels: frozenset[str]
) -> list[Violation]:
    scope = _Scope(resolver, parents, kernels, _defined_names(tree), _imported(tree))
    return [
        Violation(label, node.lineno, "LAB-3", f"L0 kernel {name} defined again")
        for node in ast.walk(tree)
        if isinstance(node, ast.stmt | ast.expr)
        for name in _kernel_bindings(node, scope)
    ]


# LAB-5 ------------------------------------------------------------------------------------


def _is_bench(text: str) -> bool:
    """True if one word of ``text`` (split at non-alphanumerics and camelCase) is 'bench'."""
    return any(
        word.lower() == "bench" for piece in _SEPARATOR.split(text) for word in _WORD.findall(piece)
    )


def _docstrings(tree: ast.Module) -> set[ast.AST]:
    found: set[ast.AST] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Module | _Definition) and node.body:
            first = node.body[0]
            if isinstance(first, ast.Expr) and _literal(first.value) is not None:
                found.add(first.value)
    return found


def _texts(node: ast.AST) -> list[str]:
    """The identifiers ``node`` carries: every str field and every str item of a list field."""
    found: list[str] = []
    for _, value in ast.iter_fields(node):
        if isinstance(value, str):
            found.append(value)
        elif isinstance(value, list):
            found.extend(item for item in value if isinstance(item, str))
    return found


def _constant_text(node: ast.Constant) -> str | None:
    if isinstance(node.value, str):
        return node.value
    if isinstance(node.value, bytes):
        return node.value.decode("latin-1")
    return None


def _lab5(
    tree: ast.Module, label: str, resolver: Resolver, parents: _Parents, kernels: frozenset[str]
) -> list[Violation]:
    del resolver, parents, kernels
    docstrings = _docstrings(tree)
    findings: list[Violation] = []
    for node in ast.walk(tree):
        line: int = getattr(node, "lineno", 1)
        if isinstance(node, ast.Constant):
            text = _constant_text(node)
            if text is not None and node not in docstrings and _is_bench(text):
                findings.append(Violation(label, line, "LAB-5", "bench string"))
            continue
        bench = [text for text in _texts(node) if _is_bench(text)]
        if bench:
            findings.append(Violation(label, line, "LAB-5", f"bench name {bench[0]}"))
    return findings


# LAB-6 ------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class _Files:
    """What LAB-6 knows about one module."""

    resolver: Resolver
    parents: _Parents
    imported: frozenset[str]
    zips: frozenset[str]
    paths: frozenset[str]


def _writes_by_name(name: str) -> bool:
    return _in_module(name, ALWAYS_WRITERS) or _in_module(name, WRITE_MODULES)


def _judged_names() -> frozenset[str]:
    return MODE_OPENERS | frozenset(MEMMAP_OPENERS) | {OS_OPEN, BASIC_CONFIG}


def _method_names() -> frozenset[str]:
    """Every method name LAB-6 judges by its use: the write methods, the target methods, open."""
    return WRITE_METHODS | TARGET_METHODS | {OPEN_METHOD}


def _hides_mode(call: ast.Call, position: int, keyword: str = "mode") -> bool:
    """True if ``*args`` or ``**kwargs`` can hold the mode of ``call``."""
    if any(isinstance(item, ast.Starred) for item in call.args[: position + 1]):
        return True
    unnamed = any(item.arg is None for item in call.keywords)
    return unnamed and argument(call, position, keyword) is None


def _judge_mode(call: ast.Call, position: int) -> str | None:
    """Why the opener ``call`` writes (its mode at ``position`` or ``mode=``), or None."""
    if _hides_mode(call, position):
        return "open with arguments that hide the mode"
    mode = argument(call, position, "mode")
    if mode is None:
        return None
    text = _literal(mode)
    if text is None:
        return "open with a mode that is not a literal"
    access = re.split(r"[:|]", text)[0]  # tarfile: "r:xz" reads, "w:gz" writes
    return f"open in mode {text!r}" if _WRITE_MODE.search(access) else None


def _ambiguous_open(call: ast.Call) -> str | None:
    """``x.open(...)`` on any receiver: Path.open(mode) or a module's open(path, mode).

    A mode keyword or a mode-shaped literal first argument is the method form; otherwise the
    second argument is the function form; a single non-literal argument fails closed.
    """
    first = call.args[0] if call.args else None
    text = None if first is None else _literal(first)
    named = any(keyword.arg == "mode" for keyword in call.keywords)
    if named or (text is not None and _MODE_SHAPE.fullmatch(text)):
        return _judge_mode(call, 0)
    if len(call.args) > 1 or first is None or text is not None:
        return _judge_mode(call, 1)
    return "open with a mode that is not a literal"


def _flag_names(node: ast.expr) -> set[str] | None:
    """The O_* names of a flags expression made only of O_* names joined by ``|``, else None."""
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
        left, right = _flag_names(node.left), _flag_names(node.right)
        return None if left is None or right is None else left | right
    name = None
    if isinstance(node, ast.Attribute):
        name = node.attr
    elif isinstance(node, ast.Name):
        name = node.id
    return {name} if name is not None and name.startswith("O_") else None


def _os_open_writes(call: ast.Call) -> bool:
    flags = argument(call, 1, "flags")
    names = None if flags is None else _flag_names(flags)
    return names is None or not names <= OS_READ_FLAGS


def _basic_config_writes(call: ast.Call) -> str | None:
    if any(keyword.arg == "filename" for keyword in call.keywords):
        return "logging.basicConfig with a filename"
    return "logging.basicConfig with hidden arguments" if has_star_expansion(call) else None


def _judge_memmap(name: str, call: ast.Call) -> str | None:
    """Why the numpy memory map ``call`` writes the file, or None.

    The mode is its MEMMAP_OPENERS place or keyword; an absent mode is the signature default.
    An explicit None maps nothing (numpy.load) or is refused by numpy itself (memmap).
    """
    position, keyword, default = MEMMAP_OPENERS[name]
    if _hides_mode(call, position, keyword):
        return f"{name} with arguments that hide the mode"
    mode = argument(call, position, keyword)
    if mode is None:
        text = default
    elif isinstance(mode, ast.Constant) and mode.value is None:
        text = None
    else:
        text = _literal(mode)
        if text is None:
            return f"{name} with a mode that is not a literal"
    if text is None or text in MEMMAP_READ_MODES:
        return None
    return f"{name} maps the file in mode {text!r}"


def _judge_opener(name: str, call: ast.Call | None) -> str | None:
    if call is None:
        return f"{name} used other than as a direct call"
    if name == OS_OPEN:
        return "os.open with write flags" if _os_open_writes(call) else None
    if name == BASIC_CONFIG:
        return _basic_config_writes(call)
    if name in MEMMAP_OPENERS:
        return _judge_memmap(name, call)
    return _judge_mode(call, 1)


def _zip_receiver(node: ast.expr | None, zips: frozenset[str], resolver: Resolver) -> bool:
    if isinstance(node, ast.Name):
        return node.id in zips
    return isinstance(node, ast.Call) and _plain(resolver.qualified(node.func)) in ZIP_CONSTRUCTORS


def _base(node: ast.expr) -> ast.expr:
    """The expression a dotted chain starts at: a name, a call, a subscript, a literal."""
    while isinstance(node, ast.Attribute):
        node = node.value
    return node


def _path_call(node: ast.Call, resolver: Resolver) -> bool:
    """A call that returns a path, an archive or a file: a PATH_MODULES name or a mode opener."""
    name = _plain(resolver.qualified(node.func))
    return name is not None and (_in_module(name, PATH_MODULES) or name in MODE_OPENERS)


def _path_like(
    node: ast.expr | None, resolver: Resolver, imported: frozenset[str], paths: frozenset[str]
) -> bool:
    """True if ``node`` may be a path or an archive (the LAB-6 module docstring lists the forms)."""
    if node is None:
        return False
    name = resolver.qualified(node)
    if name is not None and _in_module(name, (L0_PACKAGE,)):
        return False  # L0 does no I/O (S4): its names are data and kernels, never a path
    base = _base(node)
    if isinstance(base, ast.Name):
        return base.id in imported or base.id in paths
    if isinstance(base, ast.BinOp) and isinstance(base.op, ast.Div):
        return _path_like(base.left, resolver, imported, paths)
    return isinstance(base, ast.Call) and _path_call(base, resolver)


def _path_names(tree: ast.Module, resolver: Resolver, imported: frozenset[str]) -> frozenset[str]:
    """The names this module binds to a path-like value, followed to a fixed point."""
    bindings = [
        (target.id, value)
        for node in ast.walk(tree)
        for target, value in _bound_values(node)
        if isinstance(target, ast.Name) and value is not None
    ]
    found: frozenset[str] = frozenset()
    while True:
        grown = found | {
            name for name, value in bindings if _path_like(value, resolver, imported, found)
        }
        if grown == found:
            return found
        found = grown


def _bound_values(node: ast.AST) -> list[tuple[ast.expr, ast.expr | None]]:
    """(target, value) of every binding ``node`` makes by =, annotated =, := or ``with as``."""
    if isinstance(node, ast.Assign):
        return [(target, node.value) for target in node.targets]
    if isinstance(node, ast.AnnAssign | ast.NamedExpr):
        return [(node.target, node.value)]
    if isinstance(node, ast.withitem) and node.optional_vars is not None:
        return [(node.optional_vars, node.context_expr)]
    return []


def _zip_names(tree: ast.Module, resolver: Resolver) -> frozenset[str]:
    """The names this module binds to a new ZipFile."""
    return frozenset(
        target.id
        for node in ast.walk(tree)
        for target, value in _bound_values(node)
        if isinstance(target, ast.Name)
        and value is not None
        and _zip_receiver(value, frozenset(), resolver)
    )


def _copy_or_replace(attr: str, name: str | None, call: ast.Call) -> str | None:
    if name in VALUE_REPLACES or name in VALUE_COPIES:
        return None
    one_target = len(call.args) == 1 and not call.keywords
    writes = one_target if attr == "replace" else bool(call.args)
    return f".{attr}(target)" if writes else None


def _called_method(
    attr: str, name: str | None, call: ast.Call, receiver: ast.expr | None, files: _Files
) -> str | None:
    """Why the call ``call`` of the method ``attr`` of ``receiver`` writes, or None."""
    if attr in WRITE_METHODS:
        return f".{attr}()"
    if attr == OPEN_METHOD:
        return _ambiguous_open(call)
    if attr == "write":
        on_zip = _zip_receiver(receiver, files.zips, files.resolver)
        return ".write() on a zip archive" if on_zip else None
    return _copy_or_replace(attr, name, call) if attr in TARGET_METHODS else None


def _method_value(
    attr: str, name: str | None, receiver: ast.expr | None, files: _Files
) -> str | None:
    """Why the method ``attr`` of ``receiver``, taken as a value and not called, may write."""
    if attr == "write":
        on_zip = _zip_receiver(receiver, files.zips, files.resolver)
        return ".write of a zip archive used other than as a direct call" if on_zip else None
    if attr not in _method_names() or name in VALUE_REPLACES or name in VALUE_COPIES:
        return None
    if attr not in FIELD_NAMES:
        return f".{attr} used other than as a direct call"
    if _path_like(receiver, files.resolver, files.imported, files.paths):
        return f".{attr} of a path used other than as a direct call"
    return None  # a data field read (bar.open, stress.move) on a receiver of unknown type


def _write_reference(node: _Reference, files: _Files) -> str | None:
    name = _plain(files.resolver.qualified(node))
    call = _call_of(node, files.parents)
    if name is not None and _writes_by_name(name):
        return name
    if name is not None and name in _judged_names():
        return _judge_opener(name, call)
    if not isinstance(node, ast.Attribute):
        return None
    if call is not None:
        return _called_method(node.attr, name, call, node.value, files)
    return _method_value(node.attr, name, node.value, files)


def _getattr_write(call: ast.Call, files: _Files) -> str | None:
    """``getattr(x, 'name')``: judged as a call when called in place, else as a value."""
    text = _literal(call.args[1]) if len(call.args) > 1 else None
    if text is None:
        return None
    looked = _lookup_name(call, files.resolver)
    if looked is not None and (_writes_by_name(looked) or looked in _judged_names()):
        return f"getattr of {looked}"
    receiver = call.args[0]
    applied = _call_of(call, files.parents)
    if applied is not None:
        detail = _called_method(text, looked, applied, receiver, files)
    else:
        detail = _method_value(text, looked, receiver, files)
    return None if detail is None else f"getattr of {detail}"


def _applied_receiver(call: ast.Call, parents: _Parents) -> ast.expr | None:
    """``x`` of ``getter(...)(x)``: the object a name getter is applied to, or None."""
    applied = _call_of(call, parents)
    return applied.args[0] if applied is not None and applied.args else None


def _attr_getter_write(call: ast.Call, files: _Files) -> str | None:
    """operator.attrgetter: each literal dotted name, judged as a value or, in place, a call."""
    receiver = _applied_receiver(call, files.parents)
    applied = _call_of(call, files.parents)
    invoked: ast.Call | None = None
    if applied is not None and len(call.args) == 1:
        invoked = _call_of(applied, files.parents)  # attrgetter('name')(x)(...) calls x.name
    for text in (item for item in map(_literal, call.args) if item is not None):
        segments = text.split(".")
        for index, segment in enumerate(segments):
            last = index == len(segments) - 1
            if invoked is not None and last:
                detail = _called_method(segment, None, invoked, receiver, files)
            else:
                detail = _method_value(segment, None, receiver, files)
            if detail is not None:
                return f"operator.attrgetter of {text!r}: {detail}"
    return None


def _method_caller_write(call: ast.Call, files: _Files) -> str | None:
    """operator.methodcaller(name, *args) calls ``x.name(*args)``: judged as that call."""
    method = _literal(call.args[0]) if call.args else None
    if method is None:
        return None
    invoked = ast.Call(func=call.func, args=call.args[1:], keywords=call.keywords)
    receiver = _applied_receiver(call, files.parents)
    detail = _called_method(method, None, invoked, receiver, files)
    return None if detail is None else f"operator.methodcaller of {method!r}: {detail}"


def _write_lookup(call: ast.Call, files: _Files) -> str | None:
    """A writer reached by a literal name: getattr, operator.methodcaller, operator.attrgetter."""
    func = _plain(files.resolver.qualified(call.func))
    if func == "getattr":
        return _getattr_write(call, files)
    if func not in NAME_GETTERS:
        return None
    if func == METHOD_CALLER:
        return _method_caller_write(call, files)
    return _attr_getter_write(call, files)


def _lab6(
    tree: ast.Module, label: str, resolver: Resolver, parents: _Parents, kernels: frozenset[str]
) -> list[Violation]:
    del kernels
    if label in WRITE_HOMES:
        return []
    imported = _imported(tree)
    paths = _path_names(tree, resolver, imported)
    files = _Files(resolver, parents, imported, _zip_names(tree, resolver), paths)
    findings: list[Violation] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import | ast.ImportFrom):
            hit = next((t for t in _targets_of(node) if _in_module(t, WRITE_MODULES)), None)
            if hit is not None:
                findings.append(Violation(label, node.lineno, "LAB-6", f"write module {hit}"))
        elif isinstance(node, ast.Call):
            looked = _write_lookup(node, files)
            if looked is not None:
                findings.append(Violation(label, node.lineno, "LAB-6", f"file write {looked}"))
    for reference in _outermost(tree, parents):
        written = _write_reference(reference, files)
        if written is not None:
            findings.append(Violation(label, reference.lineno, "LAB-6", f"file write {written}"))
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
