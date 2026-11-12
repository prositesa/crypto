"""FN23 static durability rules over the tracked core source (PLAN FN23 "Static tests").

FN23's fsync-EIO rule is "never retry an fsync": after a failed fsync the kernel may drop the dirty
pages and clear the error, so a second fsync can succeed over lost data. The writers of /data write
a temporary file, fsync it, rename it and fsync the directory, each once. SQLite finds its sidecar
files by NAME only, so code that names them can split a database from its WAL. Three AST scanners
hold these rules over the source; each is proven able to fail before it is applied to the tree:

    DUR-1  no fsync call lexically inside a ``for``/``async for``/``while`` body, a comprehension,
           an ``except`` handler or a ``finally`` block. An fsync call is ``x.fsync(...)`` or
           ``x.fdatasync(...)`` on any receiver, or a call of a name bound to ``os.fsync`` or
           ``os.fdatasync`` (``from os import fsync as f``, ``f = os.fsync``, tuple unpacking
           included). A retry can also go through a call: a function or method of the same
           module whose body (nested definitions included) holds an fsync call is a WRAPPER,
           and a call of a wrapper by its plain name or as ``self.<name>`` inside an ``except``
           handler or a ``finally`` block (a loop there included) is a finding too
           (``except OSError: return self._take_spare()``). Not followed: a wrapper called in a
           loop body outside a handler (the loop clause is judged on direct calls only), a
           wrapper of a wrapper, another receiver (``cls.x``, ``other.x``) and calls across
           modules. Scope: FSYNC_SCOPE, one unit per package or journal.
    DUR-2  no code names ``*-wal`` or ``*-shm`` except the store's own derivation. A string or
           bytes constant outside docstrings (f-string parts included) holds the token ``-wal`` or
           ``-shm`` when no letter, digit or underscore follows it (lesson 51: ``-walk`` is no
           token). The token NAMES a file when it starts the constant or part (a suffix:
           ``path + "-wal"``, ``f"{db}-wal"``) or is glued to the character before it
           (``core.db-wal``); after a space it is a WORD of a sentence and names no path. Names:
           only SIDECAR_NAME_ALLOWLIST, the two suffix constants database_file.py derives every
           sidecar path from. Words: only inside the store package (its refusal messages). The
           derivation (SIDECAR_API) is used only by SIDECAR_API_CONSUMERS.
    DUR-3  no plain write-mode file open: builtin ``open``, ``io.open``, ``os.fdopen`` or
           ``x.open`` (Path.open) with a mode holding w, a, x or + (or a mode that is not a
           literal), and no ``x.write_text`` or ``x.write_bytes``. The atomic writers of /data
           use ``os.open`` (O_EXCL temporary, fsync, rename, directory fsync) and are outside
           this rule. The exceptions are the closed FILE_WRITE_ALLOWLIST, each entry with its
           reason and target path; the target is a relative literal of the entry's module (never
           under /data) and only that module names the writing function. ``x.open(...)`` whose
           mode is neither a keyword nor a literal first argument is another ``open`` method (a
           connection, a journal) and is not judged.

Scope decisions:
  * DUR-2 and DUR-3 scan CORE_ROOTS (src/trader and src/trader_domain). The safe box
    (src/trader_safebox) is a separate component outside core with its own vault and its own
    gate journal; that journal keeps its own SQLite index and lists the index's ``-wal`` and
    ``-shm`` names in its own allowed-entry set (gate/journal.py OWN_ENTRIES). The core store
    rule does not govern it, so it is out of scope by this decision, not allowlisted.
  * DUR-1 is not widened to all of src/trader: other modules (the service writers and the
    emergency-config store among them) were measured on 2026-11-13 with fsync calls in loops
    and finally blocks, outside FN23's store-and-journals scope.
  * DUR-2 scans words as well as names, so a sentence that speaks of the sidecars outside the
    store is a finding too; the store's own refusal messages are words inside the store.

The measured tree (2026-11-13, by reading) holds DUR-1 findings in other owners' files. They are
reported to the coordinator as a blocker. The rule is neither narrowed nor allowlisted here, and
the real-tree DUR-1 test stays RED in these two units until the owners change the product or the
coordinator narrows the loop clause (for example to a loop-invariant fsync argument):
  * execution/ejournal.py:382 (except handler, through _take_spare) and :417 (loop body): the
    one real same-fd retry. ``_open_active`` fsyncs the directory fd at :370. When that fails with
    ENOSPC or EDQUOT, its handler calls ``_take_spare``, which fsyncs the same directory fd at
    :417 (the loop there is incidental: return or raise follows that fsync). ``__init__`` then
    reaches ``_prepare_spares``, which fsyncs that directory fd once more at :458.
  * execution/ejournal.py:447 (loop body): ``_prepare_spares`` fsyncs each distinct spare file
    once (ENOSPC returns, any other error raises). It is lexically in a loop but is not a retry.
  * admin/audit/replay.py:665 (finally handler): ``_copy_raw`` unlinks its pending copy and
    fsyncs the directory after the copy's own fsync at :643 or :646 may have failed. That is a
    write after a failed fsync on another fd, not a same-fd retry.

Each control runs its scanner on concrete fixture source, violating and clean, and each named
mutant of the scanners (one exact replacement of a whole line of this file's own source, loaded
from tmp_path) turns at least one control RED (lessons 46, 81). The real-tree tests parse the
source only; no product module is imported or executed.
"""

import ast
import importlib.util
import re
import sys
from collections.abc import Callable, Iterator
from functools import cache, partial
from pathlib import Path, PurePosixPath
from types import ModuleType
from typing import Final, NamedTuple

import pytest

from tests.conftest import PROJECT_ROOT

# ---------------------------------------------------------------------------------------------
# The scope of the rules
# ---------------------------------------------------------------------------------------------
CORE_ROOTS: Final = ("src/trader", "src/trader_domain")
"""DUR-2 and DUR-3 scan core; the safe box is outside it (module docstring)."""


class FsyncScope(NamedTuple):
    """One DUR-1 unit: its source paths, a class it must define ("" for a package) and whether it
    writes durably, so that its source must hold fsync calls or the scan would pass vacuously."""

    paths: tuple[str, ...]
    defines: str
    durable: bool


FSYNC_SCOPE: Final = {
    "trader.store": FsyncScope(("src/trader/store",), "", durable=True),
    "execution.ejournal": FsyncScope(
        ("src/trader/execution/ejournal.py",), "EmergencyJournal", durable=True
    ),
    "execution.volatile": FsyncScope(
        ("src/trader/execution/volatile.py",), "VolatileJournal", durable=False
    ),
    "admin.audit": FsyncScope(("src/trader/admin/audit",), "JournalArchive", durable=True),
    "sys.power": FsyncScope(("src/trader/sys/power",), "", durable=True),
    "sys.preflight": FsyncScope(("src/trader/sys/preflight",), "", durable=True),
}
"""The store, the emergency journal, the in-memory VolatileJournal (it holds no fsync: it never
writes durably), the admin audit journal (the external anchor and the emergency-journal archive),
the power records and FN23's own install anchor."""

# ---------------------------------------------------------------------------------------------
# DUR-1: no fsync retry
# ---------------------------------------------------------------------------------------------
FSYNC_CALL_NAMES: Final = frozenset({"fsync", "fdatasync"})
OS_MODULES: Final = frozenset({"os", "posix"})
COMPREHENSIONS: Final = (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)
HANDLERS: Final = frozenset({"except handler", "finally handler"})
"""The retry places where a call of a wrapper is judged as well as a direct fsync call."""
FUNCTIONS: Final = (ast.FunctionDef, ast.AsyncFunctionDef)
SELF: Final = "self"


def _is_fsync_reference(node: ast.expr) -> bool:
    """``os.fsync`` or ``os.fdatasync`` named as a value, not called."""
    return isinstance(node, ast.Attribute) and node.attr in FSYNC_CALL_NAMES


def _bound_fsync_names(target: ast.expr, value: ast.expr) -> list[str]:
    """The names ``target = value`` binds to an fsync function (tuple unpacking included)."""
    if isinstance(target, ast.Tuple) and isinstance(value, ast.Tuple):
        pairs = zip(target.elts, value.elts, strict=False)
        return [name for inner, given in pairs for name in _bound_fsync_names(inner, given)]
    if isinstance(target, ast.Name) and _is_fsync_reference(value):
        return [target.id]
    return []


def fsync_aliases(tree: ast.Module) -> frozenset[str]:
    """Names bound to an fsync function anywhere in ``tree``, by import or by assignment."""
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module in OS_MODULES:
            names.update(
                alias.asname or alias.name for alias in node.names if alias.name in FSYNC_CALL_NAMES
            )
        elif isinstance(node, ast.Assign):
            names.update(
                name for target in node.targets for name in _bound_fsync_names(target, node.value)
            )
    return frozenset(names)


def _is_fsync_call(call: ast.Call, aliases: frozenset[str]) -> bool:
    """``x.fsync(...)`` or ``x.fdatasync(...)`` on any receiver, or a call of an alias."""
    func = call.func
    if isinstance(func, ast.Attribute):
        return func.attr in FSYNC_CALL_NAMES
    return isinstance(func, ast.Name) and func.id in aliases


def _retry_context(node: ast.AST, field: str) -> str:
    """The retry place that ``field`` of ``node`` opens, or "" when it opens none."""
    if isinstance(node, (ast.For, ast.AsyncFor, ast.While)) and field == "body":
        return "loop body"
    if isinstance(node, COMPREHENSIONS) and field in {"elt", "key", "value"}:
        return "comprehension"
    if isinstance(node, ast.ExceptHandler) and field == "body":
        return "except handler"
    if isinstance(node, (ast.Try, ast.TryStar)) and field == "finalbody":
        return "finally handler"
    return ""


def fsync_wrappers(tree: ast.Module) -> frozenset[str]:
    """Names of the functions and methods of ``tree`` whose body (nested definitions included)
    holds an fsync call: calling one of them fsyncs."""
    aliases = fsync_aliases(tree)
    return frozenset(
        node.name
        for node in ast.walk(tree)
        if isinstance(node, FUNCTIONS)
        and any(
            isinstance(inner, ast.Call) and _is_fsync_call(inner, aliases)
            for inner in ast.walk(node)
        )
    )


def _wrapper_called(call: ast.Call, wrappers: frozenset[str]) -> str:
    """The wrapper ``call`` calls by its plain name or as ``self.<name>``, else ""."""
    func = call.func
    name = ""
    if isinstance(func, ast.Name):
        name = func.id
    elif isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name):
        name = func.attr if func.value.id == SELF else ""
    return name if name in wrappers else ""


def _retry_site(
    call: ast.Call, where: str, handler: str, aliases: frozenset[str], wrappers: frozenset[str]
) -> list[tuple[int, str]]:
    """The finding of ``call``: a direct fsync call in any retry place (``where``, the innermost
    one), or a call of a wrapper anywhere inside an except or finally handler (``handler``, the
    innermost one), else none."""
    if where and _is_fsync_call(call, aliases):
        return [(call.lineno, where)]
    wrapper = _wrapper_called(call, wrappers) if handler else ""
    return [(call.lineno, f"{handler}, through {wrapper}")] if wrapper else []


def fsync_retry_sites(tree: ast.Module) -> list[tuple[int, str]]:
    """Every fsync call lexically inside a retry place, (line, the innermost such place), and
    every call of a wrapper inside an except or finally handler, (line, "<handler>, through
    <wrapper>")."""
    aliases = fsync_aliases(tree)
    wrappers = fsync_wrappers(tree)
    found: list[tuple[int, str]] = []
    pending: list[tuple[ast.AST, str, str]] = [(tree, "", "")]
    while pending:
        node, where, handler = pending.pop()
        if isinstance(node, ast.Call):
            found.extend(_retry_site(node, where, handler, aliases, wrappers))
        for field, value in ast.iter_fields(node):
            opened = _retry_context(node, field)
            place = opened or where
            handled = opened if opened in HANDLERS else handler
            children = value if isinstance(value, list) else [value]
            pending.extend(
                (child, place, handled) for child in children if isinstance(child, ast.AST)
            )
    return sorted(found)


def _fsync_call_lines(tree: ast.Module) -> list[int]:
    """Lines of every fsync call of ``tree``, wherever it is (the non-vacuity count)."""
    aliases = fsync_aliases(tree)
    return [
        node.lineno
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and _is_fsync_call(node, aliases)
    ]


# ---------------------------------------------------------------------------------------------
# DUR-2: only the store derivation names the SQLite sidecars
# ---------------------------------------------------------------------------------------------
SIDECAR_TOKEN: Final = re.compile(r"-(?:wal|shm)(?![0-9A-Za-z_])")
DOCSTRING_OWNERS: Final = (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
STORE_CONSTANTS: Final = "src/trader/store/constants.py"
SIDECAR_WORD_PACKAGE: Final = "src/trader/store/"


class AllowedName(NamedTuple):
    """The exact constant a bound sidecar name may hold, and why."""

    text: str
    reason: str


SIDECAR_NAME_ALLOWLIST: Final = {
    (STORE_CONSTANTS, "SQLITE_WAL_SUFFIX"): AllowedName(
        "-wal", "the WAL suffix database_file.sqlite_sidecar_paths derives every WAL path from"
    ),
    (STORE_CONSTANTS, "SQLITE_SHM_SUFFIX"): AllowedName(
        "-shm", "the shared-memory suffix database_file.sqlite_sidecar_paths derives from"
    ),
}
SIDECAR_API: Final = frozenset(
    {"SQLITE_WAL_SUFFIX", "SQLITE_SHM_SUFFIX", "SQLITE_SIDECAR_SUFFIXES", "sqlite_sidecar_paths"}
)
SIDECAR_API_CONSUMERS: Final = {
    STORE_CONSTANTS: "defines SQLITE_WAL_SUFFIX and SQLITE_SHM_SUFFIX",
    "src/trader/store/database_file.py": "the one derivation (sqlite_sidecar_paths) and its checks",
    "src/trader/store/store.py": "hands the derived names to the mount-point refusal (volume.py)",
}


def _docstring_ids(tree: ast.Module) -> frozenset[int]:
    """ids of the docstring constants: the first statement of a module, class or function."""
    found: set[int] = set()
    for node in ast.walk(tree):
        first = node.body[0] if isinstance(node, DOCSTRING_OWNERS) and node.body else None
        if (
            isinstance(first, ast.Expr)
            and isinstance(first.value, ast.Constant)
            and isinstance(first.value.value, str)
        ):
            found.add(id(first.value))
    return frozenset(found)


def _binding(node: ast.AST) -> tuple[str, ast.expr] | None:
    """(name, value) of ``name = value`` or ``name: T = value``, else None."""
    if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
        return None if node.value is None else (node.target.id, node.value)
    if isinstance(node, ast.Assign) and len(node.targets) == 1:
        target = node.targets[0]
        return (target.id, node.value) if isinstance(target, ast.Name) else None
    return None


def _bindings(tree: ast.Module) -> dict[int, str]:
    """id of an assigned value -> the plain name it is assigned to."""
    pairs = [_binding(node) for node in ast.walk(tree)]
    return {id(pair[1]): pair[0] for pair in pairs if pair is not None}


def _constant_text(value: object) -> str:
    """The text of a string or bytes constant (one character per byte), else ""."""
    if isinstance(value, str):
        return value
    if isinstance(value, bytes):
        return value.decode("latin-1")
    return ""


def _mention_kind(text: str, start: int) -> str:
    """ "name" when the token starts the text or is glued to the character before it, "word"
    when a space precedes it (a word of a sentence)."""
    if start == 0 or not text[start - 1].isspace():
        return "name"
    return "word"


def sidecar_mentions(tree: ast.Module) -> list[tuple[int, str, str, str]]:
    """Every sidecar token outside docstrings: (line, kind, bound name or "", constant text)."""
    skipped = _docstring_ids(tree)
    bindings = _bindings(tree)
    found: list[tuple[int, str, str, str]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and id(node) not in skipped:
            text = _constant_text(node.value)
            binding = bindings.get(id(node), "")
            found.extend(
                (node.lineno, _mention_kind(text, match.start()), binding, text)
                for match in SIDECAR_TOKEN.finditer(text)
            )
    return sorted(found)


def sidecar_violations(
    label: str, mentions: list[tuple[int, str, str, str]]
) -> list[tuple[int, str]]:
    """The mentions of module ``label`` that DUR-2 refuses: (line, message)."""
    found: list[tuple[int, str]] = []
    for line, kind, binding, text in mentions:
        allowed = SIDECAR_NAME_ALLOWLIST.get((label, binding))
        if kind == "name" and (allowed is None or allowed.text != text):
            found.append((line, f"{label}:{line} names a SQLite sidecar: {text!r}"))
        elif kind == "word" and not label.startswith(SIDECAR_WORD_PACKAGE):
            found.append((line, f"{label}:{line} speaks of a SQLite sidecar: {text!r}"))
    return found


def _identifier(node: ast.Name | ast.Attribute | ast.alias) -> str | None:
    """The identifier a name, an attribute or an imported name uses."""
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    return node.name.rpartition(".")[2]


def name_references(tree: ast.Module, names: frozenset[str]) -> list[tuple[int, str]]:
    """Every use of an identifier in ``names``: (line, identifier)."""
    found: list[tuple[int, str]] = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.Name, ast.Attribute, ast.alias)):
            identifier = _identifier(node)
            if identifier is not None and identifier in names:
                found.append((node.lineno, identifier))
    return sorted(found)


# ---------------------------------------------------------------------------------------------
# DUR-3: no plain write-mode file open
# ---------------------------------------------------------------------------------------------
WRITE_MODE_CHARS: Final = frozenset("wax+")
OPEN_FUNCTIONS: Final = frozenset({"open", "fdopen"})
BUILTIN_OPEN_MODULES: Final = frozenset({"io", "builtins"})
WRITE_METHODS: Final = frozenset({"write_text", "write_bytes"})
WHOLE_FILE_WRITE: Final = "rewrites the whole file in place"
MODULE_SCOPE: Final = "<module>"


class AllowedWrite(NamedTuple):
    """The file an allowed plain write targets, and why it is allowed."""

    target: str
    reason: str


FILE_WRITE_ALLOWLIST: Final = {
    ("src/trader/config/export.py", "write_defaults_example", "Path.write_text"): AllowedWrite(
        "config/settings/defaults.export.toml",
        "the generated example of the registry defaults, written by the developer tool "
        "`python -m trader.config.export [PATH]` (the default target of its main()); the "
        "application never reads it (DP-05) and no other core module names the writer",
    ),
}


def _write_mode(mode: ast.expr | None) -> str | None:
    """Why ``mode`` writes, or None when it only reads (an absent mode reads)."""
    if mode is None:
        return None
    if not (isinstance(mode, ast.Constant) and isinstance(mode.value, str)):
        return "mode is not a literal"
    if WRITE_MODE_CHARS.intersection(mode.value):
        return f"mode {mode.value!r}"
    return None


def _judged(form: str, mode: ast.expr | None) -> tuple[str, str] | None:
    """(form, why) when ``mode`` writes, else None."""
    why = _write_mode(mode)
    return None if why is None else (form, why)


def _mode_argument(call: ast.Call, position: int) -> ast.expr | None:
    """The ``mode`` keyword, else the positional argument at ``position``, else None."""
    for keyword in call.keywords:
        if keyword.arg == "mode":
            return keyword.value
    return call.args[position] if position < len(call.args) else None


def _path_open(call: ast.Call) -> tuple[str, str] | None:
    """``x.open(...)`` judged as ``Path.open`` when its mode is a keyword or a literal first
    argument; another ``open`` method has no file mode to judge."""
    mode = _mode_argument(call, 0)
    named = any(keyword.arg == "mode" for keyword in call.keywords)
    if named or (isinstance(mode, ast.Constant) and isinstance(mode.value, str)):
        return _judged("Path.open", mode)
    return None


def _method_write(call: ast.Call, func: ast.Attribute) -> tuple[str, str] | None:
    """(form, why) for a write through a method or a module function, else None."""
    if func.attr in WRITE_METHODS:
        return f"Path.{func.attr}", WHOLE_FILE_WRITE
    receiver = func.value.id if isinstance(func.value, ast.Name) else ""
    if func.attr == "fdopen":
        return _judged("fdopen", _mode_argument(call, 1))
    if func.attr == "open" and receiver in BUILTIN_OPEN_MODULES:
        return _judged(f"{receiver}.open", _mode_argument(call, 1))
    if func.attr == "open" and receiver != "os":
        return _path_open(call)
    return None


def _file_write(call: ast.Call) -> tuple[str, str] | None:
    """(call form, why it writes) when ``call`` writes a file in place, else None."""
    func = call.func
    if isinstance(func, ast.Name) and func.id in OPEN_FUNCTIONS:
        return _judged(func.id, _mode_argument(call, 1))
    if isinstance(func, ast.Attribute):
        return _method_write(call, func)
    return None


def _scope_of(node: ast.AST, scope: str) -> str:
    """The qualified name inside ``node`` when it is a class or a function, else ``scope``."""
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        return node.name if scope == MODULE_SCOPE else f"{scope}.{node.name}"
    return scope


def file_writes(tree: ast.Module) -> list[tuple[int, str, str, str]]:
    """Every plain file write: (line, enclosing qualified name, call form, why it writes)."""
    found: list[tuple[int, str, str, str]] = []
    pending: list[tuple[ast.AST, str]] = [(tree, MODULE_SCOPE)]
    while pending:
        node, scope = pending.pop()
        if isinstance(node, ast.Call) and (write := _file_write(node)) is not None:
            form, why = write
            found.append((node.lineno, scope, form, why))
        inner = _scope_of(node, scope)
        pending.extend((child, inner) for child in ast.iter_child_nodes(node))
    return sorted(found)


def write_violations(label: str, writes: list[tuple[int, str, str, str]]) -> list[tuple[int, str]]:
    """The writes of module ``label`` that DUR-3 refuses: (line, message)."""
    return [
        (line, f"{label}:{line} {form} in {scope}: {why}")
        for line, scope, form, why in writes
        if (label, scope, form) not in FILE_WRITE_ALLOWLIST
    ]


# ---------------------------------------------------------------------------------------------
# Controls: each runs a scanner of ``subject`` (this module or a mutant of it) on fixture source
# ---------------------------------------------------------------------------------------------
def _src(*lines: str) -> str:
    """One fixture module made of ``lines``, numbered from 1."""
    return "\n".join(lines) + "\n"


class FsyncRow(NamedTuple):
    name: str
    source: str
    expected: tuple[tuple[int, str], ...]


class MentionRow(NamedTuple):
    name: str
    source: str
    expected: tuple[tuple[int, str, str, str], ...]


class ReferenceRow(NamedTuple):
    name: str
    source: str
    expected: tuple[tuple[int, str], ...]


class WriteRow(NamedTuple):
    name: str
    source: str
    expected: tuple[tuple[int, str, str, str], ...]


class RuleRow(NamedTuple):
    name: str
    label: str
    source: str
    expected_lines: tuple[int, ...]


FSYNC_ROWS: Final = (
    FsyncRow(
        "dur1_for_loop_retry",
        _src(
            "import os",
            "for attempt in range(3):",
            "    try:",
            "        os.fsync(fd)",
            "    except OSError:",
            "        continue",
            "    break",
        ),
        ((4, "loop body"),),
    ),
    FsyncRow(
        "dur1_while_fdatasync",
        _src("import os", "while True:", "    os.fdatasync(fd)", "    break"),
        ((3, "loop body"),),
    ),
    FsyncRow(
        "dur1_async_for_body",
        _src(
            "import os", "async def drain(fds):", "    async for fd in fds:", "        os.fsync(fd)"
        ),
        ((4, "loop body"),),
    ),
    FsyncRow(
        "dur1_except_retry",
        _src("import os", "try:", "    os.fsync(fd)", "except OSError:", "    os.fsync(fd)"),
        ((5, "except handler"),),
    ),
    FsyncRow(
        "dur1_finally_sync",
        _src("import os", "try:", "    write(fd)", "finally:", "    os.fsync(fd)"),
        ((5, "finally handler"),),
    ),
    FsyncRow(
        "dur1_except_star_and_finally",
        _src(
            "import os",
            "try:",
            "    write(fd)",
            "except* OSError:",
            "    os.fsync(fd)",
            "finally:",
            "    os.fsync(fd)",
        ),
        ((5, "except handler"), (7, "finally handler")),
    ),
    FsyncRow(
        "dur1_comprehension_sync",
        _src("import os", "synced = [os.fsync(fd) for fd in fds]"),
        ((2, "comprehension"),),
    ),
    FsyncRow(
        "dur1_assigned_alias",
        _src("import os", "_sync = os.fsync", "for fd in fds:", "    _sync(fd)"),
        ((4, "loop body"),),
    ),
    FsyncRow(
        "dur1_tuple_alias",
        _src(
            "import os",
            "_w_write, _w_fsync = os.write, os.fsync",
            "while pending():",
            "    _w_fsync(fd)",
        ),
        ((4, "loop body"),),
    ),
    FsyncRow(
        "dur1_imported_alias",
        _src("from os import fsync as flush", "for fd in fds:", "    flush(fd)"),
        ((3, "loop body"),),
    ),
    FsyncRow(
        "dur1_method_fsync",
        _src("for handle in handles:", "    handle.fsync()"),
        ((2, "loop body"),),
    ),
    FsyncRow(
        "dur1_writer_shape_clean",
        _src(
            "import os",
            "def write(fd, dir_fd, payload):",
            "    try:",
            "        offset = 0",
            "        while offset < len(payload):",
            "            offset += os.write(fd, payload[offset:])",
            "        os.fsync(fd)",
            "        os.replace('a', 'b')",
            "        os.fsync(dir_fd)",
            "    finally:",
            "        os.close(fd)",
            "try:",
            "    fd = os.open('a', os.O_RDWR)",
            "except OSError:",
            "    raise",
            "else:",
            "    os.fsync(fd)",
        ),
        (),
    ),
    FsyncRow(
        "dur1_wrapper_in_except_retry",
        _src(
            "import os",
            "def _fsync_once(fd):",
            "    os.fsync(fd)",
            "try:",
            "    _fsync_once(fd)",
            "except OSError:",
            "    _fsync_once(fd)",
        ),
        ((7, "except handler, through _fsync_once"),),
    ),
    FsyncRow(
        "dur1_method_wrapper_in_except",
        _src(
            "import os",
            "class Journal:",
            "    def _take_spare(self):",
            "        os.fsync(self.fd)",
            "    def _open_active(self):",
            "        try:",
            "            os.fsync(self.fd)",
            "        except OSError:",
            "            return self._take_spare()",
        ),
        ((9, "except handler, through _take_spare"),),
    ),
    FsyncRow(
        "dur1_async_wrapper_in_finally",
        _src(
            "import os",
            "class Sink:",
            "    async def _flush(self):",
            "        os.fsync(self.fd)",
            "    async def close(self):",
            "        try:",
            "            await self.drain()",
            "        finally:",
            "            await self._flush()",
        ),
        ((9, "finally handler, through _flush"),),
    ),
    FsyncRow(
        "dur1_wrapper_in_a_loop_in_except",
        _src(
            "import os",
            "def _fsync_once(fd):",
            "    os.fsync(fd)",
            "try:",
            "    _fsync_once(fd)",
            "except OSError:",
            "    for spare in spares:",
            "        _fsync_once(fd)",
        ),
        ((8, "except handler, through _fsync_once"),),
    ),
    FsyncRow(
        "dur1_wrapper_and_words_clean",
        _src(
            "import os",
            "class Recorder:",
            "    def write(self, fd):",
            "        os.fsync(fd)",
            "def _fsync_once(fd):",
            "    os.fsync(fd)",
            "for fd in fds:",
            "    _fsync_once(fd)",
            "    fsync_count = 1",
            "try:",
            "    _fsync_once(fd)",
            "except OSError:",
            "    log.write('fsync failed')",
        ),
        (),
    ),
)

PROSE: Final = "a second name gets its own -wal and -shm files"

MENTION_ROWS: Final = (
    MentionRow(
        "dur2_fstring_suffix",
        _src("def wal_of(database):", '    return f"{database}-wal"'),
        ((2, "name", "", "-wal"),),
    ),
    MentionRow(
        "dur2_concatenated_suffix",
        _src("def shm_of(path):", '    return path + "-shm"'),
        ((2, "name", "", "-shm"),),
    ),
    MentionRow(
        "dur2_glued_path",
        _src('WAL = "/data/state/core.db-wal"'),
        ((1, "name", "WAL", "/data/state/core.db-wal"),),
    ),
    MentionRow(
        "dur2_bytes_name",
        _src('RAW = b"core.db-shm"'),
        ((1, "name", "RAW", "core.db-shm"),),
    ),
    MentionRow(
        "dur2_dotted_copy",
        _src('COPY = "core.db-wal.bak"'),
        ((1, "name", "COPY", "core.db-wal.bak"),),
    ),
    MentionRow(
        "dur2_false_boundaries_clean",
        _src(
            'A = "-walk"',
            'B = "co-wallet"',
            'C = "-shmem"',
            'D = "core.db-wal_old"',
            'E = "turn-walrus"',
        ),
        (),
    ),
    MentionRow(
        "dur2_docstrings_clean",
        _src(
            '"""The ``-wal`` file of the module."""',
            "class Store:",
            '    """Keeps ``core.db-wal``."""',
            "    def files(self):",
            '        """The ``-wal`` and ``-shm`` files."""',
        ),
        (),
    ),
    MentionRow(
        "dur2_prose_words",
        _src(f'raise OSError("{PROSE}")'),
        ((1, "word", "", PROSE), (1, "word", "", PROSE)),
    ),
)

SIDECAR_RULE_ROWS: Final = (
    RuleRow(
        "dur2_names_bound_to_the_allowlist",
        STORE_CONSTANTS,
        _src(
            "from typing import Final",
            'SQLITE_WAL_SUFFIX: Final = "-wal"',
            'SQLITE_SHM_SUFFIX: Final = "core.db-shm"',
            'BACKUP_SUFFIX: Final = "-wal"',
        ),
        (3, 4),
    ),
    RuleRow(
        "dur2_allowlist_bound_to_its_file",
        "src/trader/store/volume.py",
        _src('SQLITE_WAL_SUFFIX = "-wal"', 'raise OSError("its own -wal file")'),
        (1,),
    ),
    RuleRow(
        "dur2_words_only_in_the_store",
        "src/trader/sys/backup.py",
        _src('raise OSError("copy the -wal file too")'),
        (1,),
    ),
)

REFERENCE_ROWS: Final = (
    ReferenceRow(
        "dur2_imported_api",
        _src("from trader.store.database_file import sqlite_sidecar_paths as paths"),
        ((1, "sqlite_sidecar_paths"),),
    ),
    ReferenceRow(
        "dur2_attribute_api",
        _src("import trader.store.constants as c", "WAL = c.SQLITE_WAL_SUFFIX"),
        ((2, "SQLITE_WAL_SUFFIX"),),
    ),
    ReferenceRow(
        "dur2_bare_api",
        _src("WAL, SHM = SQLITE_SIDECAR_SUFFIXES"),
        ((1, "SQLITE_SIDECAR_SUFFIXES"),),
    ),
    ReferenceRow(
        "dur2_lookalike_names_clean",
        _src("sqlite_sidecar_paths_seen = 0", "SQLITE_WAL_SUFFIX_LENGTH = 4"),
        (),
    ),
)

WRITE_ROWS: Final = (
    WriteRow(
        "dur3_open_w",
        _src(
            "def save(path, text):",
            '    with open(path, "w") as stream:',
            "        stream.write(text)",
        ),
        ((2, "save", "open", "mode 'w'"),),
    ),
    WriteRow(
        "dur3_open_keyword_a",
        _src("def log(path):", '    return open(path, mode="a", encoding="utf-8")'),
        ((2, "log", "open", "mode 'a'"),),
    ),
    WriteRow(
        "dur3_io_open_x",
        _src("import io", "def make(path):", '    return io.open(path, "x")'),
        ((3, "make", "io.open", "mode 'x'"),),
    ),
    WriteRow(
        "dur3_fdopen_plus",
        _src("import os", "def patch(fd):", '    return os.fdopen(fd, "r+")'),
        ((3, "patch", "fdopen", "mode 'r+'"),),
    ),
    WriteRow(
        "dur3_path_open_wb",
        _src(
            "from pathlib import Path",
            "class Dump:",
            "    def to(self, p):",
            '        with Path(p).open("wb") as stream:',
            '            stream.write(b"")',
        ),
        ((4, "Dump.to", "Path.open", "mode 'wb'"),),
    ),
    WriteRow(
        "dur3_write_text_bytes",
        _src("def put(p):", '    p.write_text("x", encoding="utf-8")', '    p.write_bytes(b"x")'),
        (
            (2, "put", "Path.write_text", WHOLE_FILE_WRITE),
            (3, "put", "Path.write_bytes", WHOLE_FILE_WRITE),
        ),
    ),
    WriteRow(
        "dur3_non_literal_mode",
        _src("def opened(path, mode):", "    return open(path, mode)"),
        ((2, "opened", "open", "mode is not a literal"),),
    ),
    WriteRow(
        "dur3_reads_clean",
        _src(
            "import os",
            "from pathlib import Path",
            "def reads(path, fd, name, dir_fd, link):",
            "    open(path)",
            '    open(path, "rb")',
            '    Path(path).open("rb")',
            '    os.fdopen(os.dup(fd), "rb")',
            "    os.open(name, os.O_WRONLY | os.O_CREAT, 0o600, dir_fd=dir_fd)",
            "    link.open(path)",
            "    link.open(deadline_ns=1)",
        ),
        (),
    ),
)

EXPORT_WRITER: Final = _src(
    "def write_defaults_example(path, text):", '    path.write_text(text, encoding="utf-8")'
)

WRITE_RULE_ROWS: Final = (
    RuleRow("dur3_export_allowed", "src/trader/config/export.py", EXPORT_WRITER, ()),
    RuleRow("dur3_export_other_file", "src/trader/config/other.py", EXPORT_WRITER, (2,)),
    RuleRow(
        "dur3_export_other_function",
        "src/trader/config/export.py",
        _src("def main(path, text):", '    path.write_text(text, encoding="utf-8")'),
        (2,),
    ),
    RuleRow(
        "dur3_export_other_form",
        "src/trader/config/export.py",
        _src("def write_defaults_example(path, data):", "    path.write_bytes(data)"),
        (2,),
    ),
)


def check_fsync(subject: ModuleType, row: FsyncRow) -> None:
    found = subject.fsync_retry_sites(ast.parse(row.source))
    assert found == list(row.expected), f"control {row.name}: {found}"


def check_mentions(subject: ModuleType, row: MentionRow) -> None:
    found = subject.sidecar_mentions(ast.parse(row.source))
    assert found == list(row.expected), f"control {row.name}: {found}"


def check_sidecar_rule(subject: ModuleType, row: RuleRow) -> None:
    mentions = subject.sidecar_mentions(ast.parse(row.source))
    lines = [line for line, _ in subject.sidecar_violations(row.label, mentions)]
    assert lines == list(row.expected_lines), f"control {row.name}: {lines}"


def check_references(subject: ModuleType, row: ReferenceRow) -> None:
    found = subject.name_references(ast.parse(row.source), subject.SIDECAR_API)
    assert found == list(row.expected), f"control {row.name}: {found}"


def check_writes(subject: ModuleType, row: WriteRow) -> None:
    found = subject.file_writes(ast.parse(row.source))
    assert found == list(row.expected), f"control {row.name}: {found}"


def check_write_rule(subject: ModuleType, row: RuleRow) -> None:
    writes = subject.file_writes(ast.parse(row.source))
    lines = [line for line, _ in subject.write_violations(row.label, writes)]
    assert lines == list(row.expected_lines), f"control {row.name}: {lines}"


ROW_COUNT: Final = (
    len(FSYNC_ROWS)
    + len(MENTION_ROWS)
    + len(SIDECAR_RULE_ROWS)
    + len(REFERENCE_ROWS)
    + len(WRITE_ROWS)
    + len(WRITE_RULE_ROWS)
)
CONTROLS: Final[dict[str, Callable[[ModuleType], None]]] = {
    **{row.name: partial(check_fsync, row=row) for row in FSYNC_ROWS},
    **{row.name: partial(check_mentions, row=row) for row in MENTION_ROWS},
    **{row.name: partial(check_sidecar_rule, row=row) for row in SIDECAR_RULE_ROWS},
    **{row.name: partial(check_references, row=row) for row in REFERENCE_ROWS},
    **{row.name: partial(check_writes, row=row) for row in WRITE_ROWS},
    **{row.name: partial(check_write_rule, row=row) for row in WRITE_RULE_ROWS},
}

# ---------------------------------------------------------------------------------------------
# Mutants: one exact whole-line replacement in this file each, and the controls it turns RED
# ---------------------------------------------------------------------------------------------
LOOP_LINE: Final = (
    '\n    if isinstance(node, (ast.For, ast.AsyncFor, ast.While)) and field == "body":\n'
)
FINALLY_LINE: Final = (
    '\n    if isinstance(node, (ast.Try, ast.TryStar)) and field == "finalbody":\n'
)
HANDLERS_LINE: Final = '\nHANDLERS: Final = frozenset({"except handler", "finally handler"})\n'
SELF_LINE: Final = '\n        name = func.attr if func.value.id == SELF else ""\n'
KIND_LINE: Final = "\n    if start == 0 or not text[start - 1].isspace():\n"
TOKEN_LINE: Final = '\nSIDECAR_TOKEN: Final = re.compile(r"-(?:wal|shm)(?![0-9A-Za-z_])")\n'
MODE_CHARS_LINE: Final = '\nWRITE_MODE_CHARS: Final = frozenset("wax+")\n'
NAME_ALLOWED_LINE: Final = "\n        allowed = SIDECAR_NAME_ALLOWLIST.get((label, binding))\n"
WRITE_ALLOWED_LINE: Final = "\n        if (label, scope, form) not in FILE_WRITE_ALLOWLIST\n"


class Mutant(NamedTuple):
    old: str
    new: str
    red: tuple[str, ...]


MUTANTS: Final = {
    "dur1_loop_body_not_descended": Mutant(
        LOOP_LINE,
        LOOP_LINE.replace('"body"', '"orelse"'),
        ("dur1_for_loop_retry", "dur1_assigned_alias", "dur1_imported_alias", "dur1_method_fsync"),
    ),
    "dur1_while_not_a_loop": Mutant(
        LOOP_LINE,
        LOOP_LINE.replace(", ast.While)", ")"),
        ("dur1_while_fdatasync", "dur1_tuple_alias"),
    ),
    "dur1_async_for_not_a_loop": Mutant(
        LOOP_LINE,
        LOOP_LINE.replace(" ast.AsyncFor,", ""),
        ("dur1_async_for_body",),
    ),
    "dur1_comprehension_not_a_loop": Mutant(
        '\n    if isinstance(node, COMPREHENSIONS) and field in {"elt", "key", "value"}:\n',
        '\n    if isinstance(node, COMPREHENSIONS) and field in {"generators"}:\n',
        ("dur1_comprehension_sync",),
    ),
    "dur1_except_not_descended": Mutant(
        '\n    if isinstance(node, ast.ExceptHandler) and field == "body":\n',
        '\n    if isinstance(node, ast.ExceptHandler) and field == "type":\n',
        ("dur1_except_retry", "dur1_except_star_and_finally"),
    ),
    "dur1_finally_not_descended": Mutant(
        FINALLY_LINE,
        FINALLY_LINE.replace('"finalbody"', '"orelse"'),
        ("dur1_finally_sync", "dur1_except_star_and_finally"),
    ),
    "dur1_try_star_not_a_try": Mutant(
        FINALLY_LINE,
        FINALLY_LINE.replace("(ast.Try, ast.TryStar)", "ast.Try"),
        ("dur1_except_star_and_finally",),
    ),
    "dur1_try_body_is_a_handler": Mutant(
        FINALLY_LINE,
        FINALLY_LINE.replace('field == "finalbody"', 'field in {"finalbody", "body"}'),
        ("dur1_writer_shape_clean",),
    ),
    "dur1_fdatasync_not_recognised": Mutant(
        '\nFSYNC_CALL_NAMES: Final = frozenset({"fsync", "fdatasync"})\n',
        '\nFSYNC_CALL_NAMES: Final = frozenset({"fsync"})\n',
        ("dur1_while_fdatasync",),
    ),
    "dur1_method_call_not_recognised": Mutant(
        "\n        return func.attr in FSYNC_CALL_NAMES\n",
        "\n        return False\n",
        ("dur1_method_fsync", "dur1_for_loop_retry"),
    ),
    "dur1_assigned_alias_not_resolved": Mutant(
        "\n        return [target.id]\n",
        "\n        return []\n",
        ("dur1_assigned_alias", "dur1_tuple_alias"),
    ),
    "dur1_tuple_alias_not_resolved": Mutant(
        "\n    if isinstance(target, ast.Tuple) and isinstance(value, ast.Tuple):\n",
        "\n    if isinstance(target, ast.List) and isinstance(value, ast.Tuple):\n",
        ("dur1_tuple_alias",),
    ),
    "dur1_from_import_not_resolved": Mutant(
        '\nOS_MODULES: Final = frozenset({"os", "posix"})\n',
        '\nOS_MODULES: Final = frozenset({"posix"})\n',
        ("dur1_imported_alias",),
    ),
    "dur1_alias_matched_by_substring": Mutant(
        "\n    return isinstance(func, ast.Name) and func.id in aliases\n",
        '\n    return isinstance(func, ast.Name) and "fsync" in func.id\n',
        ("dur1_wrapper_and_words_clean",),
    ),
    "dur1_wrapper_pass_disabled": Mutant(
        "\n    wrappers = fsync_wrappers(tree)\n",
        "\n    wrappers: frozenset[str] = frozenset()\n",
        (
            "dur1_wrapper_in_except_retry",
            "dur1_method_wrapper_in_except",
            "dur1_async_wrapper_in_finally",
            "dur1_wrapper_in_a_loop_in_except",
        ),
    ),
    "dur1_wrapper_plain_name_not_seen": Mutant(
        "\n        name = func.id\n",
        '\n        name = ""\n',
        ("dur1_wrapper_in_except_retry", "dur1_wrapper_in_a_loop_in_except"),
    ),
    "dur1_wrapper_self_method_not_seen": Mutant(
        SELF_LINE,
        '\n        name = ""\n',
        ("dur1_method_wrapper_in_except", "dur1_async_wrapper_in_finally"),
    ),
    "dur1_wrapper_any_receiver": Mutant(
        SELF_LINE,
        "\n        name = func.attr\n",
        ("dur1_wrapper_and_words_clean",),
    ),
    "dur1_async_wrapper_not_seen": Mutant(
        "\nFUNCTIONS: Final = (ast.FunctionDef, ast.AsyncFunctionDef)\n",
        "\nFUNCTIONS: Final = (ast.FunctionDef,)\n",
        ("dur1_async_wrapper_in_finally",),
    ),
    "dur1_wrapper_except_not_judged": Mutant(
        HANDLERS_LINE,
        HANDLERS_LINE.replace('"except handler", ', ""),
        (
            "dur1_wrapper_in_except_retry",
            "dur1_method_wrapper_in_except",
            "dur1_wrapper_in_a_loop_in_except",
        ),
    ),
    "dur1_wrapper_finally_not_judged": Mutant(
        HANDLERS_LINE,
        HANDLERS_LINE.replace(', "finally handler"', ""),
        ("dur1_async_wrapper_in_finally",),
    ),
    "dur1_wrapper_judged_in_loops": Mutant(
        HANDLERS_LINE,
        HANDLERS_LINE.replace('"finally handler"', '"finally handler", "loop body"'),
        ("dur1_wrapper_and_words_clean",),
    ),
    "dur1_wrapper_handler_is_the_innermost_place": Mutant(
        '\n    wrapper = _wrapper_called(call, wrappers) if handler else ""\n',
        '\n    wrapper = _wrapper_called(call, wrappers) if where in HANDLERS else ""\n',
        ("dur1_wrapper_in_a_loop_in_except",),
    ),
    "dur2_no_boundary": Mutant(
        TOKEN_LINE,
        TOKEN_LINE.replace("(?![0-9A-Za-z_])", ""),
        ("dur2_false_boundaries_clean",),
    ),
    "dur2_boundary_too_strict": Mutant(
        TOKEN_LINE,
        TOKEN_LINE.replace("[0-9A-Za-z_]", "[0-9A-Za-z_.]"),
        ("dur2_dotted_copy",),
    ),
    "dur2_docstrings_scanned": Mutant(
        "\n            and isinstance(first.value.value, str)\n",
        "\n            and isinstance(first.value.value, bytes)\n",
        ("dur2_docstrings_clean",),
    ),
    "dur2_bytes_not_scanned": Mutant(
        '\n        return value.decode("latin-1")\n',
        '\n        return ""\n',
        ("dur2_bytes_name",),
    ),
    "dur2_part_start_is_a_word": Mutant(
        KIND_LINE,
        KIND_LINE.replace("start == 0 or not", "start > 0 and not"),
        ("dur2_fstring_suffix", "dur2_concatenated_suffix"),
    ),
    "dur2_glued_is_a_word": Mutant(
        KIND_LINE,
        "\n    if start == 0:\n",
        ("dur2_glued_path",),
    ),
    "dur2_no_word_exemption": Mutant(
        KIND_LINE,
        "\n    if True:\n",
        ("dur2_prose_words",),
    ),
    "dur2_allowlist_ignores_binding": Mutant(
        NAME_ALLOWED_LINE,
        NAME_ALLOWED_LINE.replace("(label, binding)", '(label, "SQLITE_WAL_SUFFIX")'),
        ("dur2_names_bound_to_the_allowlist",),
    ),
    "dur2_allowlist_ignores_label": Mutant(
        NAME_ALLOWED_LINE,
        NAME_ALLOWED_LINE.replace("(label, binding)", "(STORE_CONSTANTS, binding)"),
        ("dur2_allowlist_bound_to_its_file",),
    ),
    "dur2_allowlist_ignores_text": Mutant(
        '\n        if kind == "name" and (allowed is None or allowed.text != text):\n',
        '\n        if kind == "name" and allowed is None:\n',
        ("dur2_names_bound_to_the_allowlist",),
    ),
    "dur2_words_allowed_everywhere": Mutant(
        '\n        elif kind == "word" and not label.startswith(SIDECAR_WORD_PACKAGE):\n',
        '\n        elif kind == "word" and not label.startswith("src/"):\n',
        ("dur2_words_only_in_the_store",),
    ),
    "dur2_name_not_seen": Mutant(
        "\n        return node.id\n",
        "\n        return None\n",
        ("dur2_bare_api",),
    ),
    "dur2_attribute_not_seen": Mutant(
        "\n        return node.attr\n",
        "\n        return None\n",
        ("dur2_attribute_api",),
    ),
    "dur2_imported_name_not_seen": Mutant(
        '\n    return node.name.rpartition(".")[2]\n',
        "\n    return None\n",
        ("dur2_imported_api",),
    ),
    "dur2_reference_matched_by_substring": Mutant(
        "\n            if identifier is not None and identifier in names:\n",
        "\n            if identifier is not None and any(name in identifier for name in names):\n",
        ("dur2_lookalike_names_clean",),
    ),
    "dur3_write_char_w_dropped": Mutant(
        MODE_CHARS_LINE,
        MODE_CHARS_LINE.replace('"wax+"', '"ax+"'),
        ("dur3_open_w",),
    ),
    "dur3_write_char_plus_dropped": Mutant(
        MODE_CHARS_LINE,
        MODE_CHARS_LINE.replace('"wax+"', '"wax"'),
        ("dur3_fdopen_plus",),
    ),
    "dur3_read_char_b_is_a_write": Mutant(
        MODE_CHARS_LINE,
        MODE_CHARS_LINE.replace('"wax+"', '"waxb+"'),
        ("dur3_reads_clean",),
    ),
    "dur3_keyword_mode_ignored": Mutant(
        '\n        if keyword.arg == "mode":\n',
        '\n        if keyword.arg == "mode_":\n',
        ("dur3_open_keyword_a",),
    ),
    "dur3_io_open_not_recognised": Mutant(
        '\nBUILTIN_OPEN_MODULES: Final = frozenset({"io", "builtins"})\n',
        '\nBUILTIN_OPEN_MODULES: Final = frozenset({"builtins"})\n',
        ("dur3_io_open_x",),
    ),
    "dur3_fdopen_not_recognised": Mutant(
        '\n    if func.attr == "fdopen":\n',
        '\n    if func.attr == "fdopen_":\n',
        ("dur3_fdopen_plus",),
    ),
    "dur3_path_open_not_judged": Mutant(
        '\n    if func.attr == "open" and receiver != "os":\n',
        '\n    if func.attr == "open" and receiver == "never":\n',
        ("dur3_path_open_wb",),
    ),
    "dur3_write_text_not_recognised": Mutant(
        '\nWRITE_METHODS: Final = frozenset({"write_text", "write_bytes"})\n',
        '\nWRITE_METHODS: Final = frozenset({"write_bytes"})\n',
        ("dur3_write_text_bytes",),
    ),
    "dur3_non_literal_mode_accepted": Mutant(
        '\n        return "mode is not a literal"\n',
        "\n        return None\n",
        ("dur3_non_literal_mode",),
    ),
    "dur3_allowlist_refuses_all": Mutant(
        WRITE_ALLOWED_LINE,
        "\n        if True\n",
        ("dur3_export_allowed",),
    ),
    "dur3_allowlist_ignores_label": Mutant(
        WRITE_ALLOWED_LINE,
        WRITE_ALLOWED_LINE.replace("(label,", '("src/trader/config/export.py",'),
        ("dur3_export_other_file",),
    ),
    "dur3_allowlist_ignores_function": Mutant(
        WRITE_ALLOWED_LINE,
        WRITE_ALLOWED_LINE.replace(" scope,", ' "write_defaults_example",'),
        ("dur3_export_other_function",),
    ),
    "dur3_allowlist_ignores_form": Mutant(
        WRITE_ALLOWED_LINE,
        WRITE_ALLOWED_LINE.replace(" form)", ' "Path.write_text")'),
        ("dur3_export_other_form",),
    ),
}
MUTANT_CASES: Final = [
    (mutant_name, control_name)
    for mutant_name, item in sorted(MUTANTS.items())
    for control_name in item.red
]


def mutated_source(item: Mutant) -> str:
    """This module's source with the mutant's one exact text replaced."""
    source = Path(__file__).read_bytes().decode("utf-8").replace("\r\n", "\n")
    assert source.count(item.old) == 1, item.old
    return source.replace(item.old, item.new)


@pytest.fixture
def mutant(tmp_path: Path) -> Iterator[Callable[[str], ModuleType]]:
    """Loads a named mutant of this module from its own file under tmp_path."""
    loaded: list[str] = []
    home = tmp_path / "mutants"
    home.mkdir()

    def load(name: str) -> ModuleType:
        module_name = f"durability_static_mutant_{name}"
        path = home / f"{module_name}.py"
        path.write_bytes(mutated_source(MUTANTS[name]).encode("utf-8"))
        spec = importlib.util.spec_from_file_location(module_name, path)
        assert spec is not None
        assert spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules[module_name] = module
        loaded.append(module_name)
        spec.loader.exec_module(module)
        return module

    yield load
    for module_name in loaded:
        del sys.modules[module_name]


def _this_module() -> ModuleType:
    """The real scanners: this module as pytest imported it."""
    return sys.modules[__name__]


# ---------------------------------------------------------------------------------------------
# The scanners can fail: controls on the real scanners, and every mutant turns its controls RED
# ---------------------------------------------------------------------------------------------
def test_every_control_has_a_unique_name_and_a_mutant_that_turns_it_red() -> None:
    assert len(CONTROLS) == ROW_COUNT
    reddened = {name for item in MUTANTS.values() for name in item.red}
    assert reddened == set(CONTROLS)


@pytest.mark.parametrize("mutant_name", sorted(MUTANTS))
def test_mutant_replaces_one_exact_whole_line(mutant_name: str) -> None:
    item = MUTANTS[mutant_name]
    source = Path(__file__).read_bytes().decode("utf-8").replace("\r\n", "\n")
    assert item.red
    assert item.old != item.new
    assert item.old.startswith("\n")
    assert item.old.endswith("\n")
    assert source.count(item.old) == 1


@pytest.mark.parametrize("control_name", sorted(CONTROLS))
def test_control_holds_on_the_real_scanners(control_name: str) -> None:
    CONTROLS[control_name](_this_module())


@pytest.mark.parametrize(("mutant_name", "control_name"), MUTANT_CASES)
def test_mutant_turns_its_control_red(
    mutant: Callable[[str], ModuleType], mutant_name: str, control_name: str
) -> None:
    subject = mutant(mutant_name)
    control = CONTROLS[control_name]
    with pytest.raises(AssertionError, match=control_name):
        control(subject)


# ---------------------------------------------------------------------------------------------
# The rules on the tree
# ---------------------------------------------------------------------------------------------
def _label(path: Path) -> str:
    return path.relative_to(PROJECT_ROOT).as_posix()


def _parsed(paths: tuple[str, ...]) -> list[tuple[str, ast.Module]]:
    """Every ``*.py`` file at or below ``paths`` (a snapshot has tracked files only), parsed."""
    files: list[Path] = []
    for relative in paths:
        top = PROJECT_ROOT / relative
        files.extend([top] if top.is_file() else top.rglob("*.py"))
    kept = sorted(path for path in files if "__pycache__" not in path.parts)
    return [(_label(path), ast.parse(path.read_bytes(), filename=_label(path))) for path in kept]


@cache
def _core() -> tuple[tuple[str, ast.Module], ...]:
    return tuple(_parsed(CORE_ROOTS))


@pytest.mark.parametrize("unit", sorted(FSYNC_SCOPE))
def test_dur1_scope_unit_is_the_named_code(unit: str) -> None:
    scope = FSYNC_SCOPE[unit]
    modules = _parsed(scope.paths)
    assert modules, f"{unit}: no source at {scope.paths}"
    classes = {
        node.name
        for _, tree in modules
        for node in ast.walk(tree)
        if isinstance(node, ast.ClassDef)
    }
    assert not scope.defines or scope.defines in classes, f"{unit}: no class {scope.defines}"
    calls = [line for _, tree in modules for line in _fsync_call_lines(tree)]
    assert calls or not scope.durable, f"{unit}: no fsync call seen, the scan would be vacuous"


@pytest.mark.parametrize("unit", sorted(FSYNC_SCOPE))
def test_dur1_no_fsync_retry_in_the_tree(unit: str) -> None:
    found = [
        f"{label}:{line} fsync in {where}"
        for label, tree in _parsed(FSYNC_SCOPE[unit].paths)
        for line, where in fsync_retry_sites(tree)
    ]
    assert found == [], unit


def test_dur2_core_names_the_sidecars_only_at_the_store_derivation() -> None:
    assert _core(), "no core source"
    violations: list[str] = []
    allowed: set[tuple[str, str]] = set()
    for label, tree in _core():
        mentions = sidecar_mentions(tree)
        violations.extend(message for _, message in sidecar_violations(label, mentions))
        allowed.update(
            (label, binding)
            for _, kind, binding, _ in mentions
            if kind == "name" and (label, binding) in SIDECAR_NAME_ALLOWLIST
        )
    assert violations == []
    assert allowed == set(SIDECAR_NAME_ALLOWLIST), "an allowlist entry names no constant"


def test_dur2_only_the_store_uses_the_sidecar_derivation() -> None:
    consumers = {label for label, tree in _core() if name_references(tree, SIDECAR_API)}
    assert consumers == set(SIDECAR_API_CONSUMERS)


def test_dur3_core_writes_files_in_place_only_in_the_allowlist() -> None:
    violations: list[str] = []
    seen: set[tuple[str, str, str]] = set()
    for label, tree in _core():
        writes = file_writes(tree)
        violations.extend(message for _, message in write_violations(label, writes))
        seen.update((label, scope, form) for _, scope, form, _ in writes)
    assert violations == []
    assert seen == set(FILE_WRITE_ALLOWLIST), "an allowlist entry names no write"


def test_dur3_each_allowed_write_targets_its_recorded_relative_path() -> None:
    modules = dict(_core())
    for (label, scope, _), allowed in FILE_WRITE_ALLOWLIST.items():
        texts = {
            node.value
            for node in ast.walk(modules[label])
            if isinstance(node, ast.Constant) and isinstance(node.value, str)
        }
        target = PurePosixPath(allowed.target)
        assert allowed.target in texts, f"{label}: no literal {allowed.target!r}"
        assert not target.is_absolute(), allowed.target
        assert ".." not in target.parts, allowed.target
        writer = frozenset({scope.rpartition(".")[2]})
        users = {other for other, tree in modules.items() if name_references(tree, writer)}
        assert users == {label}, f"{writer} is named outside {label}: {users}"
