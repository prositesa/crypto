"""Rule family HYG: no import-time side effects, no mutable global state, no silenced code rules.

Code rules (Step 1b): "No import-time side effects, no mutable global state, no magic numbers
(named constants with a cited document id, or configuration keys)". ruff holds the magic-number
rule (``PLR2004``) and the clock and encoding rules, but a ``# noqa`` silences ruff, so the
suppression of those particular rules in ``src/`` is itself a finding here.

Rules:
    HYG-1  a module-level statement that does work at import time (a call statement, a loop, a
           ``with``, an augmented assignment, a ``raise``). A bare string or ``...`` is not work
           (attribute docstrings). A finite native-local definition prefix may be proved
           effect-free; unknown eager work/imports end that proof. Callable metadata alone
           never proves a call pure. Cross-source declarations need separate effect proof.
    HYG-2  mutable global state: a module-level name bound to an empty container or to a
           container constructor call (a cache, a registry in the making), or to any container
           that a function later mutates (``append``, ``update``, item assignment, ...). A
           non-empty table that nothing mutates is a constant and is accepted; make it a
           ``MappingProxyType``, a tuple or a frozenset if it must be provably read-only.
    HYG-3  a ``global`` statement
    HYG-4  a ``# noqa`` that silences a code rule (blanket, clock, encoding, magic number)
"""

import ast
import hashlib
import io
import json
import re
import subprocess
import sys
import tokenize
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from types import CodeType

from tests.architecture.rules.sources import Resolver, Violation

MUTABLE_CONSTRUCTORS = frozenset(
    {
        "list", "dict", "set", "bytearray", "collections.deque", "collections.defaultdict",
        "collections.OrderedDict", "collections.Counter", "collections.ChainMap", "deque",
        "defaultdict", "OrderedDict", "Counter",
    }
)  # fmt: skip
MUTABLE_DISPLAYS = (ast.List, ast.Dict, ast.Set, ast.ListComp, ast.DictComp, ast.SetComp)
EXEMPT_MODULE_NAMES = frozenset({"__all__"})
MUTATING_METHODS = frozenset(
    {
        "append", "extend", "insert", "add", "update", "setdefault", "pop", "popitem", "clear",
        "remove", "discard", "sort", "reverse", "appendleft", "extendleft", "popleft",
    }
)  # fmt: skip
# Rules that carry a Step 1b code rule; suppressing one of them in src/ is a finding.
PROTECTED_CODES = re.compile(r"^(TID251|PLW1514|PLR2004|DTZ\d+)$")
_NOQA = re.compile(r"#\s*noqa\b(?::\s*(?P<codes>[A-Za-z0-9_, ]+))?", re.IGNORECASE)
_CODE_SEPARATOR = re.compile(r"[,\s]+")
_WORK_STATEMENTS = (
    ast.For,
    ast.AsyncFor,
    ast.While,
    ast.With,
    ast.AsyncWith,
    ast.AugAssign,
    ast.Delete,
    ast.Raise,
    ast.Assert,
    ast.Match,
)


def _is_main_guard(test: ast.expr) -> bool:
    return (
        isinstance(test, ast.Compare)
        and isinstance(test.left, ast.Name)
        and test.left.id == "__name__"
        and len(test.comparators) == 1
        and isinstance(test.comparators[0], ast.Constant)
        and test.comparators[0].value == "__main__"
    )


def _is_container_display(value: ast.expr) -> bool:
    return isinstance(value, MUTABLE_DISPLAYS)


def _is_empty_or_constructed(value: ast.expr | None, resolver: Resolver) -> bool:
    """An empty container display, or a call of a container constructor."""
    if value is None:
        return False
    if isinstance(value, ast.List | ast.Set) and not value.elts:
        return True
    if isinstance(value, ast.Dict) and not value.keys:
        return True
    if isinstance(value, ast.ListComp | ast.DictComp | ast.SetComp):
        return True
    return isinstance(value, ast.Call) and resolver.qualified(value.func) in MUTABLE_CONSTRUCTORS


def _bound_names(node: ast.Assign | ast.AnnAssign) -> list[str]:
    targets = node.targets if isinstance(node, ast.Assign) else [node.target]
    return [target.id for target in targets if isinstance(target, ast.Name)]


def _module_containers(statements: list[ast.stmt], resolver: Resolver) -> dict[str, ast.stmt]:
    """Module-level names bound to a mutable container display or constructor call."""
    found: dict[str, ast.stmt] = {}
    for node in statements:
        if isinstance(node, ast.Assign | ast.AnnAssign) and node.value is not None:
            mutable = _is_container_display(node.value) or _is_empty_or_constructed(
                node.value, resolver
            )
            if mutable:
                found.update(
                    {name: node for name in _bound_names(node) if name not in EXEMPT_MODULE_NAMES}
                )
        elif isinstance(node, ast.If):
            found.update(_module_containers(node.body + node.orelse, resolver))
        elif isinstance(node, ast.Try):
            found.update(_module_containers(node.body + node.orelse + node.finalbody, resolver))
    return found


def _locally_bound(function: ast.FunctionDef | ast.AsyncFunctionDef) -> set[str]:
    args = function.args
    names = {a.arg for a in [*args.posonlyargs, *args.args, *args.kwonlyargs]}
    names.update(a.arg for a in (args.vararg, args.kwarg) if a is not None)
    declared_global: set[str] = set()
    for node in ast.walk(function):
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
            names.add(node.id)
        elif isinstance(node, ast.Global):
            declared_global.update(node.names)
    return names - declared_global


def _mutated_names(tree: ast.Module, containers: set[str]) -> dict[str, int]:
    """Names of ``containers`` that some function mutates, with the line of the first mutation."""
    mutated: dict[str, int] = {}
    for function in ast.walk(tree):
        if not isinstance(function, ast.FunctionDef | ast.AsyncFunctionDef):
            continue
        candidates = containers - _locally_bound(function)
        for node in ast.walk(function):
            hit = _mutated_name(node)
            if hit is not None and hit[0] in candidates:
                mutated.setdefault(hit[0], hit[1])
    return mutated


def _mutated_name(node: ast.AST) -> tuple[str, int] | None:
    """The module-level name that ``node`` mutates in place, and the line, if it is one."""
    if (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr in MUTATING_METHODS
        and isinstance(node.func.value, ast.Name)
    ):
        return node.func.value.id, node.lineno
    if isinstance(node, ast.Assign | ast.Delete):
        targets = node.targets
    elif isinstance(node, ast.AugAssign | ast.AnnAssign):
        targets = [node.target]
    else:
        return None
    for target in targets:
        if isinstance(target, ast.Subscript) and isinstance(target.value, ast.Name):
            return target.value.id, node.lineno
    return None


@dataclass(frozen=True, slots=True)
class _DefinitionValue:
    """Finite native definition DATA; never a value obtained by executing source."""

    kind: str
    identity: object
    owned: bool = False
    items: tuple["_DefinitionValue", ...] = ()


@dataclass(frozen=True, slots=True)
class _ImportFootprint:
    """Initializer integrity is separate from declaration-effect acceptance."""

    facts: "_DefinitionFacts"
    writes: frozenset[tuple[object, str]]
    contains_own_state: bool


@dataclass(slots=True)
class _LocalDictionary:
    owner: str
    values: dict[tuple[str, object], _DefinitionValue]
    definition_scope: bool


@dataclass(slots=True)
class _DefinitionGenerator:
    node: ast.GeneratorExp
    lexical: "_DefinitionFacts"
    first: _DefinitionValue
    consumed: bool = False


@dataclass(frozen=True, slots=True)
class _CStep:
    kind: str
    text: str = ""
    body: tuple["_CStep", ...] = ()
    alternative: tuple["_CStep", ...] = ()


_C_TOKENS = re.compile(
    r"/\*.*?\*/|//[^\n]*|\"(?:\\.|[^\"\\])*\"|'(?:\\.|[^'\\])*'"
    r"|[A-Za-z_]\w*|0[xX][\da-fA-F]+|\d+|->|==|!=|<=|>=|&&|\|\||<<|>>|[^\s]",
    re.DOTALL,
)


def _native_c_tokens(source: str) -> tuple[str, ...]:
    # Preprocessor directives do not execute on the selected runtime path. An override of
    # a consumed operation is separately refused before this bounded C-body parser runs.
    source = re.sub(r"(?m)^\s*#(?:[^\n]*\\\n)*[^\n]*", "", source)
    return tuple(token for token in _C_TOKENS.findall(source) if not token.startswith(("/*", "//")))


class _NativeCBody:
    """Only compound/if/label/simple C statements; never execute or compile C source."""

    def __init__(self, tokens: tuple[str, ...]) -> None:
        self.tokens, self.offset = tokens, 0

    def balanced(self, opening: str, closing: str) -> tuple[str, ...] | None:
        if self.offset >= len(self.tokens) or self.tokens[self.offset] != opening:
            return None
        self.offset += 1
        start, depth = self.offset, 1
        while self.offset < len(self.tokens):
            token = self.tokens[self.offset]
            self.offset += 1
            depth += (token == opening) - (token == closing)
            if depth == 0:
                return self.tokens[start : self.offset - 1]
        return None

    def statement(self) -> _CStep | None:
        if self.offset >= len(self.tokens):
            return None
        token = self.tokens[self.offset]
        if token == "{":
            content = self.balanced("{", "}")
            children = None if content is None else _NativeCBody(content).all()
            return None if children is None else _CStep("block", body=children)
        if token == "if":
            return self.condition()
        if self.offset + 1 < len(self.tokens) and self.tokens[self.offset + 1] == ":":
            self.offset += 2
            return _CStep("label", token)
        return self.simple_statement()

    def simple_statement(self) -> _CStep | None:
        start, parentheses, initializer = self.offset, 0, 0
        while self.offset < len(self.tokens):
            token = self.tokens[self.offset]
            self.offset += 1
            parentheses += (token == "(") - (token == ")")
            initializer += (token == "{") - (token == "}")
            if token == ";" and parentheses == 0 and initializer == 0:
                return _CStep("simple", " ".join(self.tokens[start : self.offset]))
            if initializer < 0 or parentheses < 0:
                return None
        return None

    def condition(self) -> _CStep | None:
        self.offset += 1
        test = self.balanced("(", ")")
        body = self.statement()
        if test is None or body is None:
            return None
        alternative: tuple[_CStep, ...] = ()
        if self.offset < len(self.tokens) and self.tokens[self.offset] == "else":
            self.offset += 1
            otherwise = self.statement()
            if otherwise is None:
                return None
            alternative = (otherwise,)
        return _CStep("if", " ".join(test), (body,), alternative)

    def all(self) -> tuple[_CStep, ...] | None:
        result: list[_CStep] = []
        while self.offset < len(self.tokens):
            node = self.statement()
            if node is None:
                return None
            result.append(node)
        return tuple(result)

    @classmethod
    def function_tokens(cls, source: str, name: str) -> tuple[str, ...] | None:
        tokens = _native_c_tokens(source)
        found: list[tuple[str, ...]] = []
        for index, token in enumerate(tokens[:-1]):
            if token != name or tokens[index + 1] != "(":
                continue
            reader = cls(tokens)
            reader.offset = index + 1
            if reader.balanced("(", ")") is None:
                continue
            if reader.offset < len(tokens) and tokens[reader.offset] == "{":
                body = reader.balanced("{", "}")
                if body is not None:
                    found.append(body)
        return found[0] if len(found) == 1 else None

    @classmethod
    def function(cls, source: str, name: str) -> tuple[_CStep, ...] | None:
        tokens = cls.function_tokens(source, name)
        return None if tokens is None else cls(tokens).all()


def _native_c_path(
    nodes: tuple[_CStep, ...],
    conditions: Mapping[str, bool],
    safe: frozenset[str],
    trace: list[tuple[str, str]],
) -> str | None:
    """A finite selected CFG path; every reached condition/operation needs a proof rule."""
    labels = {node.text: index for index, node in enumerate(nodes) if node.kind == "label"}
    index, fuel = 0, len(nodes) * 4 + 1
    while index < len(nodes) and fuel:
        fuel -= 1
        node = nodes[index]
        index += 1
        outcome = _native_c_step(node, conditions, safe, trace)
        if outcome is None:
            return None
        if outcome.startswith("goto "):
            label = outcome.removeprefix("goto ")
            if label not in labels:
                return outcome
            index = labels[label] + 1
        elif outcome.startswith("return "):
            return outcome
    return "fallthrough" if index == len(nodes) else None


def _native_c_step(
    node: _CStep,
    conditions: Mapping[str, bool],
    safe: frozenset[str],
    trace: list[tuple[str, str]],
) -> str | None:
    if node.kind == "label":
        return "continue"
    if node.kind == "simple":
        return _native_c_operation(node.text, safe, trace)
    if node.kind == "block":
        outcome = _native_c_path(node.body, conditions, safe, trace)
        return "continue" if outcome == "fallthrough" else outcome
    if node.kind != "if" or node.text not in conditions:
        return None
    trace.append(("condition", node.text))
    outcome = _native_c_path(
        node.body if conditions[node.text] else node.alternative, conditions, safe, trace
    )
    return "continue" if outcome == "fallthrough" else outcome


def _native_c_operation(
    text: str, safe: frozenset[str], trace: list[tuple[str, str]]
) -> str | None:
    if text not in safe:
        return None
    trace.append(("simple", text))
    return text.removesuffix(" ;") if text.startswith(("return ", "goto ")) else "continue"


@dataclass(frozen=True, slots=True)
class _NativeAnalysisOrigin:
    """Live fixed-child entry references, never a serialized DATA snapshot/checker.

    Only the fixed isolated analyzer driver creates this record. Its actual same-child
    references precede framework imports; analysis subjects are parsed, never executed.
    This is the explicit HYG R2 initial-native environment assumption, not VM purity.
    """

    system: object
    builtins: object
    before: tuple[object, ...]
    after: tuple[object, ...]

    def unchanged(self) -> bool:
        # The fixed entry holds originals; equality of candidate-supplied metadata pairs
        # is not this entry contract. Serialized fixture fields cannot supply this record.
        native_type = ().__class__.__class__
        native_tuple = ().__class__
        if (
            self.system is not sys
            or native_type(self.before) is not native_tuple
            or native_type(self.after) is not native_tuple
            or native_tuple.__len__(self.before) != 16
            or native_tuple.__len__(self.after) != 16
        ):
            return False
        return (
            all(a is b for a, b in zip(self.before[:14], self.after[:14], strict=True))
            and self.before[14] == self.after[14]
            and self.before[15] is self.after[15]
            and sys.flags.isolated == 1
            and sys.flags.ignore_environment == 1
            and sys.flags.no_site == 1
            and sys.flags.dont_write_bytecode == 1
        )


@dataclass(frozen=True, slots=True)
class _NativeBootstrapEvidence:
    """Qualified observation DATA + original tagged C; no supplied checker or purity flag."""

    implementation: str
    version: tuple[int, int, int]
    observations: Mapping[str, object]
    c_sources: Mapping[str, str]
    origin: _NativeAnalysisOrigin | None = None


class _CachedBootstrapImport:
    """Interpreter-created sys, cached native import only, never an arbitrary importer."""

    def __init__(self, evidence: _NativeBootstrapEvidence) -> None:
        self.evidence = evidence
        self._cached_effect: bool | None = None
        self._bootstrap_key: str | None = None

    def expected_native_context(self) -> bool:
        # These are the exact native fields of the governed early B observation. They
        # constrain the C path; none is a supplied declaration-purity/financial flag.
        data = self.evidence.observations
        required = (
            "all_metadata_pointer_joins_before_after_exact",
            "all_selected_native_dictionary_keys_str_before_after",
            "native_cache_original_sys_builtins_frozen",
            "native_gil_query_kind_name_self_and_identity",
            "native_import_kind_name_self",
            "native_module_kind_mro_immutable",
            "native_original_module_spec_class_mro",
            "observations_before_json_platform_imports",
            "original_builtin_importer_spec_loader_join",
            "spec_original_object_getattribute_no_getattr_initializing_descriptor",
            "regular_abi_empty",
            "importing_builtins_original",
            "gil_enabled",
        )
        return (
            type(self.evidence.origin) is _NativeAnalysisOrigin
            and self.evidence.origin.unchanged()
            and self.evidence.implementation == "cpython"
            and self.evidence.version == (3, 14, 8)
            and all(data.get(name) is True for name in required)
            and all(
                type(data.get(name)) is int and data[name] == 1
                for name in ("isolated", "ignore_environment", "no_site", "dont_write_bytecode")
            )
            and data.get("importtime_present") is False
            and data.get("xoption_keys") == ["utf8"]
            and data.get("fixed_argv_prefix") == ["-I", "-S"]
            and (
                data.get("initializing_present") is True
                or data.get("initializing_present") is False
            )
            and data.get("initializing_value") is False
            and data.get("spec_name") == self.bootstrap_name()
            and data.get("spec_origin") == "built-in"
        )

    @staticmethod
    def operation_sequence(*source: str) -> tuple[str, ...]:
        return tuple(" ".join(_native_c_tokens(statement)) for statement in source)

    def body_path(
        self,
        filename: str,
        function: str,
        conditions: Mapping[str, bool],
        operations: tuple[str, ...],
        expected: str,
    ) -> bool:
        source = self.evidence.c_sources.get(filename)
        if source is None:
            return False
        consumed = {
            "PyMapping_GetOptionalItem",
            "PyObject_GetOptionalAttr",
            "PyObject_IsTrue",
            "PyImport_ImportModuleLevelObject",
            "PyUnicode_Check",
            "PyUnicode_FindChar",
            "Py_NewRef",
            "Py_INCREF",
            "Py_DECREF",
            "Py_XDECREF",
            "import_get_module",
            "import_ensure_initialized",
            "get_modules_dict",
            "_PyModuleSpec_IsInitializing",
            "_PyImport_IsDefaultImportFunc",
            "_PyEval_ImportName",
            "PyLong_AsInt",
        }
        overrides = set(re.findall(r"(?m)^\s*#\s*define\s+([A-Za-z_]\w*)", source))
        if consumed & overrides:
            return False
        body = _NativeCBody.function(source, function)
        if body is None:
            return False
        trace: list[tuple[str, str]] = []
        outcome = _native_c_path(body, conditions, frozenset(operations), trace)
        # Order is part of the proof: a membership-only allow set could accept an early
        # goto/return or omitted cache lookup while borrowing later variable facts.
        return (
            outcome == expected
            and tuple(text for kind, text in trace if kind == "simple") == operations
            and tuple(text for kind, text in trace if kind == "condition") == tuple(conditions)
        )

    def cached_path(self) -> bool:
        if not self.expected_native_context():
            return False
        if self._cached_effect is None:
            self._cached_effect = self.prove_cached_path()
        return self._cached_effect

    def prove_cached_path(self) -> bool:
        present = self.evidence.observations["initializing_present"] is True
        paths = (
            (
                "Python/import.c",
                "_PyImport_InitDefaultImportFunc",
                {
                    (
                        'PyDict_GetItemStringRef ( interp -> builtins , "__import__" , & '
                        "import_func ) <= 0"
                    ): False
                },
                self.operation_sequence(
                    "PyObject *import_func;",
                    "IMPORT_FUNC(interp) = import_func;",
                    "return 0;",
                ),
                "return 0",
            ),
            (
                "Python/import.c",
                "_PyImport_IsDefaultImportFunc",
                {},
                self.operation_sequence("return func == IMPORT_FUNC(interp);"),
                "return func == IMPORT_FUNC ( interp )",
            ),
            (
                "Python/ceval.c",
                "_PyEval_ImportName",
                {
                    (
                        "PyMapping_GetOptionalItem ( frame -> f_builtins , & _Py_ID ( "
                        "__import__ ) , & import_func ) < 0"
                    ): False,
                    "import_func == NULL": False,
                    "locals == NULL": False,
                    "_PyImport_IsDefaultImportFunc ( tstate -> interp , import_func )": True,
                    "ilevel == - 1 && _PyErr_Occurred ( tstate )": False,
                },
                self.operation_sequence(
                    "PyObject *import_func;",
                    "PyObject *locals = frame->f_locals;",
                    "Py_DECREF(import_func);",
                    "int ilevel = PyLong_AsInt(level);",
                    (
                        "return PyImport_ImportModuleLevelObject(name, frame->f_globals, "
                        "locals, fromlist, ilevel);"
                    ),
                ),
                (
                    "return PyImport_ImportModuleLevelObject ( name , frame -> f_globals "
                    ", locals , fromlist , ilevel )"
                ),
            ),
            (
                "Python/bltinmodule.c",
                "builtin___import___impl",
                {},
                self.operation_sequence(
                    "return PyImport_ImportModuleLevelObject(name, globals, locals, "
                    "fromlist, level);"
                ),
                (
                    "return PyImport_ImportModuleLevelObject ( name , globals , locals , "
                    "fromlist , level )"
                ),
            ),
            (
                "Python/import.c",
                "get_modules_dict",
                {"modules == NULL": False},
                self.operation_sequence(
                    "PyObject *modules = MODULES(tstate->interp);", "return modules;"
                ),
                "return modules",
            ),
            (
                "Python/import.c",
                "import_get_module",
                {"modules == NULL": False},
                self.operation_sequence(
                    "PyObject *modules = get_modules_dict(tstate, false);",
                    "PyObject *m;",
                    "Py_INCREF(modules);",
                    "(void)PyMapping_GetOptionalItem(modules, name, &m);",
                    "Py_DECREF(modules);",
                    "return m;",
                ),
                "return m",
            ),
            (
                "Objects/moduleobject.c",
                "_PyModuleSpec_IsInitializing",
                {"spec == NULL": False, "rc > 0": present},
                self.operation_sequence(
                    "PyObject *value;",
                    "int rc = PyObject_GetOptionalAttr(spec, &_Py_ID(_initializing), &value);",
                    *(("rc = PyObject_IsTrue(value);", "Py_DECREF(value);") if present else ()),
                    "return rc;",
                ),
                "return rc",
            ),
            (
                "Python/import.c",
                "import_ensure_initialized",
                {
                    "rc > 0": True,
                    "rc == 0": True,
                    "_PyInterpreterState_GetConfig ( interp ) -> import_time == 2": False,
                },
                self.operation_sequence(
                    "PyObject *spec;",
                    "int rc = PyObject_GetOptionalAttr(mod, &_Py_ID(__spec__), &spec);",
                    "rc = _PyModuleSpec_IsInitializing(spec);",
                    "Py_DECREF(spec);",
                    "goto done;",
                    "return 0;",
                ),
                "return 0",
            ),
        )
        return (
            all(self.body_path(*path) for path in paths)
            and self.module_level_path()
            and self.bootstrap_name() is not None
            and self.cached_native_fields()
        )

    def bootstrap_name(self) -> str | None:
        """Derive the module key from original VM creation/registration, not a name list.

        This proves origin linkage only. VM startup is not claimed globally pure, and a
        pre-site DATA observation does not prove any later site/product prefix harmless.
        """
        if self._bootstrap_key is not None:
            return self._bootstrap_key
        source = self.evidence.c_sources.get("Python/sysmodule.c", "")
        body = _NativeCBody.function(source, "_PySys_Create")
        if body is None:
            return None
        created = self.operation_sequence(
            "PyObject *sysmod = _PyModule_CreateInitialized(&sysmodule, PYTHON_API_VERSION);"
        )
        if sum(node.kind == "simple" and node.text in created for node in body) != 1:
            return None
        names: list[str] = []
        for node in body:
            if node.kind != "if":
                continue
            tokens = tuple(node.text.split())
            prefix = ("_PyImport_FixupBuiltin", "(", "tstate", ",", "sysmod", ",")
            suffix = (",", "modules", ")", "<", "0")
            if tokens[:6] == prefix and tokens[7:] == suffix:
                literal = tokens[6]
                if literal.startswith('"') and literal.endswith('"'):
                    names.append(literal[1:-1])
        self._bootstrap_key = names[0] if len(names) == 1 else None
        return self._bootstrap_key

    def cached_native_fields(self) -> bool:
        # Native field selectors are part of the reached contract. Stripping directives
        # before validating them could hide a callback behind MODULES/IMPORT_FUNC.
        source = self.evidence.c_sources.get("Python/import.c", "")
        logical = source.replace("\\\n", " ")
        definitions = re.findall(
            r"(?m)^\s*#\s*define\s+(MODULES|IMPORT_FUNC)\(([^)]*)\)\s*([^\n]*)",
            logical,
        )
        expected = {
            "MODULES": ("interp", "( interp ) -> imports . modules"),
            "IMPORT_FUNC": ("interp", "( interp ) -> imports . import_func"),
        }
        actual = {
            name: (parameter.strip(), " ".join(_native_c_tokens(body)))
            for name, parameter, body in definitions
        }
        return len(definitions) == len(expected) and actual == expected

    def admit(
        self, node: ast.Import, facts: "_DefinitionFacts"
    ) -> dict[str, _DefinitionValue] | None:
        if not facts.builtins_original or len(node.names) != 1 or not self.cached_path():
            return None
        alias = node.names[0]
        name = self.bootstrap_name()
        if name is None or alias.name != name or "." in alias.name:
            return None
        # No Python initializer/loader/audit callback is reached by this proved path.
        # The returned value is READONLY native bootstrap DATA, not declaration purity.
        return {alias.asname or alias.name: _DefinitionValue("native_system", self)}

    def module_level_path(self) -> bool:
        conditions = {
            "name == NULL": False,
            "! PyUnicode_Check ( name )": False,
            "level < 0": False,
            "level > 0": False,
            "PyUnicode_GET_LENGTH ( name ) == 0": False,
            "mod == NULL && _PyErr_Occurred ( tstate )": False,
            "mod != NULL && mod != Py_None": True,
            "import_ensure_initialized ( tstate -> interp , mod , abs_name ) < 0": False,
            "mod_check != mod": False,
            "fromlist != NULL && fromlist != Py_None": False,
            "! has_from": True,
            "level == 0 || len > 0": True,
            "dot == - 2": False,
            "dot == - 1": True,
            "final_mod == NULL": False,
        }
        safe = self.operation_sequence(
            "PyThreadState *tstate = _PyThreadState_GET();",
            "PyObject *abs_name = NULL;",
            "PyObject *final_mod = NULL;",
            "PyObject *mod = NULL;",
            "PyObject *package = NULL;",
            "PyInterpreterState *interp = tstate->interp;",
            "int has_from;",
            "abs_name = Py_NewRef(name);",
            "mod = import_get_module(tstate, abs_name);",
            "PyObject *mod_check = import_get_module(tstate, abs_name);",
            "Py_DECREF(mod_check);",
            "has_from = 0;",
            "Py_ssize_t len = PyUnicode_GET_LENGTH(name);",
            "Py_ssize_t dot;",
            "dot = PyUnicode_FindChar(name, '.', 0, len, 1);",
            "final_mod = Py_NewRef(mod);",
            "goto error;",
            "Py_XDECREF(abs_name);",
            "Py_XDECREF(mod);",
            "Py_XDECREF(package);",
            "return final_mod;",
        )
        return self.body_path(
            "Python/import.c",
            "PyImport_ImportModuleLevelObject",
            conditions,
            safe,
            "return final_mod",
        )


class _ModuleBindings(ast.NodeVisitor):
    """Bindings of this module only; nested runtime scopes cannot shadow its builtins."""

    def __init__(self, tree: ast.Module) -> None:
        self.names: Counter[str] = Counter()
        self.visit(tree)

    def visit(self, node: ast.AST) -> None:
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
            self.names[node.name] += 1
        elif isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store | ast.Del):
            self.names[node.id] += 1
        elif isinstance(node, ast.Import | ast.ImportFrom):
            self.names.update(alias.asname or alias.name.split(".")[0] for alias in node.names)
        elif (
            isinstance(node, ast.ExceptHandler | ast.MatchAs | ast.MatchStar)
            and node.name is not None
        ):
            self.names[node.name] += 1
            super().visit(node)
        elif isinstance(node, ast.MatchMapping) and node.rest is not None:
            self.names[node.rest] += 1
            super().visit(node)
        else:
            super().visit(node)


class _DefinitionFacts:
    """Prove only native local definition effects, refusing every unknown delegation.

    This is not a Python evaluator or an effect contract keyed by an owner name. A fresh
    undecorated local function/class, native literals and their fixed metadata are the only
    facts. Unknown evaluation invalidates them. No callback, property, user iterator or
    overloaded operator can supply a fact. Cross-source completion calls remain findings.
    """

    def __init__(
        self,
        tree: ast.Module,
        program: "_SourceDefinitionProof | None" = None,
        label: str = "",
        *,
        initializing: bool = False,
    ) -> None:
        self.tree = tree
        self.program, self.label = program, label
        self.initializing = initializing
        self.initialization_owner = label
        self.own_state = False
        self.module_scope = self
        self.function_scope = False
        if self.program is not None:
            self.program.module_scopes.setdefault(label, self)
        self.bindings: dict[str, _DefinitionValue] = {}
        self.module_names = _ModuleBindings(tree).names
        self.builtins_original = not any(
            self.module_names[name]
            for name in (
                "__builtins__",
                "__loader__",
                "__spec__",
                "__dict__",
                "__class__",
                "__path__",
                "__package__",
                "__name__",
                "__file__",
                "__cached__",
            )
        )

    def fork(self) -> "_DefinitionFacts":
        result = _DefinitionFacts(
            self.tree, self.program, self.label, initializing=self.initializing
        )
        result.bindings.update(self.bindings)
        result.builtins_original = self.builtins_original
        result.initialization_owner = self.initialization_owner
        result.own_state = self.own_state
        result.module_scope = self.module_scope
        result.function_scope = self.function_scope
        return result

    def blocked(self) -> "_DefinitionFacts":
        """Unknown eager branch/handler context cannot inherit a prior native proof."""
        result = self.fork()
        result.bindings.clear()
        result.builtins_original = False
        return result

    def value(self, node: ast.expr) -> _DefinitionValue | None:
        if isinstance(node, ast.Constant):
            return _DefinitionValue(type(node.value).__name__, node.value)
        if isinstance(node, ast.Name):
            value = self.bindings.get(node.id)
            if value is None and self.program is not None and self.builtins_original:
                value = self.program.native_name(node.id, self)
            return value
        result = self._derived_value(node)
        if result is None and self.program is not None and isinstance(node, ast.Call):
            return self.program.call(node, self)
        return result

    def _derived_value(self, node: ast.expr) -> _DefinitionValue | None:
        if isinstance(node, ast.Tuple):
            return self._tuple(node)
        if isinstance(node, ast.Attribute):
            return self._attribute(node)
        if isinstance(node, ast.Subscript):
            return self._item(node)
        if isinstance(node, ast.Call):
            return self._intrinsic(node)
        return None if self.program is None else self._constructed_value(node)

    def _constructed_value(self, node: ast.expr) -> _DefinitionValue | None:
        if self.program is None:
            return None
        if isinstance(node, ast.Dict):
            return self.program.dictionary(node, self)
        if isinstance(node, ast.List) and not node.elts:
            return _DefinitionValue("empty_local_list", object(), owned=True)
        if isinstance(node, ast.BoolOp):
            return self.program.native_alternative(node, self)
        if isinstance(node, ast.GeneratorExp):
            return self.program.generator(node, self)
        return None

    def _tuple(self, node: ast.Tuple) -> _DefinitionValue | None:
        values = [self.value(item) for item in node.elts]
        if any(value is None for value in values):
            return None
        items = tuple(value for value in values if value is not None)
        return _DefinitionValue("tuple", node, any(item.owned for item in items), items)

    def _attribute(self, node: ast.Attribute) -> _DefinitionValue | None:
        owner = self.value(node.value)
        if owner is None:
            return None
        if self.program is not None:
            native = self.program.native_attribute(owner, node.attr)
            if native is not None:
                return native
        fields = {
            "function": frozenset(
                {"__code__", "__globals__", "__closure__", "__defaults__", "__kwdefaults__"}
            ),
            "class": frozenset({"__mro__", "__dict__"}),
        }
        if node.attr not in fields.get(owner.kind, frozenset()):
            return None
        return _DefinitionValue("metadata", (owner.identity, node.attr), owner.owned)

    def _item(self, node: ast.Subscript) -> _DefinitionValue | None:
        owner = self.value(node.value)
        if owner is not None and self.program is not None:
            native = self.program.native_item(owner, node.slice, self)
            if native is not None:
                return native
        if (
            owner is None
            or owner.kind != "tuple"
            or not isinstance(node.slice, ast.Constant)
            or type(node.slice.value) is not int
            or not 0 <= node.slice.value < len(owner.items)
        ):
            return None
        return owner.items[node.slice.value]

    def _intrinsic(self, node: ast.Call) -> _DefinitionValue | None:
        if (
            not self.builtins_original
            or not isinstance(node.func, ast.Name)
            or self.module_names[node.func.id]
            or node.func.id in self.bindings
            or node.keywords
        ):
            return None
        if node.func.id == "globals" and not node.args and self.program is not None:
            return _DefinitionValue("module_dictionary", self.module_scope, owned=True)
        if len(node.args) != 1:
            return None
        value = self.value(node.args[0])
        if value is None:
            return None
        if node.func.id == "type":
            return (
                _DefinitionValue("native_kind", value.kind, value.owned)
                if self.program is None
                else self.program.native_value_type(value)
            )
        return self._unary_intrinsic(node.func.id, value)

    def _unary_intrinsic(self, name: str, value: _DefinitionValue) -> _DefinitionValue | None:
        if name == "vars" and self.program is not None:
            return self.program.native_vars(value)
        if name == "tuple" and self.program is not None:
            return self.program.native_tuple(value)
        if name == "len" and value.kind == "tuple":
            return _DefinitionValue("int", len(value.items), value.owned)
        return None

    def predicate(self, node: ast.expr) -> bool:
        if isinstance(node, ast.BoolOp):
            return bool(node.values) and all(self.predicate(value) for value in node.values)
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
            return self.predicate(node.operand)
        if not isinstance(node, ast.Compare):
            return False
        values = [self.value(value) for value in [node.left, *node.comparators]]
        if any(value is None for value in values):
            return False
        known = [value for value in values if value is not None]
        if not any(value.owned for value in known):
            return False
        scalar = {"str", "int", "bool", "bytes", "NoneType", "native_kind"}
        return all(
            isinstance(operator, ast.Is | ast.IsNot)
            or (
                isinstance(operator, ast.Eq | ast.NotEq)
                and left.kind in scalar
                and right.kind in scalar
            )
            for left, operator, right in zip(known, node.ops, known[1:], strict=False)
        )

    def guard(self, node: ast.If) -> bool:
        if node.orelse or len(node.body) != 1 or not self.predicate(node.test):
            return False
        failure = node.body[0]
        if not (
            self.builtins_original
            and isinstance(failure, ast.Raise)
            and failure.cause is None
            and isinstance(failure.exc, ast.Call)
            and len(failure.exc.args) == 1
            and isinstance(failure.exc.args[0], ast.Constant)
            and type(failure.exc.args[0].value) is str
            and not failure.exc.keywords
        ):
            return False
        constructor = failure.exc.func
        direct = (
            isinstance(constructor, ast.Name)
            and constructor.id in {"RuntimeError", "TypeError", "ValueError"}
            and not self.module_names[constructor.id]
            and constructor.id not in self.bindings
        )
        retained = None if self.program is None else self.value(constructor)
        return direct or (
            retained is not None
            and retained.kind == "native_kind"
            and retained.identity in {"RuntimeError", "TypeError", "ValueError"}
        )

    def _delete(self, node: ast.Delete) -> bool:
        names = [target.id for target in node.targets if isinstance(target, ast.Name)]
        if len(names) != len(node.targets) or len(set(names)) != len(names):
            return False
        if not all(name in self.bindings and self.bindings[name].owned for name in names):
            return False
        for name in names:
            del self.bindings[name]
        return True

    def _extend(self, node: ast.AugAssign) -> bool:
        if not isinstance(node.target, ast.Name) or not isinstance(node.op, ast.Add):
            return False
        left, right = self.value(node.target), self.value(node.value)
        if left is None or right is None or left.kind != "tuple" or right.kind != "tuple":
            return False
        if not left.owned or not right.owned:
            return False
        self.bindings[node.target.id] = _DefinitionValue(
            "tuple", node, owned=True, items=left.items + right.items
        )
        return True

    def _loop(self, node: ast.For) -> bool:
        values = self.value(node.iter)
        if (
            node.orelse
            or not isinstance(node.target, ast.Name)
            or values is None
            or values.kind != "tuple"
            or not values.owned
            or not values.items
        ):
            return False
        trial = self.fork()
        for value in values.items:
            trial.bindings[node.target.id] = value
            if not all(
                isinstance(statement, ast.If) and trial.guard(statement) for statement in node.body
            ):
                return False
        self.bindings.update(trial.bindings)
        return True

    def accepts(self, node: ast.stmt) -> bool:
        if not self.builtins_original:
            return False
        if isinstance(node, ast.Delete):
            return self._delete(node)
        if isinstance(node, ast.AugAssign):
            return self._extend(node)
        if isinstance(node, ast.For):
            return self._loop(node)
        if isinstance(node, ast.If):
            return self.guard(node)
        return (
            self.program is not None
            and isinstance(node, ast.Expr)
            and self.value(node.value) is not None
        )

    def _annotation(self, node: ast.expr | None) -> bool:
        if node is None or isinstance(node, ast.Constant):
            return True
        if not isinstance(node, ast.Name):
            return False
        if node.id in self.bindings:
            return self.bindings[node.id].kind == "class"
        return (
            self.builtins_original
            and not self.module_names[node.id]
            and node.id in {"int", "str", "bytes", "bool", "object", "type"}
        )

    def _function(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
        defaults = [*node.args.defaults, *(n for n in node.args.kw_defaults if n is not None)]
        arguments = [*node.args.posonlyargs, *node.args.args, *node.args.kwonlyargs]
        arguments.extend(arg for arg in (node.args.vararg, node.args.kwarg) if arg is not None)
        return (
            not (node.decorator_list or node.type_params)
            and all(isinstance(default, ast.Constant) for default in defaults)
            and (
                (self.program is not None and self.program.deferred_annotations())
                or (
                    all(self._annotation(arg.annotation) for arg in arguments)
                    and self._annotation(node.returns)
                )
            )
        )

    def _class(self, node: ast.ClassDef) -> bool:
        if (
            not self.builtins_original
            or node.decorator_list
            or (
                node.bases
                and not (self.program is not None and self.program.native_tuple_base(node, self))
            )
            or node.keywords
            or node.type_params
        ):
            return False
        return all(
            isinstance(statement, ast.Pass)
            or (isinstance(statement, ast.Expr) and isinstance(statement.value, ast.Constant))
            or (
                isinstance(statement, ast.Assign)
                and len(statement.targets) == 1
                and isinstance(statement.targets[0], ast.Name)
                and statement.targets[0].id == "__slots__"
                and isinstance(statement.value, ast.Tuple)
                and not statement.value.elts
            )
            or (
                isinstance(statement, ast.FunctionDef | ast.AsyncFunctionDef)
                and self._function(statement)
            )
            for statement in node.body
        )

    def _definition_binding(self, node: ast.stmt) -> bool:
        if isinstance(node, ast.ClassDef) and self._class(node):
            identity = node if self.program is None else object()
            self.bindings[node.name] = _DefinitionValue("class", identity, owned=True)
            if self.program is not None:
                self.program.classes[identity] = node, self
            return True
        if self.program is not None and isinstance(node, ast.Import | ast.ImportFrom):
            imported = self.program.import_bindings(node, self)
            if imported is not None:
                self.bindings.update(imported)
                return True
        return False

    def bind_target(self, target: ast.expr, value: _DefinitionValue) -> bool:
        if isinstance(target, ast.Name):
            self.bindings[target.id] = value
            return True
        if (
            not isinstance(target, ast.Tuple)
            or value.kind != "tuple"
            or len(target.elts) != len(value.items)
        ):
            return False
        return all(
            self.bind_target(item, element)
            for item, element in zip(target.elts, value.items, strict=True)
        )

    def observe(self, node: ast.stmt) -> None:
        if not self.builtins_original:
            return
        if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant):
            return
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef) and self._function(node):
            self.bindings[node.name] = (
                _DefinitionValue("function", node, owned=True)
                if self.program is None
                else self.program.define(node, self)
            )
            return
        if self._definition_binding(node):
            return
        if isinstance(node, ast.Assign):
            value = self.value(node.value)
            if value is not None:
                trial = self.fork()
                if all(trial.bind_target(target, value) for target in node.targets):
                    self.bindings.update(trial.bindings)
                    return
        if (
            isinstance(node, ast.AnnAssign)
            and isinstance(node.target, ast.Name)
            and node.value is not None
            and (self.function_scope or self._annotation(node.annotation))
        ):
            value = self.value(node.value)
            if value is not None:
                self.bindings[node.target.id] = value
                return
        # Unknown eager evaluation may mutate aliases or install finalizers/callbacks. Never
        # carry a definition fact across it, including work hidden in an assignment.
        self.bindings.clear()
        self.builtins_original = False


class _SourceDefinitionProof:
    """A bounded original-source call proof, never a Python source evaluator.

    Only already-proved lexical functions, native definition data and their metadata are
    callable inputs. Missing imported bodies, cycles, decorators, dynamic receivers and
    every unsupported eager statement stop the proof. Function bodies returned as values
    are deferred; their defaults and annotations still pass the original definition check.
    """

    def __init__(
        self,
        sources: Mapping[str, ast.Module],
        bootstrap: _NativeBootstrapEvidence | _CachedBootstrapImport | None = None,
    ) -> None:
        self.sources = dict(sources)
        self.bootstrap = (
            bootstrap
            if isinstance(bootstrap, _CachedBootstrapImport)
            else None
            if bootstrap is None
            else _CachedBootstrapImport(bootstrap)
        )
        self.module_scopes: dict[str, _DefinitionFacts] = {}
        self.labels: dict[str, str] = {}
        self.modules: dict[str, _ImportFootprint | None] = {}
        self.loading: set[str] = set()
        self.functions: dict[
            object, tuple[ast.FunctionDef | ast.AsyncFunctionDef, _DefinitionFacts, str]
        ] = {}
        self.calling: set[object] = set()
        self.dictionaries: dict[object, _LocalDictionary] = {}
        self.classes: dict[object, tuple[ast.ClassDef, _DefinitionFacts]] = {}
        self.native_methods: dict[object, tuple[_DefinitionValue, str]] = {}
        self.function_fields: dict[tuple[object, str], _DefinitionValue] = {}
        self.cell_targets: dict[object, tuple[_DefinitionFacts, str]] = {}
        self.cells: dict[tuple[_DefinitionFacts, str], _DefinitionValue] = {}
        self.lexical_code: dict[ast.Module, dict[tuple[str, int], tuple[CodeType, ...]]] = {}
        self.generators: dict[object, _DefinitionGenerator] = {}
        self.writes: set[tuple[object, str]] = set()
        self.state_writes: set[object] = set()
        self.reasons: list[tuple[str, int, str]] = []
        for label in self.sources:
            name = label.removeprefix("src/").removeprefix("stdlib/").removesuffix(".py")
            name = name.removesuffix("/__init__").replace("/", ".")
            if name in self.labels:
                self.labels[name] = ""
            else:
                self.labels[name] = label

    def failure(self, label: str, node: ast.AST, detail: str) -> None:
        self.reasons.append((label, getattr(node, "lineno", 0), detail))

    def define(
        self, node: ast.FunctionDef | ast.AsyncFunctionDef, facts: _DefinitionFacts
    ) -> _DefinitionValue:
        # Each actual definition evaluation allocates a distinct function. Sharing the AST
        # does not make two factory results aliases or give them the same closure state.
        identity = object()
        self.functions[identity] = node, facts, facts.initialization_owner
        return _DefinitionValue("function", identity, owned=True)

    def deferred_annotations(self) -> bool:
        # Target-version semantics only, backed by the qualified native context. A later
        # __annotations__/annotate/decorator read remains UNKNOWN until separately proved.
        # Default/MODEL scans keep the conservative original annotation oracles.
        return self.bootstrap is not None and self.bootstrap.cached_path()

    def native_name(self, name: str, facts: _DefinitionFacts) -> _DefinitionValue | None:
        if not facts.module_names[name] and name not in facts.bindings:
            if name in {
                "int",
                "str",
                "bytes",
                "bool",
                "object",
                "type",
                "tuple",
                "list",
                "dict",
                "RuntimeError",
                "TypeError",
                "ValueError",
            }:
                return _DefinitionValue("native_kind", name, owned=True)
            if name in {"vars", "len", "any", "all", "zip", "range"}:
                return _DefinitionValue("native_operator", name, owned=True)
        if name == "__name__" and not facts.module_names[name]:
            module = next((key for key, label in self.labels.items() if label == facts.label), None)
            return None if module is None else _DefinitionValue("str", module)
        return None

    def native_attribute(self, owner: _DefinitionValue, field: str) -> _DefinitionValue | None:
        if owner.kind == "native_kind" and owner.identity == "tuple" and field == "__new__":
            return _DefinitionValue("native_operator", "tuple_new", owned=True)
        if owner.kind in {"module_dictionary", "class_dictionary", "local_dictionary"}:
            return self.mapping_attribute(owner, field)
        if owner.kind == "class":
            return self.class_attribute(owner, field)
        if owner.kind == "function":
            return (
                _DefinitionValue("native_kind", "function", owned=True)
                if field == "__class__"
                else self.native_function_field(owner, field)
            )
        if owner.kind == "cell" and field == "cell_contents":
            target = self.cell_targets.get(owner.identity)
            return None if target is None else target[0].bindings.get(target[1])
        return self.module_attribute(owner, field)

    def mapping_attribute(self, owner: _DefinitionValue, field: str) -> _DefinitionValue | None:
        if field not in {"get", "items"}:
            return None
        identity = object()
        self.native_methods[identity] = owner, field
        return _DefinitionValue("native_method", identity, owner.owned)

    def class_attribute(self, owner: _DefinitionValue, field: str) -> _DefinitionValue | None:
        if field == "__dict__":
            return _DefinitionValue("class_dictionary", owner.identity, owned=True)
        if field != "__mro__" or owner.identity not in self.classes:
            return None
        node, _defining = self.classes[owner.identity]
        # The only admitted non-object base is the original native tuple GenericAlias.
        # Represent its actual MRO; a one-element placeholder would underapproximate it.
        bases = ("tuple", "object") if node.bases else ("object",)
        return _DefinitionValue(
            "tuple",
            (owner.identity, field),
            owned=True,
            items=(owner, *(_DefinitionValue("native_kind", name, owned=True) for name in bases)),
        )

    @staticmethod
    def module_attribute(owner: _DefinitionValue, field: str) -> _DefinitionValue | None:
        if owner.kind == "source_module" and field == "__dict__":
            return _DefinitionValue("module_dictionary", owner.identity, owned=True)
        if owner.kind == "native_system":
            if field == "modules":
                return _DefinitionValue("module_registry", owner.identity, owned=True)
            if field == "_getframe":
                return _DefinitionValue("native_builtin", owner.identity, owned=True)
        if owner.kind == "native_builtin":
            if field == "__self__":
                return _DefinitionValue("native_system", owner.identity)
            if field == "__name__":
                return _DefinitionValue("str", "_getframe", owned=True)
        return None

    def native_alternative(
        self, node: ast.BoolOp, facts: _DefinitionFacts
    ) -> _DefinitionValue | None:
        # Prove BOTH possible evaluations; never skip an unknown callback based on an
        # approximate metadata tuple's length/truthiness. Only native None/tuple is supported.
        if not isinstance(node.op, ast.Or):
            return None
        values = [facts.value(value) for value in node.values]
        if any(
            value is None or value.kind not in {"NoneType", "tuple", "local_dictionary"}
            for value in values
        ):
            return None
        known = [value for value in values if value is not None]
        if all(value.kind == "NoneType" for value in known[:-1]):
            return known[-1] if known else None
        if any(value.kind == "local_dictionary" for value in known):
            return None
        items = tuple(item for value in known for item in value.items)
        return _DefinitionValue(
            "tuple", node, any(value.owned for value in values if value is not None), items
        )

    def generator(self, node: ast.GeneratorExp, facts: _DefinitionFacts) -> _DefinitionValue | None:
        if not node.generators or any(part.is_async or part.ifs for part in node.generators):
            return None
        first = facts.value(node.generators[0].iter)
        if first is None or first.kind not in {"tuple", "metadata_sequence"}:
            return None
        identity = object()
        self.generators[identity] = _DefinitionGenerator(node, facts, first)
        return _DefinitionValue("definition_generator", identity, first.owned)

    def native_tuple(self, value: _DefinitionValue) -> _DefinitionValue | None:
        if value.kind in {"tuple", "metadata_sequence"}:
            return _DefinitionValue("tuple", value.identity, value.owned, value.items)
        record = (
            self.generators.get(value.identity) if value.kind == "definition_generator" else None
        )
        if record is None:
            return None
        if record.consumed:
            return _DefinitionValue("tuple", object())
        values = self.generator_values(record.node, record.lexical.fork(), 0, record.first)
        if values is None:
            return None
        record.consumed = True
        return _DefinitionValue("tuple", object(), any(item.owned for item in values), values)

    def generator_values(
        self, node: ast.GeneratorExp, facts: _DefinitionFacts, index: int, values: _DefinitionValue
    ) -> tuple[_DefinitionValue, ...] | None:
        if values.kind not in {"tuple", "metadata_sequence"}:
            return None
        result: list[_DefinitionValue] = []
        clause = node.generators[index]
        for value in values.items:
            current = facts.fork()
            if not current.bind_target(clause.target, value):
                return None
            if index + 1 < len(node.generators):
                following = current.value(node.generators[index + 1].iter)
                nested = (
                    None
                    if following is None
                    else self.generator_values(node, current, index + 1, following)
                )
                if nested is None:
                    return None
                result.extend(nested)
            else:
                element = current.value(node.elt)
                if element is None:
                    return None
                result.append(element)
        return tuple(result)

    def native_call(
        self, function: _DefinitionValue, arguments: tuple[_DefinitionValue, ...]
    ) -> _DefinitionValue | None:
        if function.kind == "native_kind" and function.identity == "tuple" and len(arguments) == 1:
            return self.native_tuple(arguments[0])
        if function.kind == "native_kind" and function.identity == "type" and len(arguments) == 1:
            return self.native_value_type(arguments[0])
        if (
            function.kind == "native_operator"
            and function.identity == "vars"
            and len(arguments) == 1
        ):
            return self.native_vars(arguments[0])
        if (
            function.kind == "native_operator"
            and function.identity == "len"
            and len(arguments) == 1
            and arguments[0].kind == "tuple"
        ):
            return _DefinitionValue("int", len(arguments[0].items), arguments[0].owned)
        return None

    @staticmethod
    def native_value_type(value: _DefinitionValue) -> _DefinitionValue | None:
        # Exact one-argument original type reads Py_TYPE; no user __class__ lookup.
        # Only modeled native kinds receive an identity fact. Opaque values stay TOP.
        kinds = {
            "function": "function",
            "class": "type",
            "native_kind": "type",
            "source_module": "module",
            "native_system": "module",
            "native_builtin": "builtin_function_or_method",
            "native_method": "builtin_function_or_method",
            "local_dictionary": "dict",
            "module_dictionary": "dict",
            "class_dictionary": "mappingproxy",
            "empty_local_list": "list",
            "tuple": "tuple",
            "str": "str",
            "int": "int",
            "bool": "bool",
            "float": "float",
            "complex": "complex",
            "bytes": "bytes",
            "NoneType": "NoneType",
            "native_string_reference": "str",
            "cell": "cell",
        }
        kind = kinds.get(value.kind)
        return None if kind is None else _DefinitionValue("native_kind", kind, value.owned)

    def function_code(
        self, node: ast.FunctionDef | ast.AsyncFunctionDef, tree: ast.Module
    ) -> CodeType | None:
        # Compile only: lexical cells come from the actual target compiler, never a caller
        # frame/stack or executing/importing the source. Code consts are exact native data.
        if tree not in self.lexical_code:
            try:
                root = compile(tree, "<HYG source lexical scope>", "exec", dont_inherit=True)
            except (SyntaxError, TypeError, ValueError):
                self.lexical_code[tree] = {}
            else:
                pending = [root]
                index: dict[tuple[str, int], tuple[CodeType, ...]] = {}
                while pending:
                    code = pending.pop()
                    key = code.co_name, code.co_firstlineno
                    index[key] = (*index.get(key, ()), code)
                    pending.extend(value for value in code.co_consts if type(value) is CodeType)
                self.lexical_code[tree] = index
        found = self.lexical_code[tree].get((node.name, node.lineno), ())
        return found[0] if len(found) == 1 else None

    def native_function_field(self, owner: _DefinitionValue, field: str) -> _DefinitionValue | None:
        record = self.functions.get(owner.identity)
        if record is None or field not in {
            "__code__",
            "__globals__",
            "__closure__",
            "__defaults__",
            "__kwdefaults__",
        }:
            return None
        key = owner.identity, field
        if key in self.function_fields:
            return self.function_fields[key]
        function, defining, _allocation_owner = record
        value: _DefinitionValue | None = None
        if field == "__code__":
            value = _DefinitionValue("metadata", key, owned=True)
        elif field == "__globals__":
            value = _DefinitionValue("module_dictionary", defining.module_scope, owned=True)
        elif field == "__closure__":
            code = self.function_code(function, defining.tree)
            if code is not None:
                captured: list[_DefinitionValue] = []
                for name in code.co_freevars:
                    cell_key = defining, name
                    if cell_key not in self.cells:
                        cell = _DefinitionValue("cell", object(), owned=True)
                        self.cells[cell_key] = cell
                        self.cell_targets[cell.identity] = cell_key
                    captured.append(self.cells[cell_key])
                value = (
                    _DefinitionValue("tuple", key, owned=True, items=tuple(captured))
                    if captured
                    else _DefinitionValue("NoneType", None, owned=True)
                )
        else:
            defaults = (
                function.args.defaults if field == "__defaults__" else function.args.kw_defaults
            )
            if not any(default is not None for default in defaults):
                value = _DefinitionValue("NoneType", None, owned=True)
        if value is not None:
            self.function_fields[key] = value
        return value

    def native_tuple_base(self, node: ast.ClassDef, facts: _DefinitionFacts) -> bool:
        if len(node.bases) != 1 or facts.module_names["tuple"] or "tuple" in facts.bindings:
            return False
        base = node.bases[0]
        if not (
            isinstance(base, ast.Subscript)
            and isinstance(base.value, ast.Name)
            and base.value.id == "tuple"
        ):
            return False
        arguments = base.slice.elts if isinstance(base.slice, ast.Tuple) else [base.slice]
        return all(facts.value(argument) is not None for argument in arguments)

    def native_vars(self, value: _DefinitionValue) -> _DefinitionValue | None:
        if value.kind == "class" and value.identity in self.classes:
            return _DefinitionValue("class_dictionary", value.identity, owned=True)
        if value.kind == "source_module":
            return _DefinitionValue("module_dictionary", value.identity, owned=True)
        return None

    def native_item(
        self, owner: _DefinitionValue, index: ast.expr, facts: _DefinitionFacts
    ) -> _DefinitionValue | None:
        key = facts.value(index)
        if (
            owner.kind != "module_registry"
            or key is None
            or key.kind != "str"
            or type(key.identity) is not str
        ):
            return None
        label = self.labels.get(key.identity)
        scope = None if label is None else self.module_scopes.get(label)
        if scope is None or not scope.builtins_original:
            return None
        return _DefinitionValue("source_module", scope.module_scope, owned=True)

    def native_method(
        self, function: _DefinitionValue, arguments: tuple[_DefinitionValue, ...]
    ) -> _DefinitionValue | None:
        record = self.native_methods.get(function.identity)
        if record is None:
            return None
        owner, method = record
        if method == "items" and not arguments:
            return self.mapping_items(owner)
        if method == "get" and len(arguments) in {1, 2}:
            return self.mapping_get(owner, arguments)
        return None

    def mapping_items(self, owner: _DefinitionValue) -> _DefinitionValue | None:
        if owner.kind == "local_dictionary":
            region = self.dictionaries.get(owner.identity)
            if region is None:
                return None
            pairs = tuple(
                _DefinitionValue(
                    "tuple",
                    object(),
                    value.owned,
                    (_DefinitionValue(key[0], key[1]), value),
                )
                for key, value in region.values.items()
            )
            return _DefinitionValue("tuple", object(), any(pair.owned for pair in pairs), pairs)
        if owner.kind not in {"class_dictionary", "module_dictionary"}:
            return None
        pair = _DefinitionValue(
            "tuple",
            object(),
            owned=True,
            items=(
                _DefinitionValue("native_string_reference", object(), owned=True),
                _DefinitionValue("metadata_reference", object(), owned=True),
            ),
        )
        # Exact native dict/mappingproxy iteration; a placeholder never permits user
        # indexing/callbacks. Every consumed unknown value remains unavailable.
        return _DefinitionValue("metadata_sequence", owner.identity, owned=True, items=(pair,))

    def mapping_get(
        self, owner: _DefinitionValue, arguments: tuple[_DefinitionValue, ...]
    ) -> _DefinitionValue | None:
        key = self.scalar_key(arguments[0])
        if key is None:
            return None
        if owner.kind == "module_dictionary" and key[0] == "str":
            scope = next(
                (scope for scope in self.module_scopes.values() if scope is owner.identity), None
            )
            name = key[1]
            # Unknown compiler/loader slots are not finalizer-safe DATA. A native dict
            # lookup is pure; adopting an unknown result is a separate obligation.
            return None if scope is None or type(name) is not str else scope.bindings.get(name)
        if owner.kind == "local_dictionary":
            region = self.dictionaries.get(owner.identity)
            if region is not None:
                fallback = (
                    arguments[1] if len(arguments) == 2 else _DefinitionValue("NoneType", None)
                )
                return region.values.get(key, fallback)
        return None

    def dictionary(self, node: ast.Dict, facts: _DefinitionFacts) -> _DefinitionValue | None:
        values: dict[tuple[str, object], _DefinitionValue] = {}
        for key_node, value_node in zip(node.keys, node.values, strict=True):
            if not isinstance(key_node, ast.Constant):
                return None
            key = self.scalar_key(facts.value(key_node))
            value = facts.value(value_node)
            if key is None or value is None or not self.native_data(value):
                return None
            values[key] = value
        identity = object()
        self.dictionaries[identity] = _LocalDictionary(
            facts.initialization_owner, values, facts.function_scope
        )
        return _DefinitionValue("local_dictionary", identity)

    @staticmethod
    def scalar_key(value: _DefinitionValue | None) -> tuple[str, object] | None:
        if value is None or value.kind not in {"str", "int", "bytes", "NoneType"}:
            return None
        return value.kind, value.identity

    def native_data(self, value: _DefinitionValue) -> bool:
        if value.kind == "tuple":
            return all(self.native_data(item) for item in value.items)
        return value.kind in {"str", "int", "bool", "bytes", "NoneType", "float", "complex"}

    def initialization_write(self, node: ast.Assign, facts: _DefinitionFacts) -> bool:
        """A fresh provider-owned scalar table cannot mutate an importer or its builtins.

        This is an integrity footprint ONLY. It never grants declaration purity and never
        suppresses the original provider's HYG-2 mutable-state finding. Shared/imported
        receivers, unknown values, callbacks and possible finalizers remain unavailable.
        """
        if not facts.builtins_original or not facts.initializing or len(node.targets) != 1:
            return False
        target = node.targets[0]
        if not isinstance(target, ast.Subscript):
            return False
        receiver, key, value = (
            facts.value(target.value),
            self.scalar_key(facts.value(target.slice)),
            facts.value(node.value),
        )
        region = None if receiver is None else self.dictionaries.get(receiver.identity)
        if (
            receiver is None
            or receiver.kind != "local_dictionary"
            or region is None
            or region.owner != facts.initialization_owner
            or key is None
            or value is None
            or not self.native_data(value)
        ):
            return False
        region.values[key] = value
        self.writes.add((receiver.identity, "item"))
        self.state_writes.add(receiver.identity)
        facts.own_state = True
        return True

    def package_prefix(self, name: str) -> bool:
        # Python reaches every original parent package initializer before the child.
        # A missing/ambiguous package input is UNKNOWN, never an implicit pure namespace.
        parts = name.split(".")
        for index in range(1, len(parts)):
            parent = ".".join(parts[:index])
            label = self.labels.get(parent)
            if not label or not label.endswith("/__init__.py") or self.module(parent) is None:
                return False
        return True

    def root_prefix(self, label: str) -> bool:
        names = [name for name, source in self.labels.items() if source == label]
        return len(names) == 1 and self.package_prefix(names[0])

    def module(self, name: str) -> _ImportFootprint | None:
        label = self.labels.get(name)
        if not label or label in self.loading or not self.package_prefix(name):
            return None
        if label in self.modules:
            return self.modules[label]
        self.loading.add(label)
        facts = _DefinitionFacts(self.sources[label], self, label, initializing=True)
        self.modules[label] = None
        prior_writes = self.writes.copy()
        prior_state = self.state_writes.copy()
        try:
            for statement in facts.tree.body:
                if not self.advance(statement, facts):
                    self.failure(
                        label, statement, "unknown imported initializer write/callback footprint"
                    )
                    return None
            summary = _ImportFootprint(
                facts,
                frozenset(self.writes - prior_writes),
                facts.own_state or bool(self.state_writes - prior_state),
            )
            self.modules[label] = summary
            return summary
        finally:
            self.loading.remove(label)

    def import_bindings(
        self, node: ast.Import | ast.ImportFrom, caller: _DefinitionFacts
    ) -> dict[str, _DefinitionValue] | None:
        if isinstance(node, ast.Import):
            return None if self.bootstrap is None else self.bootstrap.admit(node, caller)
        if not node.module or node.level:
            return None
        summary = self.module(node.module)
        if summary is None or summary.facts.label == caller.initialization_owner:
            return None
        result: dict[str, _DefinitionValue] = {}
        for alias in node.names:
            value = summary.facts.bindings.get(alias.name)
            if alias.name == "*" or value is None:
                return None
            result[alias.asname or alias.name] = value
        return result

    def advance(self, node: ast.stmt, facts: _DefinitionFacts) -> bool:
        if isinstance(node, ast.Pass):
            return True
        if isinstance(node, ast.Assign) and self.initialization_write(node, facts):
            return True
        if facts.accepts(node):
            return True
        facts.observe(node)
        return facts.builtins_original

    def call(self, node: ast.Call, facts: _DefinitionFacts) -> _DefinitionValue | None:
        if node.keywords or any(isinstance(arg, ast.Starred) for arg in node.args):
            return None
        function = facts.value(node.func)
        values = [facts.value(arg) for arg in node.args]
        if function is not None and all(value is not None for value in values):
            native_arguments = tuple(value for value in values if value is not None)
            if function.kind == "native_method":
                return self.native_method(function, native_arguments)
            native = self.native_call(function, native_arguments)
            if native is not None:
                return native
        if (
            function is None
            or function.kind != "function"
            or any(value is None for value in values)
            or function.identity not in self.functions
            or not isinstance(self.functions[function.identity][0], ast.FunctionDef)
        ):
            return None
        arguments = tuple(value for value in values if value is not None)
        return self.invoke(function.identity, arguments, facts)

    def invocation(
        self, identity: object, arguments: tuple[_DefinitionValue, ...], caller: _DefinitionFacts
    ) -> _DefinitionFacts | None:
        record = self.functions.get(identity)
        if record is None:
            return None
        function, definition, _owner = record
        args = function.args
        positional = [*args.posonlyargs, *args.args]
        if (
            not definition.builtins_original
            or args.vararg is not None
            or args.kwarg is not None
            or args.kwonlyargs
            or len(arguments) > len(positional)
            or len(arguments) < len(positional) - len(args.defaults)
        ):
            return None
        current = definition.fork()
        current.initializing = caller.initializing
        current.initialization_owner = caller.initialization_owner
        current.function_scope = True
        for name in _locally_bound(function):
            current.bindings.pop(name, None)
        missing = len(positional) - len(arguments)
        defaults = [definition.value(node) for node in args.defaults[-missing:]] if missing else []
        if any(value is None for value in defaults):
            return None
        values = (*arguments, *(value for value in defaults if value is not None))
        current.bindings.update(
            (argument.arg, value) for argument, value in zip(positional, values, strict=True)
        )
        return current

    def invoke(
        self,
        identity: object,
        arguments: tuple[_DefinitionValue, ...],
        caller: _DefinitionFacts,
    ) -> _DefinitionValue | None:
        function = self.functions[identity][0]
        if identity in self.calling:
            self.failure(caller.label, function, "recursive eager call")
            return None
        current = self.invocation(identity, arguments, caller)
        if current is None:
            return None
        self.calling.add(identity)
        try:
            return self.body(function.body, current)
        finally:
            self.calling.remove(identity)

    def body(self, statements: list[ast.stmt], facts: _DefinitionFacts) -> _DefinitionValue | None:
        for node in statements:
            if isinstance(node, ast.Return):
                return (
                    _DefinitionValue("NoneType", None)
                    if node.value is None
                    else facts.value(node.value)
                )
            if isinstance(node, ast.Assign) and self.own_write(node, facts):
                continue
            if not self.advance(node, facts):
                self.failure(facts.label, node, "unproved eager function-body effect")
                return None
        return _DefinitionValue("NoneType", None)

    def metadata_write(
        self, target: ast.Subscript, expression: ast.expr, facts: _DefinitionFacts
    ) -> bool:
        receiver, key, value = (
            facts.value(target.value),
            self.scalar_key(facts.value(target.slice)),
            facts.value(expression),
        )
        region = None if receiver is None else self.dictionaries.get(receiver.identity)
        if (
            receiver is None
            or receiver.kind != "local_dictionary"
            or region is None
            or not region.definition_scope
            or region.owner != facts.initialization_owner
            or key is None
            or value is None
            or not value.owned
            or not self.definition_data(value, set())
        ):
            return False
        region.values[key] = value
        self.writes.add((receiver.identity, "metadata"))
        return True

    def definition_data(self, value: _DefinitionValue, seen: set[object]) -> bool:
        if value.kind == "tuple":
            return all(self.definition_data(item, seen) for item in value.items)
        if value.kind == "local_dictionary":
            if value.identity in seen:
                return True
            seen.add(value.identity)
            region = self.dictionaries.get(value.identity)
            return region is not None and all(
                self.definition_data(item, seen) for item in region.values.values()
            )
        return self.native_data(value) or value.kind in {
            "function",
            "class",
            "metadata",
            "native_kind",
            "native_operator",
            "native_system",
            "source_module",
            "native_builtin",
            "module_dictionary",
            "class_dictionary",
            "module_registry",
            "cell",
            "empty_local_list",
            "metadata_reference",
            "native_string_reference",
        }

    def own_write(self, node: ast.Assign, facts: _DefinitionFacts) -> bool:
        """Only fresh native function display metadata; no arbitrary descriptor dispatch.

        Definition-state maps, class setters, slots caches and imported metaclasses remain
        unproved in this first slice. They must never be approved by a matching Fn7 row.
        """
        if len(node.targets) == 1 and isinstance(node.targets[0], ast.Subscript):
            return self.metadata_write(node.targets[0], node.value, facts)
        if len(node.targets) != 1 or not isinstance(node.targets[0], ast.Attribute):
            return False
        target = node.targets[0]
        receiver, value = facts.value(target.value), facts.value(node.value)
        record = None if receiver is None else self.functions.get(receiver.identity)
        allowed = (
            receiver is not None
            and receiver.kind == "function"
            and receiver.owned
            and record is not None
            and record[1].label == facts.label
            and record[2] == facts.initialization_owner
            and target.attr in {"__name__", "__qualname__"}
            and value is not None
            and value.kind == "str"
        )
        if allowed and receiver is not None:
            self.writes.add((receiver.identity, target.attr))
        return allowed


def definition_source_reasons(
    tree: ast.Module, label: str, sources: Mapping[str, ast.Module]
) -> tuple[tuple[str, int, str], ...]:
    """Explain unavailable original import/effect proof; no runtime imports or acceptance."""
    program = _SourceDefinitionProof(sources)
    actual = sources.get(label)
    if actual is None or ast.dump(actual) != ast.dump(tree):
        return ((label, 0, "source-map root does not match actual scanned AST"),)
    facts = _DefinitionFacts(tree, program, label)
    if not program.root_prefix(label):
        facts.builtins_original = False
        program.reasons.append((label, 0, "unproved original parent package initializer"))
    for node in tree.body:
        if not program.advance(node, facts):
            program.failure(label, node, "unproved original eager prefix")
    return tuple(program.reasons)


def _statement_findings(
    statements: list[ast.stmt], resolver: Resolver, label: str, facts: _DefinitionFacts
) -> list[Violation]:
    findings: list[Violation] = []
    for node in statements:
        if facts.accepts(node):
            continue
        if isinstance(node, ast.Expr):
            if not isinstance(node.value, ast.Constant):
                findings.append(Violation(label, node.lineno, "HYG-1", "statement runs at import"))
        elif isinstance(node, _WORK_STATEMENTS):
            findings.append(
                Violation(label, node.lineno, "HYG-1", f"{type(node).__name__} at module level")
            )
        elif isinstance(node, ast.If):
            if not _is_main_guard(node.test):
                findings += _statement_findings(node.body, resolver, label, facts.blocked())
                findings += _statement_findings(node.orelse, resolver, label, facts.blocked())
        elif isinstance(node, ast.Try | ast.TryStar):
            for block in (node.body, node.orelse, node.finalbody, *(h.body for h in node.handlers)):
                findings += _statement_findings(block, resolver, label, facts.blocked())
        facts.observe(node)
    return findings


def scan_import_time_state(
    tree: ast.Module,
    label: str,
    *,
    sources: Mapping[str, ast.Module] | None = None,
    bootstrap: _NativeBootstrapEvidence | _CachedBootstrapImport | None = None,
) -> list[Violation]:
    """Flag import-time work; optional actual AST inputs prove only reached definition effects."""
    resolver = Resolver(tree)
    actual = None if sources is None else sources.get(label)
    matched = actual is not None and ast.dump(actual) == ast.dump(tree)
    program = (
        _SourceDefinitionProof(sources, bootstrap) if sources is not None and matched else None
    )
    facts = _DefinitionFacts(tree, program, label)
    if program is not None and not program.root_prefix(label):
        facts.builtins_original = False
    findings = _statement_findings(tree.body, resolver, label, facts)
    containers = _module_containers(tree.body, resolver)
    mutated = _mutated_names(tree, set(containers))
    for name, node in containers.items():
        value = node.value if isinstance(node, ast.Assign | ast.AnnAssign) else None
        if _is_empty_or_constructed(value, resolver):
            findings.append(Violation(label, node.lineno, "HYG-2", f"mutable global {name}"))
        elif name in mutated:
            findings.append(
                Violation(label, mutated[name], "HYG-2", f"module-level {name} is mutated")
            )
    findings.extend(
        Violation(label, node.lineno, "HYG-3", f"global {', '.join(node.names)}")
        for node in ast.walk(tree)
        if isinstance(node, ast.Global)
    )
    return sorted(findings)


def scan_suppressions(source: str, label: str) -> list[Violation]:
    """Flag ``# noqa`` comments that silence a code rule (HYG-4)."""
    findings: list[Violation] = []
    for token in tokenize.generate_tokens(io.StringIO(source).readline):
        if token.type != tokenize.COMMENT:
            continue
        match = _NOQA.search(token.string)
        if match is None:
            continue
        codes = match["codes"]
        if codes is None:
            findings.append(Violation(label, token.start[0], "HYG-4", "blanket noqa"))
            continue
        findings.extend(
            Violation(label, token.start[0], "HYG-4", f"noqa {code}")
            for code in _CODE_SEPARATOR.split(codes.strip())
            if PROTECTED_CODES.match(code.upper())
        )
    return sorted(findings)


# Fixed source-ANALYZER only. Product/gate flags remain unchanged. The original-native
# environment axiom applies at this fresh child entry, never to a post-site caller.
_NATIVE_DEFINITION_ANALYZER = r"""import sys, builtins

assert sys.version_info[:3] == (3, 14, 8) and sys.implementation.name == "cpython"
native_type = ().__class__.__class__
native_dict = {}.__class__
module_kind = native_type(sys)
assert native_type(module_kind) is native_type and module_kind.__mro__ == (module_kind, object)
assert module_kind.__flags__ & (1 << 8) and not module_kind.__flags__ & (1 << 9)
module_storage = module_kind.__dict__["__dict__"]
sys_home = module_storage.__get__(sys, module_kind)
builtins_home = module_storage.__get__(builtins, module_kind)
assert native_type(sys_home) is native_dict and native_type(builtins_home) is native_dict
cache = sys_home["modules"]
assert native_type(cache) is native_dict
boot = cache["_frozen_importlib"]
assert native_type(boot) is module_kind
boot_home = module_storage.__get__(boot, module_kind)
spec_kind = boot_home["ModuleSpec"]
loader = boot_home["BuiltinImporter"]
assert native_type(spec_kind) is native_type and spec_kind.__mro__ == (spec_kind, object)
assert all(
    base.__dict__.get("__getattribute__", object.__getattribute__) is object.__getattribute__
    and "__getattr__" not in base.__dict__
    and "_initializing" not in base.__dict__
    for base in spec_kind.__mro__
)
spec = sys_home["__spec__"]
assert native_type(spec) is spec_kind
spec_home = object.__getattribute__(spec, "__dict__")
assert native_type(spec_home) is native_dict
importer = builtins_home["__import__"]
assert native_type(importer) is native_type([].append)
assert importer.__self__ is builtins and importer.__name__ == "__import__"
initial_present = "_initializing" in spec_home
initial = spec_home.get("_initializing", False)
assert native_type(initial) is bool and initial is False
initial_importing_builtins = globals()["__builtins__"]
assert initial_importing_builtins is builtins or initial_importing_builtins is builtins_home
assert cache["sys"] is sys and cache["builtins"] is builtins and cache["_frozen_importlib"] is boot
assert sys_home["__loader__"] is spec_home["loader"] is loader
assert spec_home["name"] == "sys" and spec_home["origin"] == "built-in"
assert sys.flags.isolated == 1 and sys.flags.ignore_environment == 1
argv = tuple(sys.orig_argv)
assert len(argv) == 9 and argv[1:7] == ("-I", "-S", "-B", "-X", "utf8", "-c")
xoptions = sys_home["_xoptions"]
assert native_type(xoptions) is native_dict and all(native_type(k) is str for k in xoptions)
assert "importtime" not in xoptions
assert sys.flags.no_site == 1 and sys.flags.dont_write_bytecode == 1
assert xoptions.get("utf8") is True
assert all(
    native_type(k) is str
    for raw in (sys_home, builtins_home, cache, boot_home, spec_home)
    for k in raw
)
gil = sys_home["_is_gil_enabled"]
assert (
    native_type(gil) is native_type(importer)
    and gil.__name__ == "_is_gil_enabled"
    and gil.__self__ is sys
)
gil_state = gil()
assert gil_state is True and sys_home["abiflags"] == ""
frame = sys_home["_getframe"]
assert native_type(frame) is native_type(importer)
assert frame.__self__ is sys and frame.__name__ == "_getframe"
before = (
    module_kind,
    sys_home,
    builtins_home,
    cache,
    boot,
    boot_home,
    spec_kind,
    loader,
    spec,
    spec_home,
    importer,
    initial_present,
    initial,
    initial_importing_builtins,
    tuple(xoptions),
    frame,
)
# Native metadata capture above precedes non-bootstrap standard-library provisioning.
import json, platform

assert all(
    native_type(k) is str
    for raw in (sys_home, builtins_home, cache, boot_home, spec_home)
    for k in raw
)

sys.path.insert(0, sys.argv[1])
from tests.architecture.rules.hygiene import _run_native_definition_worker

assert platform.machine() == "x86_64"
after = (
    native_type(sys),
    module_storage.__get__(sys, module_kind),
    module_storage.__get__(builtins, module_kind),
    sys_home["modules"],
    cache["_frozen_importlib"],
    module_storage.__get__(boot, module_kind),
    boot_home["ModuleSpec"],
    boot_home["BuiltinImporter"],
    sys_home["__spec__"],
    object.__getattribute__(spec, "__dict__"),
    builtins_home["__import__"],
    "_initializing" in spec_home,
    spec_home.get("_initializing", False),
    globals()["__builtins__"],
    tuple(sys_home["_xoptions"]),
    sys_home["_getframe"],
)
assert (
    all(a is b for a, b in zip(before[:14], after[:14], strict=True))
    and before[14] == after[14]
    and before[15] is after[15]
)
assert (
    cache["sys"] is sys
    and cache["builtins"] is builtins
    and sys_home["__loader__"] is spec_home["loader"] is loader
)
assert spec_home["name"] == "sys" and spec_home["origin"] == "built-in"
assert sys_home["_is_gil_enabled"] is gil and gil() is gil_state and sys_home["abiflags"] == ""
assert all(
    base.__dict__.get("__getattribute__", object.__getattribute__) is object.__getattribute__
    and "__getattr__" not in base.__dict__
    and "_initializing" not in base.__dict__
    for base in spec_kind.__mro__
)
assert all(
    native_type(k) is str
    for raw in (sys_home, builtins_home, cache, boot_home, spec_home)
    for k in raw
)
facts = {
    "no_site": sys.flags.no_site,
    "dont_write_bytecode": sys.flags.dont_write_bytecode,
    "gil_enabled": gil_state,
    "regular_abi_empty": True,
    "native_gil_query_kind_name_self_and_identity": True,
    "all_selected_native_dictionary_keys_str_before_after": True,
    "observations_before_json_platform_imports": True,
    "isolated": sys.flags.isolated,
    "ignore_environment": sys.flags.ignore_environment,
    "fixed_argv_prefix": list(argv[1:3]),
    "fixed_argv_length": len(argv),
    "xoption_keys": sorted(xoptions),
    "importtime_present": False,
    "native_module_kind_mro_immutable": True,
    "native_import_kind_name_self": True,
    "native_cache_original_sys_builtins_frozen": True,
    "importing_builtins_original": True,
    "native_original_module_spec_class_mro": True,
    "spec_original_object_getattribute_no_getattr_initializing_descriptor": True,
    "initializing_present": initial_present,
    "initializing_value": initial,
    "spec_name": "sys",
    "spec_origin": "built-in",
    "original_builtin_importer_spec_loader_join": True,
    "all_metadata_pointer_joins_before_after_exact": True,
}
result = _run_native_definition_worker(
    sys.argv[1], json.load(sys.stdin), sys, builtins, before, after, facts
)
# Actual live native joins AFTER analysis; never reuse the earlier after tuple as proof.
after = (
    native_type(sys),
    module_storage.__get__(sys, module_kind),
    module_storage.__get__(builtins, module_kind),
    sys_home["modules"],
    cache["_frozen_importlib"],
    module_storage.__get__(boot, module_kind),
    boot_home["ModuleSpec"],
    boot_home["BuiltinImporter"],
    sys_home["__spec__"],
    object.__getattribute__(spec, "__dict__"),
    builtins_home["__import__"],
    "_initializing" in spec_home,
    spec_home.get("_initializing", False),
    globals()["__builtins__"],
    tuple(sys_home["_xoptions"]),
    sys_home["_getframe"],
)
assert (
    all(a is b for a, b in zip(before[:14], after[:14], strict=True))
    and before[14] == after[14]
    and before[15] is after[15]
)
assert (
    cache["sys"] is sys
    and cache["builtins"] is builtins
    and sys_home["__loader__"] is spec_home["loader"] is loader
)
assert spec_home["name"] == "sys" and spec_home["origin"] == "built-in"
assert sys_home["_is_gil_enabled"] is gil and gil() is gil_state and sys_home["abiflags"] == ""
assert all(
    base.__dict__.get("__getattribute__", object.__getattribute__) is object.__getattribute__
    and "__getattr__" not in base.__dict__
    and "_initializing" not in base.__dict__
    for base in spec_kind.__mro__
)
assert all(
    native_type(k) is str
    for raw in (sys_home, builtins_home, cache, boot_home, spec_home)
    for k in raw
)
print(json.dumps(result, sort_keys=True))
"""


def native_definition_analysis(root: Path, paths: list[Path]) -> list[Violation]:
    """Run the same mandatory HYG rule in its fixed isolated source-only environment."""
    labels = [path.relative_to(root).as_posix() for path in paths]
    if not labels:
        raise RuntimeError("HYG mandatory public source inventory is empty")
    public = [_native_public_path(root, label, "src") for label in labels]
    checker_names = (
        "tests/architecture/rules/hygiene.py",
        "tests/architecture/rules/sources.py",
        "tests/fixtures/architecture/cpython3148_definition_effect_inputs.json",
        "tests/fixtures/architecture/CPYTHON-3.14-LICENSE.txt",
    )
    inputs = {path.relative_to(root).as_posix(): path for path in public}
    inputs.update((name, root / name) for name in checker_names)
    before = {name: hashlib.sha256(path.read_bytes()).hexdigest() for name, path in inputs.items()}
    process = subprocess.run(
        [
            sys.executable,
            "-I",
            "-S",
            "-B",
            "-X",
            "utf8",
            "-c",
            _NATIVE_DEFINITION_ANALYZER,
            str(root),
        ],
        input=json.dumps({"subjects": labels, "expected_inputs": before}),
        text=True,
        encoding="utf-8",
        capture_output=True,
        check=True,
    )
    if process.stderr:
        raise RuntimeError("HYG native analysis emitted unexpected diagnostics")
    result = json.loads(process.stdout)
    if (
        type(result) is not dict
        or result.get("schema") != "HYG-NATIVE-DEFINITION-RESULT-1"
        or result.get("source_count") != len(labels)
        or result.get("same_entry_and_inputs") is not True
        or result.get("input_identity") != before
        or any(
            hashlib.sha256(path.read_bytes()).hexdigest() != before[name]
            for name, path in inputs.items()
        )
    ):
        raise RuntimeError("HYG native analysis did not qualify the exact source inputs")
    return [_native_violation(row) for row in result["findings"]]


def _native_violation(row: object) -> Violation:
    if (
        type(row) is not dict
        or set(row) != {"path", "line", "rule", "detail"}
        or any(type(row[name]) is not str for name in ("path", "rule", "detail"))
        or type(row["line"]) is not int
        or row["line"] < 0
        or row["rule"] not in {"HYG-1", "HYG-2", "HYG-3"}
    ):
        raise RuntimeError("HYG native analysis returned an invalid finding")
    return Violation(row["path"], row["line"], row["rule"], row["detail"])


def _native_public_path(root: Path, label: object, prefix: str) -> Path:
    # Validate the NAME before any path IO; subjects remain public Python source only.
    if (
        type(label) is not str
        or "\\" in label
        or not label.startswith(prefix + "/")
        or not label.endswith(".py")
        or any(part in {"", ".", ".."} for part in label.split("/"))
    ):
        raise RuntimeError("HYG native analysis received a non-public source name")
    path = root / label
    if not path.resolve().is_relative_to(root / prefix):
        raise RuntimeError("HYG native analysis source escaped its public root")
    return path


def _native_input_sources(
    root: Path,
) -> tuple[dict[str, ast.Module], dict[str, str], dict[Path, bytes]]:
    fixture = root / "tests/fixtures/architecture/cpython3148_definition_effect_inputs.json"
    license_path = root / "tests/fixtures/architecture/CPYTHON-3.14-LICENSE.txt"
    fixture_bytes, license_bytes = fixture.read_bytes(), license_path.read_bytes()
    payload = json.loads(fixture_bytes)
    if payload.get("schema") != "HYG-DEFINITION-EFFECT-INPUTS-1" or payload.get("target") != {
        "implementation": "cpython",
        "python": [3, 14, 8],
        "abi": "regular",
        "gil_enabled": True,
    }:
        raise RuntimeError("HYG native input schema/target is unavailable")
    if hashlib.sha256(license_bytes).hexdigest() != payload["upstream"]["license_sha256"]:
        raise RuntimeError("HYG native source license identity changed")
    held = {fixture: fixture_bytes, license_path: license_bytes}
    native_sources = _native_c_inputs(payload["native_sources"])
    sources: dict[str, ast.Module] = {}
    # Fixed target stdlib, never a caller-supplied cache/product/home path.
    if sys.base_prefix != "/usr/local":
        raise RuntimeError("HYG native target stdlib location is unavailable")
    stdlib = Path("/usr/local/lib/python3.14")
    for record in payload["stdlib_sources"]:
        relative = record["stdlib_relative_path"]
        path = _native_public_path(stdlib.parent, "python3.14/" + relative, "python3.14")
        actual = path.read_bytes()
        if (
            actual.decode("utf-8") != record["text"]
            or hashlib.sha256(actual).hexdigest() != record["sha256"]
        ):
            raise RuntimeError("HYG native target stdlib differs from proof source input")
        held[path] = actual
        sources["stdlib/" + relative] = ast.parse(actual, filename="stdlib/" + relative)
    return sources, native_sources, held


def _native_c_inputs(records: object) -> dict[str, str]:
    if type(records) is not list:
        raise RuntimeError("HYG native C proof inputs are unavailable")
    sources: dict[str, str] = {}
    for record in records:
        if (
            type(record) is not dict
            or type(record.get("path")) is not str
            or type(record.get("text")) is not str
            or type(record.get("sha256")) is not str
            or record["path"] in sources
            or hashlib.sha256(record["text"].encode("utf-8")).hexdigest() != record["sha256"]
        ):
            raise RuntimeError("HYG native C proof input identity is invalid")
        sources[record["path"]] = record["text"]
    return sources


def _run_native_definition_worker(
    root_name: str,
    payload: object,
    system: object,
    builtins: object,
    before: tuple[object, ...],
    after: tuple[object, ...],
    observations: dict[str, object],
) -> dict[str, object]:
    """Called only by the fixed fresh-child entry after actual native joins."""
    root = Path(root_name).resolve()
    if type(payload) is not dict or set(payload) != {"subjects", "expected_inputs"}:
        raise RuntimeError("HYG native input envelope is invalid")
    labels, expected = payload["subjects"], payload["expected_inputs"]
    if type(expected) is not dict or any(
        type(name) is not str or type(value) is not str for name, value in expected.items()
    ):
        raise RuntimeError("HYG native input manifest is invalid")
    if type(labels) is not list or any(type(label) is not str for label in labels):
        raise RuntimeError("HYG native subject inventory is invalid")
    if len(set(labels)) != len(labels):
        raise RuntimeError("HYG native subject inventory contains duplicate names")
    sources, native_sources, held = _native_input_sources(root)
    for name in ("tests/architecture/rules/hygiene.py", "tests/architecture/rules/sources.py"):
        path = root / name
        held[path] = path.read_bytes()
    for label in labels:
        path = _native_public_path(root, label, "src")
        raw = path.read_bytes()
        held[path] = raw
        sources[label] = ast.parse(raw, filename=label)
    actual = {
        path.relative_to(root).as_posix(): hashlib.sha256(raw).hexdigest()
        for path, raw in held.items()
        if path.is_relative_to(root)
    }
    if actual != expected:
        raise RuntimeError("HYG actual root inputs differ from the parent's frozen manifest")
    origin = _NativeAnalysisOrigin(system, builtins, before, after)
    evidence = _NativeBootstrapEvidence(
        sys.implementation.name,
        (sys.version_info.major, sys.version_info.minor, sys.version_info.micro),
        observations,
        native_sources,
        origin,
    )
    contract = _CachedBootstrapImport(evidence)
    if not contract.cached_path():
        raise RuntimeError("HYG native cached-import effect contract is unavailable")
    findings = [
        {"path": item.path, "line": item.line, "rule": item.rule, "detail": item.detail}
        for label in labels
        for item in scan_import_time_state(
            sources[label], label, sources=sources, bootstrap=contract
        )
    ]
    if not origin.unchanged() or any(path.read_bytes() != raw for path, raw in held.items()):
        raise RuntimeError("HYG native analysis entry/source inputs changed")
    return {
        "schema": "HYG-NATIVE-DEFINITION-RESULT-1",
        "source_count": len(labels),
        "same_entry_and_inputs": True,
        "input_identity": actual,
        "findings": findings,
    }
