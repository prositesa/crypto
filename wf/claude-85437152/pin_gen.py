#!/usr/bin/env python3
"""pin_gen.py: literal pins for the pre-gate's "unpinned subject constant" findings.

README
======
The pre-gate (pregate.py, through its hash-pinned helper self_oracle_guard.py) refuses an ADDED
test line that uses a project subject constant (an UPPER name, an enum member, or an enum
``.value``/``.name``) in a fixture, row or oracle, unless a collected test of the same file (or a
module-level statement) asserts that exact dotted key equal to an independent LITERAL, for example
``assert sync.QUICK_TIMEOUT_S == 120.0``. This tool writes those pins; a human reviews and commits.

usage (laptop):
  C:/Python314/python.exe -I _wf/claude-85437152/pin_gen.py <worktree> [--base origin/main]
      [--from <saved pre-gate output>] [--write] [--json <report.json>] [--mypy] [--pregate-full]
      [--ruff <ruff.exe>]

1 Findings: runs ``pregate.py <worktree> --base <base> --affected-only`` (the pre-gate's own ruff
  and mypy steps are skipped, they do not feed the guard; --pregate-full keeps them), or parses a
  saved pre-gate output (--from). Only "unpinned subject constant" lines are handled; other guard
  lines are listed under "not_handled".
2 Values, by AST of the worktree files only (no project import or execution): module-level
  ``NAME = <literal>`` / ``NAME: Final = <literal>``; str, bytes, int, float, bool, None;
  tuple/list/set/dict displays and frozenset()/tuple() of literals; unary minus; exact folding of
  literal arithmetic (``64 * 1024`` -> 65536) and of names that themselves resolve; re-exports
  followed through ``from x import NAME``, relative imports and module aliases inside the
  worktree; class attributes of plain classes (``module.Class.MEMBER``); members of stdlib Enum,
  StrEnum, IntEnum, Flag and IntFlag (and str/int mixins) and their ``.value``/``.name``.
  Anything else is UNRESOLVED with its reason and never guessed: calls, f-strings, subscripts,
  conditional, repeated or unpacked bindings, ``global`` rebinding, star imports, modules outside
  the worktree, auto(), custom enum bases or __new__, fields of decorated/pydantic classes, NaN.
3 Spelling: the test file's own module-level runtime import that the guard resolves to the same
  dotted key (``builder.MAX_MANIFEST_BYTES``, ``SynchronousMode.FULL``). Without one, a new
  ``from <module> import <name>`` goes into the top import block (ordered by ruff's I001 fix); an
  existing module-level name is never bound a second time (the guard treats a doubly bound name
  as unknown). A local import inside the function is not used: ruff PLC0415 refuses it.
4 Form: a constant gets ``assert <spelling> == <literal>``. An enum member prefers
  ``<spelling>.value == <literal>`` and falls back to ``<spelling> == <literal>`` only when the
  member equals its value at runtime (StrEnum, IntEnum, IntFlag, str/int mixin, no custom
  __eq__): the guard credits ``.value`` only for an Enum declared in the very module the test
  imports it from, so a re-exported Enum needs the direct form. A plain Enum (or Flag) member
  re-exported through another module has no runtime-true literal form the guard credits: it is
  reported UNSATISFIED.
5 Proof before output: each generated function is replayed through the SAME guard bytes (sha256
  checked against pregate.py's ORACLE_HELPER_SHA256) on the edited text with the edited added-line
  set, and through ``ruff check`` and ``ruff format`` (stdin, the worktree's config). A pin the
  guard does not credit is reported UNSATISFIED and left out of the function.
6 Output: the JSON report (finding -> constant -> literal or UNRESOLVED reason, spelling, form;
  per file the function text, any new import, guard replay before/after, ruff verdicts, hash-pin
  warnings), then the text of one ``def test_<stem>_pins_its_subject_constants() -> None:`` per
  test file (<stem> is the file stem without its ``test_`` prefix). Default is a dry run. --write
  appends the function (and import) to the files in the given worktree, refuses a test file with
  uncommitted changes, then replays guard and ruff on the written files (--mypy adds mypy
  --strict on them). The real pre-gate reads COMMITTED bytes, so it sees the pins only after a
  human commits them. A file with a safe-box MANIFEST row or a literal sha256 pin elsewhere is
  flagged: that row/pin moves in the same commit (golden rule 6).
The tool never commits, pushes, runs pytest, or writes outside the given worktree.
Exit 0 only when every finding is pinned and proved; 1 otherwise; 2 on a usage or identity error.
"""

import argparse
import ast
import difflib
import hashlib
import json
import math
import operator
import os
import re
import subprocess
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

HERE = Path(__file__).resolve().parent
PREGATE = HERE / "pregate.py"
GUARD = HERE / "self_oracle_guard.py"
DEFAULT_RUFF = Path("C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe")
DEFAULT_PY = Path("C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe")
FINDING = re.compile(
    r"(?P<path>[\w./\\-]+\.py):(?P<line>\d+): unpinned subject constant (?P<key>[\w.]+) in fixture/row/oracle"
)
GUARD_LINE = re.compile(r"[\w./\\-]+\.py:\d+: fixture size derives from subject helper [\w.]+")
PIN = re.compile(
    r"""["']([\w./-]+\.(?:py|toml|json|lock|txt|sh|cfg|ini|md|yaml|yml))["']\s*[:,]\s*\(?\s*["']([0-9a-f]{64})["']"""
)
MANIFEST = "src/trader_safebox/data/MANIFEST.toml"
MAX_DEPTH = 24
MAX_SIZE = 4096
HOW = ["literal", "folded", "followed"]
ENUM_KINDS = {"enum.Enum": None, "enum.StrEnum": str, "enum.IntEnum": int, "enum.Flag": None, "enum.IntFlag": int}
MIXINS = {"builtins.str": str, "builtins.int": int}
ENUM_DECORATORS = {"enum.unique", "enum.verify"}
SAFE_CALLS = {"frozenset": frozenset, "tuple": tuple}
NUM_OPS = {
    ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod, ast.Pow: operator.pow,
    ast.LShift: operator.lshift, ast.RShift: operator.rshift, ast.BitOr: operator.or_,
    ast.BitAnd: operator.and_, ast.BitXor: operator.xor,
}
SET_OPS = {ast.BitOr: operator.or_, ast.BitAnd: operator.and_, ast.Sub: operator.sub, ast.BitXor: operator.xor}
ENV = dict(os.environ, GIT_OPTIONAL_LOCKS="0")  # lesson 79: identity probes never write the index


class Unresolved(Exception):
    """A value that is not a static literal; the message is the reason."""


# ---------------------------------------------------------------- worktree access (read-only)
class Repo:
    def __init__(self, root):
        self.root = Path(root).resolve()
        self.tracked = set(self.git("ls-files").splitlines())
        self._trees = {}

    def git(self, *args, check=True):
        r = subprocess.run(["git", "-C", str(self.root), *args], capture_output=True, env=ENV)
        if check and r.returncode:
            raise SystemExit(f"git {' '.join(args)} failed: {r.stderr.decode('utf-8', 'replace').strip()}")
        return r.stdout.decode("utf-8", errors="replace")

    def text(self, rel):
        return (self.root / rel).read_bytes().decode("utf-8")  # no newline translation: bytes round-trip

    def module_file(self, module):
        rel = module.replace(".", "/")
        for cand in (rel + ".py", rel + "/__init__.py", "src/" + rel + ".py", "src/" + rel + "/__init__.py"):
            if cand in self.tracked and (self.root / cand).is_file():
                return cand
        return None

    def module_tree(self, module):
        rel = self.module_file(module)
        if rel is None:
            return None
        if rel not in self._trees:
            self._trees[rel] = ast.parse(self.text(rel))
        return rel, self._trees[rel]

    def read_guard_module(self, module):
        """The pre-gate's read_guard_module, over working-tree bytes."""
        rel = self.module_file(module)
        return self.text(rel) if rel else None


# ---------------------------------------------------------------- static value resolution
def stored_names(target):
    return [n.id for n in ast.walk(target) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)]


def scope_nodes(node):
    """Nodes of this statement in its own scope; nested def/class/lambda bodies are excluded."""
    yield node
    for child in ast.iter_child_nodes(node):
        if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
            yield child
            continue
        yield from scope_nodes(child)


def binds_in(stmt, name):
    """Every binding of ``name`` made by this statement in its scope: (kind, node, alias)."""
    nodes = list(scope_nodes(stmt))
    handled = set()
    for node in nodes:
        if isinstance(node, ast.Assign):
            handled.update(id(t) for t in node.targets if isinstance(t, ast.Name))
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            handled.add(id(node.target))
    rows = []
    for node in nodes:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name:
            rows.append(("def", node, None))
        elif isinstance(node, ast.ClassDef) and node.name == name:
            rows.append(("class", node, None))
        elif isinstance(node, ast.Import):
            rows.extend(("import", node, a) for a in node.names if (a.asname or a.name.split(".")[0]) == name)
        elif isinstance(node, ast.ImportFrom):
            rows.extend(("from", node, a) for a in node.names if a.name != "*" and (a.asname or a.name) == name)
        elif isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == name for t in node.targets):
            rows.append(("assign", node, None))
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.target.id == name:
            rows.append(("assign" if node.value is not None else "bare annotation", node, None))
        elif (isinstance(node, ast.Name) and node.id == name and not isinstance(node.ctx, ast.Load)
              and id(node) not in handled):
            rows.append(("other", node, None))
    return rows


def is_classvar(annotation):
    return any(isinstance(n, (ast.Name, ast.Attribute)) and getattr(n, "id", getattr(n, "attr", "")) == "ClassVar"
               for n in ast.walk(annotation))


def check_size(value):
    if isinstance(value, float) and not math.isfinite(value):
        raise Unresolved(f"{value!r} is not finite and cannot be pinned by equality")
    if isinstance(value, int) and not isinstance(value, bool) and value.bit_length() > MAX_SIZE:
        raise Unresolved("folded integer too large")
    if isinstance(value, (str, bytes, tuple, list, set, frozenset, dict)) and len(value) > MAX_SIZE:
        raise Unresolved("folded value too large")
    return value


def fold(op, a, b):
    if isinstance(a, bool) or isinstance(b, bool):
        raise Unresolved("arithmetic on a bool is not folded")
    try:
        if isinstance(a, (int, float)) and isinstance(b, (int, float)):
            if isinstance(op, ast.Pow) and not (isinstance(b, int) and 0 <= b <= 1024
                                                and abs(int(a)).bit_length() * b <= MAX_SIZE):
                raise Unresolved("power outside the folding bounds")
            if isinstance(op, ast.LShift) and not (isinstance(b, int) and 0 <= b <= MAX_SIZE):
                raise Unresolved("shift outside the folding bounds")
            fn = NUM_OPS.get(type(op))
            if fn is None:
                raise Unresolved(f"operator {type(op).__name__} is not folded")
            result = fn(a, b)
        elif isinstance(op, ast.Add) and type(a) is type(b) and isinstance(a, (str, bytes, tuple)):
            result = a + b
        elif isinstance(op, ast.Mult) and (isinstance(a, int) != isinstance(b, int)):
            count, seq = (b, a) if isinstance(b, int) else (a, b)
            if not isinstance(seq, (str, bytes, tuple)) or count * len(seq) > MAX_SIZE:
                raise Unresolved("sequence repetition outside the folding bounds")
            result = seq * count
        elif isinstance(a, (set, frozenset)) and isinstance(b, (set, frozenset)) and type(op) in SET_OPS:
            result = SET_OPS[type(op)](a, b)
        else:
            raise Unresolved(f"{type(a).__name__} {type(op).__name__} {type(b).__name__} is not folded")
    except (ArithmeticError, ValueError, TypeError) as exc:
        raise Unresolved(f"folding failed: {exc}") from None
    return check_size(result)


def dotted(node):
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if not isinstance(node, ast.Name):
        raise Unresolved(f"{ast.unparse(node)} is not a dotted name")
    return [node.id, *reversed(parts)]


def worst(hows):
    return max(hows, default="literal", key=HOW.index)


class Resolver:
    def __init__(self, repo):
        self.repo = repo

    @staticmethod
    def absolute(module, rel, node):
        if not node.level:
            return node.module
        package = module if rel.endswith("__init__.py") else module.rpartition(".")[0]
        parts = package.split(".")
        if node.level > 1:
            parts = parts[: len(parts) - (node.level - 1)]
        return ".".join(parts + ([node.module] if node.module else []))

    def tree_of(self, module):
        found = self.repo.module_tree(module)
        if found is None:
            raise Unresolved(f"module {module} is not a tracked .py file of the worktree")
        return found

    def shadowed(self, module, name):
        if module is None:
            return False
        _, tree = self.tree_of(module)
        return any(binds_in(stmt, name) for stmt in tree.body)

    def module_binding(self, module, name, depth):
        """('expr', value, module, where) | ('class', node, module, where) | ('module', name, None, where)."""
        if depth > MAX_DEPTH:
            raise Unresolved("resolution depth exceeded")
        if module is None:
            raise Unresolved(f"{name} is not a literal")
        rel, tree = self.tree_of(module)
        direct, nested = [], []
        for stmt in tree.body:
            for row in binds_in(stmt, name):
                (direct if row[1] is stmt else nested).append(row)
        if any(isinstance(n, ast.Global) and name in n.names for n in ast.walk(tree)):
            raise Unresolved(f"{module}.{name} is rebound through a global statement")
        if any(isinstance(n, ast.ImportFrom) and any(a.name == "*" for a in n.names) for n in ast.walk(tree)):
            raise Unresolved(f"{module} has a star import that may rebind {name}")
        if nested:
            raise Unresolved(f"{module}.{name} is bound inside a compound statement at {rel}:{nested[0][1].lineno}")
        if not direct:
            if self.repo.module_file(f"{module}.{name}"):
                return ("module", f"{module}.{name}", None, rel)
            if any(isinstance(s, (ast.FunctionDef, ast.AsyncFunctionDef)) and s.name == "__getattr__" for s in tree.body):
                raise Unresolved(f"{module} defines __getattr__ and does not bind {name}")
            raise Unresolved(f"{module} does not bind {name}")
        if len(direct) > 1:
            raise Unresolved(f"{module}.{name} is bound {len(direct)} times at module level")
        kind, node, alias = direct[0]
        where = f"{rel}:{node.lineno}"
        if kind == "assign":
            return ("expr", node.value, module, where)
        if kind == "class":
            return ("class", node, module, where)
        if kind == "import":
            return ("module", alias.name if alias.asname else alias.name.split(".")[0], None, where)
        if kind == "from":
            target = self.absolute(module, rel, node)
            sub = f"{target}.{alias.name}"
            if self.repo.module_file(target) is not None:
                _, target_tree = self.tree_of(target)
                if any(binds_in(stmt, alias.name) for stmt in target_tree.body) or not self.repo.module_file(sub):
                    return self.module_binding(target, alias.name, depth + 1)
            if self.repo.module_file(sub):
                return ("module", sub, None, where)
            raise Unresolved(f"{module}.{name} is imported from {target}, which is not a worktree module")
        raise Unresolved(f"{module}.{name} is a {kind} binding at {where}, not a literal assignment")

    def origin(self, expr, module):
        """Dotted origin of a class base or decorator by the defining module's imports."""
        if isinstance(expr, ast.Attribute):
            head = self.origin(expr.value, module)
            return f"{head}.{expr.attr}" if head != "?" else "?"
        if not isinstance(expr, ast.Name):
            return "?"
        rel, tree = self.tree_of(module)
        rows = [row for stmt in tree.body for row in binds_in(stmt, expr.id)]
        if not rows:
            return "builtins." + expr.id
        if len(rows) > 1 or rows[0][1] not in tree.body:
            return "?"
        kind, node, alias = rows[0]
        if kind == "from":
            return f"{self.absolute(module, rel, node)}.{alias.name}"
        if kind == "import":
            return alias.name if alias.asname else expr.id
        if kind == "class":
            return f"{module}.{expr.id}"
        return "?"

    def walk(self, row, parts, depth):
        for part in parts:
            if row[0] == "module":
                row = self.module_binding(row[1], part, depth + 1)
            elif row[0] == "class":
                row = self.class_member(row, part, depth + 1)
            else:
                raise Unresolved(f"{part}: the preceding name is a {row[0]}, not a module or class")
        return row

    def class_member(self, row, name, depth):
        _, cls, module, _ = row
        rel, tree = self.tree_of(module)
        if cls.keywords:
            raise Unresolved(f"class {cls.name} has class keywords (metaclass)")
        bases = [self.origin(b, module) for b in cls.bases]
        if any(b in ENUM_KINDS for b in bases):
            return self.enum_member(cls, module, rel, bases, name, depth)
        if bases and bases != ["builtins.object"]:
            raise Unresolved(f"class {cls.name} derives from {', '.join(bases)}; "
                             "its class attributes are not static literals")
        rows = [r for stmt in cls.body for r in binds_in(stmt, name)]
        if len(rows) != 1 or rows[0][1] not in cls.body:
            raise Unresolved(f"{cls.name}.{name} is not bound exactly once directly in the class body")
        kind, node, _ = rows[0]
        where = f"{rel}:{node.lineno}"
        if kind == "class":
            return ("class", node, module, where)
        if kind != "assign":
            raise Unresolved(f"{cls.name}.{name} is a {kind} binding, not a literal assignment")
        if cls.decorator_list and isinstance(node, ast.AnnAssign) and not is_classvar(node.annotation):
            raise Unresolved(f"{cls.name}.{name} is a field of a decorated class")
        for n in ast.walk(tree):
            if isinstance(n, ast.Assign):
                targets = n.targets
            elif isinstance(n, (ast.AugAssign, ast.AnnAssign)):
                targets = [n.target]
            else:
                targets = []
            if any(ast.unparse(t) == f"{cls.name}.{name}" for t in targets):
                raise Unresolved(f"{cls.name}.{name} is reassigned at {rel}:{n.lineno}")
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "setattr":
                raise Unresolved(f"{module} calls setattr at {rel}:{n.lineno}")
        return ("expr", node.value, module, where)

    def enum_member(self, cls, module, rel, bases, name, depth):
        kinds = [b for b in bases if b in ENUM_KINDS]
        mixins = [b for b in bases if b not in ENUM_KINDS]
        if len(kinds) != 1 or len(mixins) > 1 or any(b not in MIXINS for b in mixins):
            raise Unresolved(f"enum {cls.name} has bases {bases}; only one stdlib enum base "
                             "with an optional str/int mixin is resolved")
        own = ENUM_KINDS[kinds[0]]
        mixin = MIXINS[mixins[0]] if mixins else None
        if own is not None and mixin is not None and own is not mixin:
            raise Unresolved(f"enum {cls.name} mixes {kinds[0]} with {mixins[0]}")
        value_type = own or mixin
        for dec in cls.decorator_list:
            target = dec.func if isinstance(dec, ast.Call) else dec
            if self.origin(target, module) not in ENUM_DECORATORS:
                raise Unresolved(f"enum {cls.name} has decorator {ast.unparse(dec)}")
        members, custom_eq = [], False
        for stmt in cls.body:
            if isinstance(stmt, ast.Pass) or (isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant)):
                continue
            if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if stmt.name in {"__new__", "_generate_next_value_"}:
                    raise Unresolved(f"enum {cls.name} defines {stmt.name}; its values are not static")
                custom_eq = custom_eq or stmt.name in {"__eq__", "__ne__"}
                continue
            if isinstance(stmt, ast.ClassDef):
                continue
            if isinstance(stmt, ast.Assign) and len(stmt.targets) == 1 and isinstance(stmt.targets[0], ast.Name):
                target = stmt.targets[0].id
                if target == "_ignore_":
                    raise Unresolved(f"enum {cls.name} uses _ignore_")
                if target.startswith("__") or (target.startswith("_") and target.endswith("_")):
                    continue
                try:
                    value = self.evaluate(stmt.value, module, depth + 1)[0]
                except Unresolved as exc:
                    value = exc
                members.append((target, value, stmt))
                continue
            if isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name) and stmt.target.id == name:
                raise Unresolved(f"{cls.name}.{name} is an annotated enum body entry")
            if isinstance(stmt, ast.AnnAssign):
                continue
            raise Unresolved(f"enum {cls.name} body has a {type(stmt).__name__} statement at {rel}:{stmt.lineno}")
        match = [m for m in members if m[0] == name]
        if len(match) != 1:
            raise Unresolved(f"{cls.name}.{name} is not exactly one literal member of the enum")
        _, value, node = match[0]
        if isinstance(value, Unresolved):
            raise Unresolved(f"{cls.name}.{name} value: {value}")
        if value_type is not None and type(value) is not value_type:
            raise Unresolved(f"{cls.name}.{name} = {value!r} is not a {value_type.__name__} value of a {kinds[0]}")
        canonical = name
        for other, other_value, _ in members:
            if other == name:
                break
            if isinstance(other_value, Unresolved):
                canonical = None
                break
            if type(other_value) is type(value) and other_value == value:
                canonical = other
                break
        info = {
            "enum": cls.name, "base": kinds[0], "mixin": mixin.__name__ if mixin else None, "value": value,
            "canonical": canonical, "member_equals_value": value_type is not None and not custom_eq,
        }
        return ("enum_member", info, module, f"{rel}:{node.lineno}")

    def evaluate(self, node, module, depth=0):
        """(value, how) of a static literal expression; how is literal, folded or followed."""
        if depth > MAX_DEPTH:
            raise Unresolved("resolution depth exceeded")
        if isinstance(node, ast.Constant):
            if node.value is Ellipsis or isinstance(node.value, complex):
                raise Unresolved(f"{node.value!r} is not a pinnable literal")
            return check_size(node.value), "literal"
        if isinstance(node, ast.UnaryOp):
            value, how = self.evaluate(node.operand, module, depth + 1)
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise Unresolved(f"unary {type(node.op).__name__} on {type(value).__name__}")
            if isinstance(node.op, ast.USub):
                return -value, how
            if isinstance(node.op, ast.UAdd):
                return +value, how
            if isinstance(node.op, ast.Invert) and isinstance(value, int):
                return ~value, worst([how, "folded"])
            raise Unresolved(f"unary {type(node.op).__name__} is not folded")
        if isinstance(node, ast.BinOp):
            left, lhow = self.evaluate(node.left, module, depth + 1)
            right, rhow = self.evaluate(node.right, module, depth + 1)
            return fold(node.op, left, right), worst([lhow, rhow, "folded"])
        if isinstance(node, (ast.Tuple, ast.List, ast.Set)):
            if any(isinstance(e, ast.Starred) for e in node.elts):
                raise Unresolved("a starred element is not a static literal")
            items = [self.evaluate(e, module, depth + 1) for e in node.elts]
            values, how = [v for v, _ in items], worst(h for _, h in items)
            if isinstance(node, ast.Tuple):
                return tuple(values), how
            if isinstance(node, ast.List):
                return values, how
            try:
                return set(values), how
            except TypeError:
                raise Unresolved("an unhashable set element") from None
        if isinstance(node, ast.Dict):
            if any(k is None for k in node.keys):
                raise Unresolved("dict unpacking is not a static literal")
            keys = [self.evaluate(k, module, depth + 1) for k in node.keys]
            values = [self.evaluate(v, module, depth + 1) for v in node.values]
            try:
                return ({k: v for (k, _), (v, _) in zip(keys, values, strict=True)},
                        worst(h for _, h in keys + values))
            except TypeError:
                raise Unresolved("an unhashable dict key") from None
        if isinstance(node, ast.Call):
            fn = node.func
            if (isinstance(fn, ast.Name) and fn.id in SAFE_CALLS and not node.keywords and len(node.args) <= 1
                    and not self.shadowed(module, fn.id)):
                if not node.args:
                    return SAFE_CALLS[fn.id](), "literal"
                inner, how = self.evaluate(node.args[0], module, depth + 1)
                if not isinstance(inner, (tuple, list, set, frozenset)):
                    raise Unresolved(f"{fn.id}() of a {type(inner).__name__}")
                try:
                    return SAFE_CALLS[fn.id](inner), how
                except TypeError:
                    raise Unresolved(f"{fn.id}() of unhashable elements") from None
            raise Unresolved(f"call to {ast.unparse(fn)}() is not a static literal")
        if isinstance(node, (ast.Name, ast.Attribute)):
            parts = dotted(node)
            row = self.walk(self.module_binding(module, parts[0], depth + 1), parts[1:], depth + 1)
            if row[0] == "expr":
                value, _ = self.evaluate(row[1], row[2], depth + 1)
                return value, "followed"
            if row[0] == "enum_member":
                raise Unresolved(f"{ast.unparse(node)} is an enum member object, not a literal")
            raise Unresolved(f"{ast.unparse(node)} is a {row[0]}, not a literal")
        raise Unresolved(f"{type(node).__name__} expression {ast.unparse(node)[:60]!r} is not a static literal")

    def resolve_key(self, key):
        parts = key.split(".")
        suffix = parts.pop() if parts[-1] in {"value", "name"} else None
        for i in range(len(parts) - 1, 0, -1):
            module = ".".join(parts[:i])
            if self.repo.module_file(module):
                break
        else:
            raise Unresolved(f"no prefix of {key} is a tracked worktree module")
        row = self.walk(("module", module, None, None), parts[i:], 0)
        if row[0] == "enum_member":
            info = row[1]
            if suffix == "name":
                if info["canonical"] is None:
                    raise Unresolved("an earlier member value is unresolved, so the canonical name is unknown")
                return {"kind": "enum .name", "value": info["canonical"], "how": "enum member",
                        "origin": row[3], "enum": info}
            kind = "enum .value" if suffix == "value" else "enum member"
            return {"kind": kind, "value": info["value"], "how": "enum member", "origin": row[3], "enum": info}
        if suffix is not None:
            raise Unresolved(f"{'.'.join(parts)} is not a resolvable enum member, so .{suffix} is not resolved")
        if row[0] != "expr":
            raise Unresolved(f"{key} is a {row[0]}, not a literal constant")
        value, how = self.evaluate(row[1], row[2], 0)
        return {"kind": "constant", "value": value, "how": how, "origin": row[3], "source": ast.unparse(row[1])}


def render(value):
    """Python source of a resolved literal (ruff format normalises the quotes afterwards)."""
    if value is None or isinstance(value, (bool, int, str, bytes)):
        return repr(value)
    if isinstance(value, float):
        if not math.isfinite(value):
            raise Unresolved("not finite")
        return repr(value)
    if isinstance(value, tuple):
        if len(value) == 1:
            return f"({render(value[0])},)"
        return "(" + ", ".join(render(v) for v in value) + ")"
    if isinstance(value, list):
        return "[" + ", ".join(render(v) for v in value) + "]"
    if isinstance(value, (set, frozenset)):
        inner = ", ".join(sorted(render(v) for v in value))
        if isinstance(value, frozenset):
            return f"frozenset({{{inner}}})" if value else "frozenset()"
        return f"{{{inner}}}" if value else "set()"
    if isinstance(value, dict):
        return "{" + ", ".join(f"{render(k)}: {render(v)}" for k, v in value.items()) + "}"
    raise Unresolved(f"{type(value).__name__} has no literal form")


def render_checked(value):
    text = render(value)
    back, _ = Resolver(None).evaluate(ast.parse(text, mode="eval").body, None)
    if type(back) is not type(value) or back != value:
        raise Unresolved("the rendered literal does not round-trip")
    return text


def jsonable(value):
    if isinstance(value, bytes):
        return {"bytes_hex": value.hex()}
    if isinstance(value, (set, frozenset)):
        return sorted((jsonable(v) for v in value), key=repr)
    if isinstance(value, (tuple, list)):
        return [jsonable(v) for v in value]
    if isinstance(value, dict):
        return {repr(k): jsonable(v) for k, v in value.items()}
    return value


# ---------------------------------------------------------------- the test file side
def module_scope_bindings(tree):
    """Module-scope binding counts as the guard indexes them, and the runtime imports made directly in
    the module body: name -> dotted reference (only names bound exactly once)."""
    counts, runtime = {}, {}

    def add(name):
        counts[name] = counts.get(name, 0) + 1

    def visit(node, top):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            add(node.name)
            return
        if isinstance(node, ast.Lambda):
            return
        if isinstance(node, (ast.Assign, ast.AnnAssign, ast.NamedExpr)):
            for target in node.targets if isinstance(node, ast.Assign) else [node.target]:
                for name in stored_names(target):
                    add(name)
        elif isinstance(node, (ast.AugAssign, ast.For, ast.AsyncFor)):
            for name in stored_names(node.target):
                add(name)
        elif isinstance(node, ast.Import):
            for a in node.names:
                name = a.asname or a.name.split(".")[0]
                add(name)
                if top:
                    runtime[name] = a.name if a.asname else a.name.split(".")[0]
        elif isinstance(node, ast.ImportFrom):
            for a in node.names:
                add(a.asname or a.name)
                if top and node.module and not node.level:
                    runtime[a.asname or a.name] = f"{node.module}.{a.name}"
        for child in ast.iter_child_nodes(node):
            visit(child, False)

    for stmt in tree.body:
        visit(stmt, True)
    return counts, {n: r for n, r in runtime.items() if counts.get(n) == 1}


def spelling_for(key, runtime):
    best = None
    for name, ref in runtime.items():
        if key == ref or key.startswith(ref + "."):
            spelled = name + key[len(ref):]
            if best is None or len(spelled) < len(best):
                best = spelled
    return best


def import_plan(repo, key, counts):
    """(module, name, alias, spelling) of a new top-level from-import that the guard resolves to key."""
    parts = key.split(".")
    for i in range(len(parts) - 1, 0, -1):
        module = ".".join(parts[:i])
        if repo.module_file(module):
            break
    else:
        return None
    first, rest = parts[i], parts[i + 1:]
    alias = None
    if counts.get(first):
        if first.isupper():
            alias = "PINNED_" + first
        elif first[:1].isupper():
            alias = "Pinned" + first
        else:
            alias = "pinned_" + first
        base, n = alias, 2
        while counts.get(alias):
            alias, n = f"{base}{n}", n + 1
    return module, first, alias, ".".join([alias or first, *rest])


def added_from_diff(diff_text):
    """Added line numbers from a ``git diff -U0`` exactly as the pre-gate parses them."""
    added = set()
    for hunk in diff_text.splitlines():
        if hunk.startswith("@@"):
            spec = hunk.split("+", 1)[1].split(" ", 1)[0]
            first, _, count = spec.partition(",")
            added.update(range(int(first), int(first) + (int(count) if count else 1)))
    return added


def remap_added(old_text, new_text, old_added):
    a, b = old_text.splitlines(), new_text.splitlines()
    new_added = set()
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if tag == "equal":
            new_added.update(j1 + k + 1 for k in range(i2 - i1) if i1 + k + 1 in old_added)
        elif tag in {"insert", "replace"}:
            new_added.update(range(j1 + 1, j2 + 1))
    return new_added


class Ruff:
    def __init__(self, exe, root):
        self.exe = Path(exe) if exe and Path(exe).is_file() else None
        self.root = root

    def run(self, args, text, path):
        r = subprocess.run([str(self.exe), *args, "--stdin-filename", str(self.root / path), "-"], input=text,
                           capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=self.root)
        return r.returncode, r.stdout, r.stderr

    def format(self, text, path):
        if self.exe is None:
            return text
        rc, out, _ = self.run(["format"], text, path)
        return out if rc == 0 and out else text

    def sort_imports(self, text, path):
        if self.exe is None:
            return text
        rc, out, _ = self.run(["check", "--fix", "--select", "I001"], text, path)
        return out if rc in {0, 1} and out.strip() else text

    def codes(self, text, path):
        rc, out, err = self.run(["check", "--output-format", "concise"], text, path)
        rows = [line for line in out.splitlines() if re.search(r":\d+:\d+: [A-Z]+\d+", line)]
        return rc, rows, err

    def formatted(self, text, path):
        rc, out, _ = self.run(["format"], text, path)
        return rc == 0 and out == text

    def verdicts(self, text, path, before=None):
        """ruff check/format of the edited text; with ``before`` (the unedited text) a failure that the
        unedited file already had is reported as pre-existing, and only a new diagnostic code fails."""
        if self.exe is None:
            return {"ruff check": "not run: ruff not found", "ruff format": "not run: ruff not found"}
        rc, rows, err = self.codes(text, path)
        if rc == 0:
            check = "pass"
        elif before is None:
            check = "FAIL: " + " | ".join((rows or err.strip().splitlines())[:6])
        else:
            def tally(found):
                counts = {}
                for line in found:
                    code = re.search(r":\d+:\d+: ([A-Z]+\d+)", line).group(1)
                    counts[code] = counts.get(code, 0) + 1
                return counts
            old = tally(self.codes(before, path)[1])
            new = [c for c, n in tally(rows).items() if n > old.get(c, 0)]
            if not rows:
                check = "FAIL: " + " | ".join(err.strip().splitlines()[:6])
            elif new:
                check = "FAIL (new): " + " | ".join(r for r in rows if any(f": {c}" in r for c in new))[:600]
            else:
                check = f"pass (pre-existing, unchanged: {len(rows)} diagnostics in the unedited file)"
        if self.formatted(text, path):
            fmt = "pass"
        elif before is not None and not self.formatted(before, path):
            fmt = "pass (pre-existing: the unedited file is not ruff-formatted either; the appended function is)"
        else:
            fmt = "FAIL: ruff format would change the file"
        return {"ruff check": check, "ruff format": fmt}


def build_text(orig, tree, new_imports, func_text, ruff, path):
    newline = "\r\n" if "\r\n" in orig else "\n"
    text = orig.replace("\r\n", "\n")
    if new_imports:
        lines = text.splitlines(keepends=True)
        defs = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
        first_def = next((s.lineno for s in tree.body if isinstance(s, defs)), len(lines) + 1)
        imports = [s for s in tree.body if isinstance(s, (ast.Import, ast.ImportFrom)) and s.lineno < first_def]
        if imports:
            at = imports[-1].end_lineno
        else:
            at = tree.body[0].end_lineno if tree.body and isinstance(tree.body[0], ast.Expr) else 0
        stmts = [f"from {m} import {n}" + (f" as {a}" if a else "") + "\n" for m, n, a in new_imports]
        text = "".join(lines[:at] + stmts + lines[at:])
        if ruff.exe is not None and not any(": I001" in row for row in ruff.codes(orig, path)[1]):
            text = ruff.sort_imports(text, path)  # only our import moves: the unedited block was sorted
    text = text.rstrip("\n") + "\n\n\n" + func_text
    return text.replace("\n", newline) if newline != "\n" else text


def function_name(path, counts):
    base = f"test_{Path(path).stem.removeprefix('test_')}_pins_its_subject_constants"
    name, n = base, 2
    while counts.get(name):
        name, n = f"{base}_{n}", n + 1
    return name


def candidate_forms(spelling, row):
    literal = row["literal"]
    if row["kind"] == "enum member":
        forms = [("value", f"{spelling}.value == {literal}")]
        if row["enum"]["member_equals_value"]:
            forms.append(("direct", f"{spelling} == {literal}"))
        return forms
    return [("direct", f"{spelling} == {literal}")]


def pin_warnings(repo, path, old_sha):
    found = []
    if MANIFEST in repo.tracked and f'"{path}"' in repo.text(MANIFEST):
        found.append(f"{path} has a row in {MANIFEST}: update its sha256 in the same commit")
    for f in sorted(repo.tracked):
        if not f.endswith((".py", ".json", ".toml")) or Path(f).name.startswith("bootstrap") or f.startswith(".cache"):
            continue
        try:
            body = repo.text(f)
        except (OSError, UnicodeDecodeError):
            continue
        if old_sha in body:
            found.append(f"{f} holds the current sha256 of {path}: move that pin in the same commit")
        if f.startswith(("tests/", "scripts/")) and f.endswith(".py"):
            for m in PIN.finditer(body):
                if (path == m.group(1) or path.endswith("/" + m.group(1))) and m.group(2) != old_sha:
                    found.append(f"{f} names {m.group(1)} next to {m.group(2)[:12]}...: check whether it pins this file")
    return found


# ---------------------------------------------------------------- driver
def load_guard():
    pin = None
    for node in ast.parse(PREGATE.read_text(encoding="utf-8")).body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "ORACLE_HELPER_SHA256"
                                                for t in node.targets):
            pin = node.value.value if isinstance(node.value, ast.Constant) else None
    data = GUARD.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    if pin is None or digest != pin:
        print(f"IDENTITY: {GUARD.name} sha256 {digest} differs from pregate.py ORACLE_HELPER_SHA256 {pin}",
              file=sys.stderr)
        sys.exit(2)
    namespace = {"__name__": "pin_gen_self_oracle_pinned", "__file__": str(GUARD)}
    exec(compile(data, str(GUARD), "exec"), namespace)  # the project's own reviewed tool bytes, no product code
    return namespace["findings"], digest


def parse_findings(output):
    rows, other = [], []
    for line in output.splitlines():
        m = FINDING.search(line)
        if m:
            rows.append({"finding": m.group(0), "path": m.group("path").replace("\\", "/"),
                         "line": int(m.group("line")), "constant": m.group("key")})
        elif GUARD_LINE.search(line):
            other.append(GUARD_LINE.search(line).group(0))
    return rows, other


def target_keys(findings_list, keys):
    return [f for f in findings_list if (m := FINDING.search(f)) and m.group("key") in keys]


def compose(ctx, path, orig, tree, name, pins, new_imports, old_added):
    """Function text, edited file text and the guard's findings on it for the current form choices."""
    asserts = sorted(p["forms"][p["choice"]][1] for p in pins.values() if p["choice"] is not None)
    func = ctx["ruff"].format(f"def {name}() -> None:\n" + "".join(f"    assert {a}\n" for a in asserts), path)
    heads = {re.split(r"[ .]", a, maxsplit=1)[0] for a in asserts}
    used = [imp for imp in new_imports if (imp[2] or imp[1]) in heads]
    text = build_text(orig, tree, used, func, ctx["ruff"], path)
    after = ctx["guard"](text, path, remap_added(orig, text, old_added), ctx["repo"].read_guard_module)
    return func, used, text, after


def plan_file(ctx, path, rows):
    repo = ctx["repo"]
    orig = repo.text(path)
    tree = ast.parse(orig)
    counts, runtime = module_scope_bindings(tree)
    old_added = added_from_diff(repo.git("diff", "-U0", ctx["merge_base"], "--", path))
    before = ctx["guard"](orig, path, old_added, repo.read_guard_module)
    keys = {r["constant"] for r in rows}
    targets_before = target_keys(before, keys)
    report = {"replay_before": targets_before, "replay_other_before": [f for f in before if f not in targets_before]}
    pins, new_imports = {}, []
    for row in rows:
        key = row["constant"]
        if key in pins or row["status"] != "RESOLVED":
            continue
        spelling = spelling_for(key, runtime)
        if spelling is None:
            base_key = key.rsplit(".", 1)[0] if row["kind"] in {"enum .value", "enum .name"} else key
            plan = import_plan(repo, base_key, counts)
            if plan is None:
                row.update(status="UNSATISFIED", reason="no worktree module prefix to import the constant from")
                continue
            module, first, alias, spelling = plan
            spelling += key[len(base_key):]
            if (module, first, alias) not in new_imports:
                new_imports.append((module, first, alias))
                counts[alias or first] = 1
            row["new_import"] = f"from {module} import {first}" + (f" as {alias}" if alias else "")
        row["spelling"] = spelling
        pins[key] = {"forms": candidate_forms(spelling, row), "choice": 0}
    name = function_name(path, counts)
    for _ in range(4):
        if not any(p["choice"] is not None for p in pins.values()):
            break
        _, _, _, after = compose(ctx, path, orig, tree, name, pins, new_imports, old_added)
        remaining = {m.group("key") for f in after if (m := FINDING.search(f))}
        remaining &= {k for k, p in pins.items() if p["choice"] is not None}
        if not remaining:
            break
        for key in remaining:
            p = pins[key]
            p["choice"] = p["choice"] + 1 if p["choice"] + 1 < len(p["forms"]) else None
    for row in rows:
        p = pins.get(row["constant"])
        if p is None or row["status"] != "RESOLVED":
            continue
        if p["choice"] is None:
            tried = "; ".join(f[1] for f in p["forms"])
            row.update(status="UNSATISFIED", reason=f"the guard credits none of the runtime-true forms: {tried}")
        else:
            row["form"], row["assert"] = p["forms"][p["choice"]]
    if not any(p["choice"] is not None for p in pins.values()):
        report.update(function=None, reason="no pin to generate")
        return report, None
    func, used, text, after = compose(ctx, path, orig, tree, name, pins, new_imports, old_added)
    other_before = {re.sub(r":\d+:", ":", f, count=1) for f in report["replay_other_before"]}
    targets_after = target_keys(after, keys)
    report.update(
        function_name=name, function=func,
        new_imports=[f"from {m} import {n}" + (f" as {a}" if a else "") for m, n, a in used],
        replay_after=targets_after,
        introduced=[f for f in after if f not in targets_after
                    and re.sub(r":\d+:", ":", f, count=1) not in other_before],
        **ctx["ruff"].verdicts(text, path, orig),
        pin_warnings=pin_warnings(repo, path, hashlib.sha256(orig.encode("utf-8")).hexdigest()),
    )
    return report, (orig, text)


def main():
    ap = argparse.ArgumentParser(description="Literal pins for pre-gate 'unpinned subject constant' findings.")
    ap.add_argument("worktree")
    ap.add_argument("--base", default="origin/main")
    ap.add_argument("--from", dest="saved", help="parse a saved pre-gate output instead of running the pre-gate")
    ap.add_argument("--write", action="store_true", help="append the functions to the test files of the worktree")
    ap.add_argument("--json", help="also write the JSON report to this path")
    ap.add_argument("--mypy", action="store_true", help="after --write, run mypy --strict on the edited files")
    ap.add_argument("--pregate-full", action="store_true", help="run the pre-gate without --affected-only")
    ap.add_argument("--ruff", default=str(DEFAULT_RUFF))
    args = ap.parse_args()
    guard, guard_sha = load_guard()
    repo = Repo(args.worktree)
    merge_base = repo.git("merge-base", args.base, "HEAD").strip()
    if args.saved:
        output, source = Path(args.saved).read_text(encoding="utf-8"), f"--from {args.saved}"
    else:
        cmd = [sys.executable, "-I", str(PREGATE), str(repo.root), "--base", args.base]
        if not args.pregate_full:
            cmd.append("--affected-only")
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
        output, source = r.stdout + r.stderr, "pregate.py " + " ".join(cmd[3:])
    rows, other = parse_findings(output)
    resolver = Resolver(repo)
    for row in rows:
        try:
            resolved = resolver.resolve_key(row["constant"])
            row.update(status="RESOLVED", kind=resolved["kind"], literal=render_checked(resolved["value"]),
                       value=jsonable(resolved["value"]), how=resolved["how"], origin=resolved["origin"])
            if "source" in resolved:
                row["source_expr"] = resolved["source"]
            if "enum" in resolved:
                row["enum"] = {k: v for k, v in resolved["enum"].items() if k != "value"}
        except Unresolved as exc:
            row.update(status="UNRESOLVED", reason=str(exc))
        except (OSError, SyntaxError, UnicodeDecodeError) as exc:
            row.update(status="UNRESOLVED", reason=f"source unreadable: {exc}")
    ctx = {"repo": repo, "guard": guard, "ruff": Ruff(args.ruff, repo.root), "merge_base": merge_base}
    files, texts = {}, {}
    for path in sorted({r["path"] for r in rows}):
        files[path], text = plan_file(ctx, path, [r for r in rows if r["path"] == path])
        if text is not None:
            texts[path] = text
    if args.write:
        for path, (orig, text) in list(texts.items()):
            if repo.git("status", "--porcelain", "--", path).strip() or repo.text(path) != orig:
                files[path]["written"] = "REFUSED: the file has uncommitted changes"
                del texts[path]
                continue
            with open(repo.root / path, "w", encoding="utf-8", newline="") as handle:
                handle.write(text)
            on_disk = repo.text(path)
            added = added_from_diff(repo.git("diff", "-U0", merge_base, "--", path))
            verdicts = ctx["ruff"].verdicts(on_disk, path, orig)
            files[path].update(written=True, replay_on_disk=guard(on_disk, path, added, repo.read_guard_module),
                               **{k + " on disk": v for k, v in verdicts.items()})
        if args.mypy and texts:
            r = subprocess.run([str(DEFAULT_PY), "-m", "mypy", "--strict", *texts], cwd=repo.root,
                               capture_output=True, text=True, encoding="utf-8", errors="replace")
            verdict = "pass" if r.returncode == 0 else "FAIL: " + " | ".join(r.stdout.strip().splitlines()[-6:])
            for path in texts:
                files[path]["mypy --strict"] = verdict
    counts = {s: sum(r["status"] == s for r in rows) for s in ("RESOLVED", "UNRESOLVED", "UNSATISFIED")}
    proved = all(not f.get("replay_after") and not f.get("introduced") and not f.get("replay_on_disk")
                 and all(str(v).startswith(("pass", "not run")) for k, v in f.items() if k.startswith(("ruff", "mypy")))
                 for f in files.values())
    report = {
        "worktree": str(repo.root), "head": repo.git("rev-parse", "HEAD").strip(), "base": args.base,
        "merge_base": merge_base, "guard_sha256": guard_sha, "source": source,
        "mode": "write" if args.write else "dry-run",
        "summary": {"findings": len(rows), "constants": len({r["constant"] for r in rows}), **counts,
                    "proved": proved},
        "findings": rows, "not_handled": other, "files": files,
    }
    blob = json.dumps(report, indent=2, ensure_ascii=False)
    if args.json:
        Path(args.json).write_text(blob + "\n", encoding="utf-8")
    print(blob)
    for path, info in files.items():
        if info.get("function"):
            print(f"\n=== {path}: append ({'written' if info.get('written') is True else 'dry run'}) ===")
            for imp in info.get("new_imports", []):
                print(f"# new top-level import: {imp}")
            print(info["function"], end="")
    ok = counts["UNRESOLVED"] == 0 and counts["UNSATISFIED"] == 0 and proved
    print(f"\nPIN-GEN {'GREEN' if ok else 'RED'}: {len(rows)} findings, {counts}, proved={proved}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
