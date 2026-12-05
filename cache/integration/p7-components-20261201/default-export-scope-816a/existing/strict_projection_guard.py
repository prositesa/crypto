"""Bounded AST check for recursive dumps re-entering four strict Python models.

No product imports/execution. This is a local construction-error check, not a
typechecker: dynamic factories, interprocedural flow and arbitrary mutation are
outside its claim. JSON transport is deliberately outside this Python-only rule.
"""

from __future__ import annotations

import ast
from collections.abc import Iterable
from dataclasses import dataclass, field

MODELS = {
    "trader_domain.venue_models.AlgoRequest": frozenset({"key", "dispatch_key"}),
    "trader_domain.venue_models.OrderRequest": frozenset({"key", "dispatch_key"}),
    "trader_domain.venue_models.VenuePosition": frozenset({"key"}),
    "trader_domain.venue_profile.VenueProfile": frozenset({"key"}),
}
NATIVE = {
    "key": "trader_domain.venues.InstrumentKey",
    "dispatch_key": "trader_domain.exec_ids.DispatchKey",
}


def _lines(node: ast.AST) -> frozenset[int]:
    return frozenset(range(node.lineno, (node.end_lineno or node.lineno) + 1))


def _shape(node: ast.AST) -> str:
    return ast.dump(node, include_attributes=False)


@dataclass(frozen=True)
class Finding:
    path: str
    line: int
    model: str
    missing_fields: tuple[str, ...]
    causal_lines: tuple[int, ...]

    def __str__(self) -> str:
        return (
            f"{self.path}:{self.line}: strict Python {self.model}: recursive "
            f"model_dump loses native {', '.join(self.missing_fields)}"
        )


@dataclass(frozen=True)
class _Map:
    # Each pair names a potentially dumped field and its original receiver AST.
    taint: frozenset[tuple[str, str]] = frozenset()
    lines: frozenset[int] = frozenset()

    def join(self, other: _Map) -> _Map:
        return _Map(self.taint | other.taint, self.lines | other.lines)


@dataclass
class _State:
    paths: dict[str, str] = field(default_factory=dict)
    maps: dict[str, _Map] = field(default_factory=dict)
    refs: dict[str, ast.expr] = field(default_factory=dict)
    types: dict[str, frozenset[str]] = field(default_factory=dict)
    definitions: dict[str, frozenset[int]] = field(default_factory=dict)

    def copy(self) -> _State:
        return _State(
            self.paths.copy(),
            self.maps.copy(),
            self.refs.copy(),
            self.types.copy(),
            self.definitions.copy(),
        )

    def bind(self, name: str) -> None:
        for table in (self.paths, self.maps, self.refs, self.types, self.definitions):
            table.pop(name, None)

    def replace(self, old: _Map, new: _Map) -> None:
        for name, value in list(self.maps.items()):
            if value is old:
                self.maps[name] = new


def _path(node: ast.AST, state: _State) -> str | None:
    if isinstance(node, ast.Name):
        return state.paths.get(node.id)
    if isinstance(node, ast.Attribute) and (parent := _path(node.value, state)):
        return f"{parent}.{node.attr}"
    return None


def _dependencies(node: ast.AST, state: _State) -> frozenset[int]:
    return frozenset(
        line
        for name in ast.walk(node)
        if isinstance(name, ast.Name)
        for line in state.definitions.get(name.id, ())
    )


def _types(node: ast.AST | None, state: _State) -> frozenset[str]:
    if node is None:
        return frozenset()
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        try:
            return _types(ast.parse(node.value, mode="eval").body, state)
        except SyntaxError:
            return frozenset()
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
        return _types(node.left, state) | _types(node.right, state)
    path = _path(node, state)
    return frozenset({path}) if path in MODELS or path in NATIVE.values() else frozenset()


def _restored(
    value: ast.expr, key: str, origin: str, state: _State, seen: frozenset[str] = frozenset()
) -> bool:
    if isinstance(value, ast.Name):
        if NATIVE[key] in state.types.get(value.id, ()):
            return True
        if value.id not in seen and value.id in state.refs:
            return _restored(state.refs[value.id], key, origin, state, seen | {value.id})
    if isinstance(value, ast.Attribute) and value.attr == key:
        if _shape(value.value) == origin:
            return True
        if isinstance(value.value, ast.Name):
            return any(key in MODELS.get(t, ()) for t in state.types.get(value.value.id, ()))
    return isinstance(value, ast.Call) and _path(value.func, state) == NATIVE[key]


def _put(mapping: _Map, key: str, value: ast.expr, state: _State, lines: frozenset[int]) -> _Map:
    taint = frozenset(
        (k, origin)
        for k, origin in mapping.taint
        if k != key or (not _restored(value, k, origin, state) and _untyped(value, state))
    )
    return _Map(taint, mapping.lines | lines)


def _untyped(value: ast.expr, state: _State, seen: frozenset[str] = frozenset()) -> bool:
    """Unknown explicit replacements leave this bounded check, not a new origin rule."""
    if isinstance(value, ast.Name) and value.id in state.refs and value.id not in seen:
        return _untyped(state.refs[value.id], state, seen | {value.id})
    if isinstance(value, (ast.Constant, ast.Dict, ast.List, ast.Tuple, ast.Set)):
        return True
    if isinstance(value, ast.Subscript):
        value = value.value
    return (
        isinstance(value, ast.Call)
        and isinstance(value.func, ast.Attribute)
        and value.func.attr == "model_dump"
    )


def _mapping(node: ast.expr, state: _State) -> _Map:
    if isinstance(node, ast.Name):
        return state.maps.get(node.id, _Map())
    if isinstance(node, ast.Call):
        if isinstance(node.func, ast.Attribute) and node.func.attr == "model_dump":
            origin = _shape(node.func.value)
            return _Map(
                frozenset((key, origin) for key in NATIVE),
                _lines(node) | _dependencies(node.func.value, state),
            )
        # dict(existing_mapping) carries a dump; dict(model) is shallow and clean.
        if isinstance(node.func, ast.Name) and node.func.id == "dict" and node.args:
            result = _mapping(node.args[0], state)
            for keyword in node.keywords:
                if keyword.arg is not None:
                    result = _put(result, keyword.arg, keyword.value, state, _lines(keyword.value))
            return result
    if isinstance(node, ast.Dict) or (
        isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr)
    ):
        return _overlay(_Map(), node, state)
    return _Map()


def _overlay(result: _Map, node: ast.expr, state: _State) -> _Map:
    if isinstance(node, ast.Dict):
        for key, value in zip(node.keys, node.values, strict=True):
            if key is None:
                result = _overlay(result, value, state)
            elif isinstance(key, ast.Constant) and isinstance(key.value, str):
                result = _put(result, key.value, value, state, _lines(value))
        return result
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
        return _overlay(_overlay(result, node.left, state), node.right, state)
    return result.join(_mapping(node, state))


class _Check:
    def __init__(self, path: str, changed: frozenset[int] | None) -> None:
        self.path, self.changed = path, changed
        self.findings: list[Finding] = []

    def inspect(self, node: ast.AST, state: _State) -> None:
        for call in ast.walk(node):
            if not isinstance(call, ast.Call):
                continue
            model = _path(call.func, state)
            value: ast.expr | None = None
            if isinstance(call.func, ast.Attribute) and call.func.attr == "model_validate":
                model = _path(call.func.value, state)
                receiver = call.func.value
                if (
                    isinstance(receiver, ast.Call)
                    and isinstance(receiver.func, ast.Name)
                    and receiver.func.id == "type"
                    and len(receiver.args) == 1
                    and isinstance(receiver.args[0], ast.Name)
                ):
                    candidates = state.types.get(receiver.args[0].id, frozenset()) & MODELS.keys()
                    model = next(iter(candidates)) if len(candidates) == 1 else None
                # These models default to strict; an explicit strict=False opts out of this rule.
                if any(
                    k.arg == "strict"
                    and isinstance(k.value, ast.Constant)
                    and k.value.value is False
                    for k in call.keywords
                ):
                    continue
                value = (
                    call.args[0]
                    if call.args
                    else next((k.value for k in call.keywords if k.arg == "obj"), None)
                )
            elif model in MODELS:
                value = ast.Dict(
                    keys=[None for k in call.keywords if k.arg is None],
                    values=[k.value for k in call.keywords if k.arg is None],
                )
            if model not in MODELS or value is None:
                continue
            mapping = _mapping(value, state)
            if _path(call.func, state) in MODELS:
                for keyword in call.keywords:
                    if keyword.arg is not None:
                        mapping = _put(
                            mapping, keyword.arg, keyword.value, state, _lines(keyword.value)
                        )
            missing = tuple(sorted({k for k, _ in mapping.taint if k in MODELS[model]}))
            causal = mapping.lines | _lines(call) | _dependencies(call.func, state)
            if missing and (self.changed is None or self.changed & causal):
                self.findings.append(
                    Finding(self.path, call.lineno, model, missing, tuple(sorted(causal)))
                )

    def assign(
        self,
        target: ast.expr,
        value: ast.expr,
        state: _State,
        node: ast.AST,
        prepared: tuple[_Map, _State] | None = None,
    ) -> None:
        source = state if prepared is None else prepared[1]
        mapping = _mapping(value, source) if prepared is None else prepared[0]
        path = _path(value, source)
        if isinstance(target, ast.Name):
            dependencies = _dependencies(value, source)
            # Preserve local alias identity so restoration through either name is effective.
            if mapping.taint:
                if prepared is None:
                    mapping = _Map(mapping.taint, mapping.lines | _lines(node))
                if isinstance(value, ast.Name) and value.id in state.maps:
                    state.replace(state.maps[value.id], mapping)
            state.bind(target.id)
            state.maps[target.id] = mapping
            if path:
                state.paths[target.id] = path
            state.refs[target.id] = value
            state.definitions[target.id] = _lines(node) | dependencies
            if isinstance(value, ast.Call) and (types := _types(value.func, source)):
                state.types[target.id] = types
        elif (
            isinstance(target, ast.Subscript)
            and isinstance(target.value, ast.Name)
            and isinstance(target.slice, ast.Constant)
            and isinstance(target.slice.value, str)
        ):
            old = state.maps.get(target.value.id)
            if old is not None:
                state.replace(old, _put(old, target.slice.value, value, source, _lines(node)))

    def scope(
        self, node: ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef, state: _State
    ) -> None:
        child = state.copy()
        child.bind(node.name)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            args = node.args.posonlyargs + node.args.args + node.args.kwonlyargs
            for arg in args + [a for a in (node.args.vararg, node.args.kwarg) if a]:
                child.bind(arg.arg)
                child.types[arg.arg] = _types(arg.annotation, state)
                annotation_lines = (
                    _dependencies(arg.annotation, state) if arg.annotation else frozenset()
                )
                child.definitions[arg.arg] = _lines(arg) | annotation_lines
        self.block(node.body, child)
        state.bind(node.name)

    @staticmethod
    def imports(node: ast.Import | ast.ImportFrom, state: _State) -> None:
        for alias in node.names:
            if isinstance(node, ast.ImportFrom):
                name = alias.asname or alias.name
                path = f"{'.' * node.level}{node.module}.{alias.name}"
            else:
                name = alias.asname or alias.name.split(".")[0]
                path = alias.name if alias.asname else name
            state.bind(name)
            state.paths[name], state.definitions[name] = path, _lines(node)

    @staticmethod
    def update(call: ast.Call, state: _State, node: ast.stmt) -> None:
        if not (
            isinstance(call.func, ast.Attribute)
            and call.func.attr == "update"
            and isinstance(call.func.value, ast.Name)
        ):
            return
        old = state.maps.get(call.func.value.id)
        if old is None:
            return
        new = old
        for arg in call.args:
            new = _overlay(new, arg, state)
        for keyword in call.keywords:
            if keyword.arg is not None:
                new = _put(new, keyword.arg, keyword.value, state, _lines(node))
        state.replace(old, _Map(new.taint, new.lines | _lines(node)))

    def statement(self, node: ast.stmt, state: _State) -> _State:
        if isinstance(node, ast.If):
            self.inspect(node.test, state)
            return self.merge(
                self.block(node.body, state.copy()), self.block(node.orelse, state.copy())
            )
        if isinstance(node, (ast.For, ast.AsyncFor, ast.While)):
            # A loop may execute zero times; a loop-only restoration cannot clear debt.
            self.inspect(
                node.iter if isinstance(node, (ast.For, ast.AsyncFor)) else node.test, state
            )
            return self.block(node.orelse, self.merge(state, self.block(node.body, state.copy())))
        if isinstance(node, (ast.With, ast.AsyncWith)):
            for item in node.items:
                self.inspect(item.context_expr, state)
            return self.block(node.body, state)
        if isinstance(node, ast.Try):
            initial = state.copy()
            state = self.block(node.orelse, self.block(node.body, state))
            for handler in node.handlers:
                state = self.merge(state, self.block(handler.body, initial.copy()))
            return self.block(node.finalbody, state)
        self.inspect(node, state)
        if isinstance(node, ast.Assign):
            source = state.copy()
            mapping = _mapping(node.value, source)
            if mapping.taint:
                mapping = _Map(mapping.taint, mapping.lines | _lines(node))
            for target in node.targets:
                self.assign(target, node.value, state, node, prepared=(mapping, source))
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            if node.value is not None:
                self.assign(node.target, node.value, state, node)
            state.types[node.target.id] = _types(node.annotation, state)
        elif isinstance(node, ast.Expr) and isinstance(node.value, ast.Call):
            self.update(node.value, state, node)
        return state

    def block(self, nodes: list[ast.stmt], state: _State) -> _State:
        for node in nodes:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                self.scope(node, state)
            elif isinstance(node, (ast.Import, ast.ImportFrom)):
                self.imports(node, state)
            else:
                state = self.statement(node, state)
        return state

    @staticmethod
    def merge(left: _State, right: _State) -> _State:
        result = _State()
        for table in ("paths", "refs", "types"):
            a, b = getattr(left, table), getattr(right, table)
            setattr(result, table, {k: v for k, v in a.items() if k in b and v == b[k]})
        result.maps = {
            k: left.maps.get(k, _Map()).join(right.maps.get(k, _Map()))
            for k in left.maps.keys() | right.maps.keys()
        }
        result.definitions = {
            k: left.definitions.get(k, frozenset()) | right.definitions.get(k, frozenset())
            for k in left.definitions.keys() | right.definitions.keys()
        }
        return result


def check_source(text: str, path: str, changed_lines: Iterable[int] | None = None) -> list[Finding]:
    """Return findings; None checks all, empty changed_lines admits baseline debt.

    SyntaxError propagates: callers must preserve the source parse refusal. The
    caller supplies already-scanned Git additions; this API starts no subprocess.
    """
    checker = _Check(path, None if changed_lines is None else frozenset(changed_lines))
    checker.block(ast.parse(text, filename=path).body, _State())
    return sorted(set(checker.findings), key=lambda finding: (finding.line, finding.model))
