"""Narrow AST guard for direct self-derived fixture/oracle values in added test lines.

Only source is parsed: no product imports or execution. Names use lexical bindings;
independent pins come from literal assertions in the same scope or collected tests.
Dynamic aliases, dynamic factories and arbitrary helper proof are not inferred.

Scope (user decision LEGENDARY-HOME-ROUTER-20261120, removal 3): the 'unpinned subject constant'
finding covers only financial values and hard limits: a constant whose UPPER name holds a
financial/limit word of FINANCIAL_WORDS as a whole underscore-separated word (plural allowed), or
that is defined in a financial module (financial_module). Every other constant is out of scope.
Statically proved symbolic string Enum/StrEnum codes are not amounts, including their serialized
value/name. Numeric members and numeric-looking strings remain guarded. The fixture-size check
is unchanged. findings(in_scope=...) exists only for the selfcheck: it
replays the pin machinery over every constant and runs the scope mutants.
"""
import ast
import hashlib
import re
from decimal import Decimal, InvalidOperation
from pathlib import Path

PROJECT_ROOTS = {"scripts", "deploy", "trader", "trader_domain", "trader_harness", "trader_safebox"}
UPPER = re.compile(r"^[A-Z][A-Z0-9_]*$")
WRAPPERS = {"bytes", "bytearray", "range"}
CONTAINERS = {"set", "frozenset", "tuple", "list", "sorted", "dict"}
PURE_BUILTINS = CONTAINERS | {"len", "bytes", "bytearray"}
SCOPES = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)
# pathlib constructors are pure: equal literal str segments give equal values on one platform.
PATH_TYPES = {"pathlib.Path", "pathlib.PurePath", "pathlib.PurePosixPath", "pathlib.PosixPath"}
# Names a validation-only __post_init__ never uses: they assign, delete or reach around it.
POST_INIT_BANNED = {"setattr", "delattr", "vars", "exec", "eval", "globals", "locals", "object", "super", "__import__", "compile"}
# LEGENDARY-HOME-ROUTER-20261120 (3): the words and modules that put a subject constant in scope.
FINANCIAL_WORDS = (
    "LIMIT", "MAX", "MIN", "CAP", "FEE", "BPS", "SLIPPAGE", "LEVERAGE", "MARGIN", "PRICE", "QTY", "QUANTITY",
    "NOTIONAL", "SIZE", "LOSS", "DRAWDOWN", "EXPOSURE", "RISK", "STOP", "TAKE_PROFIT", "FUNDING", "EQUITY",
    "BALANCE", "CASH", "NAV",
)
FINANCIAL_MODULES = ("exec_plan", "paper_financial", "paper_cash", "virtual_account", "fees")


def _word_forms(word):
    # MAX/MIN: also MAXIMUM/MINIMUM, never MINS (minutes); every other word: its plural forms.
    if word in ("MAX", "MIN"):
        return {word, word + "IMUM"}
    forms = {word, word + "S", word + "ES"}
    if word.endswith("Y"):
        forms.add(word[:-1] + "IES")
    return forms


def financial_name(ref):
    """An UPPER component of the reference holds a financial/limit word as whole words (ADMIN is not MIN)."""
    for part in ref.split(".")[1:]:
        if not UPPER.fullmatch(part):
            continue
        tokens = part.split("_")
        for word in FINANCIAL_WORDS:
            *head, last = word.split("_")
            for i in range(len(tokens) - len(head)):
                if tokens[i:i + len(head)] == head and tokens[i + len(head)] in _word_forms(last):
                    return True
    return False


def financial_module(ref):
    """The reference is defined in a financial module: src/trader/risk/, src/trader_domain/risk*, or a
    module named (or prefixed) exec_plan, paper_financial, paper_cash, virtual_account, fees."""
    parts = ref.split(".")
    if parts[-1] in ("value", "name"):
        parts = parts[:-1]
    modules = parts[:-1]
    if modules[:2] == ["trader", "risk"]:
        return True
    if len(modules) > 1 and modules[0] == "trader_domain" and modules[1].startswith("risk"):
        return True
    return any(part == m or part.startswith(m + "_") for part in modules for m in FINANCIAL_MODULES)


def financial_scope(ref):
    return financial_name(ref) or financial_module(ref)


def every_constant(ref):
    # The scope before 2026-11-20; the selfcheck uses it to replay the pin machinery and as a mutant.
    return True



# One finite, independently reviewed input-producer proof. These are AST identities,
# not path-only waivers. Any branch/value/assertion/import-binding change loses this proof.
CONTROLFLOW_PATH = "tests/unit/brain/test_fakecli.py"
CONTROLFLOW_FUNCTIONS = {
    "_stdin_of": "6146841e97539910247278ea80c787625676927a9f6d9202ad817cfbf17c0f2b",
    "test_codex_reads_its_prompt_on_stdin_as_its_spec_says": "6434256d4ff92924cc23662c32e95bc0b4018078b5a9c8bd74319f29210b6518",
    "test_a_fake_replays_its_fixture_bytes_and_ending": "4e6f6b0d866bc779849973fe620ea7f58cb466c9bef8715d7b34e3070e5e6ef4",
}
CONTROLFLOW_COMPARE = "f67ac5238557993d57d956e328399c4beaadb03ada330909d4095708ed0357c9"
CONTROLFLOW_REFERENCE = "trader_domain.brain_specs.SPECS"

def findings(source, path, added=None, read_module=None, in_scope=financial_scope):
    tree = ast.parse(source)
    parents = {child: parent for parent in ast.walk(tree) for child in ast.iter_child_nodes(parent)}
    scope_of, outer, bindings = {}, {tree: None}, {tree: {}}
    module_cache = {}

    def bind(scope, name, kind, value, node):
        bindings[scope].setdefault(name, []).append((kind, value, node))

    def names(target):
        return [n.id for n in ast.walk(target) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)]

    def index(node, scope):
        scope_of[node] = scope
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            bind(scope, node.name, "other", None, node)
        if isinstance(node, SCOPES):
            outer[node], bindings[node] = scope, {}
            for decorator in getattr(node, "decorator_list", []):
                index(decorator, scope)
            if isinstance(node, ast.ClassDef):
                for base in node.bases:
                    index(base, scope)
            else:
                args = node.args
                for arg in [*args.posonlyargs, *args.args, *args.kwonlyargs]:
                    bind(node, arg.arg, "other", None, arg)
                for arg in (args.vararg, args.kwarg):
                    if arg is not None:
                        bind(node, arg.arg, "other", None, arg)
                for default in [*args.defaults, *args.kw_defaults]:
                    if default is not None:
                        index(default, scope)
            body = node.body if not isinstance(node, ast.Lambda) else [node.body]
            for child in body:
                index(child, node)
            return
        if isinstance(node, (ast.Assign, ast.AnnAssign, ast.NamedExpr)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            for target in targets:
                for name in names(target):
                    bind(scope, name, "value", node.value, node)
        elif isinstance(node, (ast.AugAssign, ast.For, ast.AsyncFor)):
            for name in names(node.target):
                bind(scope, name, "other", None, node)
        elif isinstance(node, ast.Import):
            for item in node.names:
                name = item.asname or item.name.split(".")[0]
                ref = item.name if item.asname else item.name.split(".")[0]
                bind(scope, name, "import", ref, node)
        elif isinstance(node, ast.ImportFrom):
            for item in node.names:
                ref = f"{node.module}.{item.name}" if node.module and not node.level else None
                bind(scope, item.asname or item.name, "import" if ref else "other", ref, node)
        for child in ast.iter_child_nodes(node):
            index(child, scope)

    index(tree, tree)

    def binding(name, scope):
        while scope is not None:
            if name in bindings[scope]:
                rows = bindings[scope][name]
                return rows[0] if len(rows) == 1 else ("other", None, rows[0][2])
            scope = outer[scope]
        return None

    def reference(node, seen=frozenset()):
        if isinstance(node, ast.Attribute):
            prefix = reference(node.value, seen)
            return f"{prefix}.{node.attr}" if prefix else None
        if not isinstance(node, ast.Name):
            return None
        row = binding(node.id, scope_of.get(node, tree))
        if row is None:
            return None
        kind, value, assigned = row
        if kind == "import":
            return value
        if kind == "value" and value is not None and assigned not in seen:
            # An assignment is not available before it executes in this scope.
            if assigned.lineno > node.lineno and scope_of.get(assigned) is scope_of.get(node):
                return None
            return reference(value, seen | {assigned})
        return None

    def parsed_module(module):
        if module not in module_cache:
            text = read_module(module) if read_module else None
            module_cache[module] = ast.parse(text) if text else None
        return module_cache[module]

    def declaration(ref):
        if not ref or "." not in ref:
            return None
        module, name = ref.rsplit(".", 1)
        parsed = parsed_module(module)
        if parsed is None:
            return None
        return next((node for node in parsed.body if isinstance(node, ast.ClassDef) and node.name == name), None)

    enum_cache = {}
    enum_shape_cache = {}
    enum_pending = set()
    enum_owner_stack = []

    def enum_values(owner, seen=frozenset(), *, type_only=False):
        # Only a plain, immutable Enum declaration and literal/imported-enum values
        # are evidence; no module or product code is imported or executed.
        if owner in seen:
            return None
        if owner in enum_cache:
            return enum_cache[owner]
        if type_only and owner in enum_shape_cache:
            # This is a completed nominal/literal type shape, not an owner
            # safety or member-eligibility certificate.
            return enum_shape_cache[owner]
        if owner in enum_pending:
            return None
        cls = declaration(owner)
        if (cls is None or cls.decorator_list or cls.keywords or cls.type_params
                or len(cls.bases) != 1):
            return None
        module = parsed_module(owner.rsplit(".", 1)[0])
        if (sum(isinstance(entry, ast.ClassDef) and entry.name == cls.name for entry in module.body) != 1
                or sole_binding(module, cls.name) is not cls):
            return None
        # A lexical class declaration is not a nominal binding certificate
        # after executed namespace reflection. Reuse the original execution
        # and lexical escape grammar without requiring member-owner safety.
        deferred_fields = [(definition, field, expression) for definition in ast.walk(module)
                           for field, expression in source_type_thunk_fields(definition)]
        deferred_nodes = {node for _, _, expression in deferred_fields for node in ast.walk(expression)}
        executed = tuple(node for node in source_executed(module) if node not in deferred_nodes)
        reflection = {"exec", "eval", "globals", "locals", "vars", "__import__"}
        reflective_names = set(reflection)
        builtin_namespaces = set()
        for entry in executed:
            if isinstance(entry, ast.ImportFrom) and entry.module == "builtins" and not entry.level:
                reflective_names.update(item.asname or item.name for item in entry.names if item.name in reflection)
            elif isinstance(entry, ast.Import):
                builtin_namespaces.update(item.asname or item.name for item in entry.names if item.name == "builtins")
        if builtin_namespaces:
            # Retain finite lexical namespace dependencies through Name aliases
            # and projections; a bare namespace use is not itself reflection.
            builtin_namespaces |= source_local_escapes(module, builtin_namespaces)
        for entry in executed:
            if isinstance(entry, (ast.Assign, ast.AnnAssign)) and entry.value is not None:
                if any(isinstance(value, ast.Attribute) and value.attr in reflection
                       and builtin_namespaces and source_expression_escapes(module, builtin_namespaces, value.value)
                       for value in ast.walk(entry.value)):
                    reflective_names.update(bound_names(entry))
        reflective_names |= source_local_escapes(module, reflective_names)
        def nominal_reflection(entry):
            if isinstance(entry, ast.ImportFrom) and any(item.name == "*" for item in entry.names):
                return True
            if isinstance(entry, ast.Name) and entry.id == "__builtins__":
                return True
            if isinstance(entry, ast.Attribute) and entry.attr in {"__globals__", "__builtins__"}:
                return True
            if isinstance(entry, ast.Call):
                parts = [entry.func, *entry.args, *(value.value for value in entry.keywords)]
                return any(isinstance(value, ast.Name) and value.id in reflective_names
                           or isinstance(value, ast.Attribute) and value.attr in reflection
                           and builtin_namespaces and source_expression_escapes(module, builtin_namespaces, value.value)
                           for part in parts for value in ast.walk(part))
            return False

        for entry in executed:
            if nominal_reflection(entry):
                return None
        carrier_roots = {}

        def index_carriers(node, root=None):
            if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef, ast.TypeAlias)):
                name = node.name.id if isinstance(node, ast.TypeAlias) else node.name
                root = name if root is None else root
                carrier_roots[node] = root
            for child in ast.iter_child_nodes(node):
                index_carriers(child, root)

        index_carriers(module)
        effects = {}
        for definition, field, expression in deferred_fields:
            if any(nominal_reflection(node) for node in source_executed(expression)):
                effects.setdefault(field, set()).add(carrier_roots[definition])
        effect_roots = set().union(*effects.values()) if effects else set()
        evaluators = {"evaluate_bound": "__bound__", "evaluate_constraints": "__constraints__",
                      "evaluate_default": "__default__", "evaluate_value": "__value__"}
        evaluation_names = set()
        for entry in executed:
            if isinstance(entry, (ast.Assign, ast.AnnAssign)) and entry.value is not None:
                if any(isinstance(value, ast.Attribute) and value.attr in evaluators
                       and evaluators[value.attr] in effects
                       and source_expression_escapes(module, effects[evaluators[value.attr]], value.value)
                       for value in ast.walk(entry.value)):
                    evaluation_names.update(bound_names(entry))
        for entry in executed:
            if isinstance(entry, ast.Attribute) and entry.attr in effects:
                if source_expression_escapes(module, effects[entry.attr], entry.value):
                    return None
            if isinstance(entry, ast.Call) and evaluation_names:
                if source_expression_escapes(module, evaluation_names, entry.func):
                    return None
            if isinstance(entry, ast.Call) and effect_roots:
                # Calling a generic class/function does not evaluate its type
                # metadata. An escaped argument may be evaluated by the callee.
                parts = [*entry.args, *(value.value for value in entry.keywords)]
                if any(source_expression_escapes(module, effect_roots, part) for part in parts):
                    return None
                for part in [entry.func, *parts]:
                    for value in ast.walk(part):
                        if (isinstance(value, ast.Attribute) and value.attr in evaluators
                                and evaluators[value.attr] in effects
                                and source_expression_escapes(module, effects[evaluators[value.attr]], value.value)):
                            return None
        imports = {}
        assigned = set()
        for entry in module.body:
            if isinstance(entry, ast.ImportFrom) and entry.module and not entry.level:
                for item in entry.names:
                    name = item.asname or item.name
                    imports.setdefault(name, []).append(entry.module + "." + item.name)
            elif isinstance(entry, ast.Import):
                for item in entry.names:
                    name = item.asname or item.name.split(".")[0]
                    imports.setdefault(name, []).append(item.name if item.asname else name)
            elif isinstance(entry, (ast.Assign, ast.AnnAssign, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                targets = entry.targets if isinstance(entry, ast.Assign) else [entry.target] if isinstance(entry, ast.AnnAssign) else []
                assigned.update(name for target in targets for name in names(target))
                if isinstance(entry, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    assigned.add(entry.name)

        def imported_ref(node):
            parts = []
            while isinstance(node, ast.Attribute):
                parts.append(node.attr)
                node = node.value
            if not isinstance(node, ast.Name) or node.id in assigned:
                return None
            targets = imports.get(node.id, [])
            if len(targets) != 1:
                return None
            for entry in ast.walk(module):
                if isinstance(entry, ast.Name) and entry.id == node.id and isinstance(entry.ctx, (ast.Store, ast.Del)):
                    return None
                if isinstance(entry, (ast.Assign, ast.AnnAssign, ast.AugAssign, ast.NamedExpr)):
                    targets_written = entry.targets if isinstance(entry, ast.Assign) else [entry.target]
                    if any(ast.unparse(target).startswith(node.id + ".") for target in targets_written):
                        return None
                if isinstance(entry, (ast.Import, ast.ImportFrom)) and entry not in module.body:
                    if any((item.asname or item.name.split(".")[0]) == node.id for item in entry.names):
                        return None
            return ".".join([targets[0], *reversed(parts)])

        base = imported_ref(cls.bases[0])
        first = ast.unparse(cls.bases[0]).partition(".")[0]
        # Ordinary future bodies are not module execution. Keep all original
        # Enum-body restrictions; the owner binding proof below checks real
        # calls, aliases and callback escapes of reachable local mutators.
        for entry in (*source_executed(module), *ast.walk(cls)):
            if isinstance(entry, (ast.Assign, ast.AnnAssign, ast.AugAssign, ast.NamedExpr)):
                targets = entry.targets if isinstance(entry, ast.Assign) else [entry.target]
                if any(first in names(target) or cls.name in names(target) or ast.unparse(target).startswith(cls.name + ".") for target in targets):
                    return None
        if base not in {"enum.Enum", "enum.StrEnum"}:
            return None
        members = {}
        for entry in cls.body:
            if isinstance(entry, ast.Expr) and isinstance(entry.value, ast.Constant) and isinstance(entry.value.value, str):
                continue
            if isinstance(entry, ast.Assign) and len(entry.targets) == 1 and isinstance(entry.targets[0], ast.Name) and UPPER.fullmatch(entry.targets[0].id):
                value = entry.value
                if isinstance(value, ast.Constant) and type(value.value) in {str, int}:
                    members[entry.targets[0].id] = value.value
                    continue
                if isinstance(value, ast.Attribute) and value.attr == "value":
                    ref = imported_ref(value.value)
                    if ref and "." in ref:
                        other, member = ref.rsplit(".", 1)
                        values = enum_values(other, seen | {owner})
                        if values is not None and member in values:
                            members[entry.targets[0].id] = values[member]
                            continue
                return None
            # Ordinary properties do not change Enum identity/equality/value creation.
            if isinstance(entry, ast.FunctionDef) and entry.name not in {"value", "name"} and not entry.name.startswith("_") and len(entry.decorator_list) == 1 and isinstance(entry.decorator_list[0], ast.Name) and entry.decorator_list[0].id == "property":
                continue
            return None
        # A standard metadata annotation needs the structural type only.
        # Starting owner validation here would re-enter the pending dataclass
        # proof. General/member queries still require the complete owner proof.
        enum_shape_cache[owner] = members
        if type_only:
            return members
        enum_pending.add(owner)
        enum_owner_stack.append(owner)
        accepted = False
        try:
            if source_binding(module, cls.name) is not cls:
                return None
            enum_cache[owner] = members
            accepted = True
            return members
        finally:
            enum_owner_stack.pop()
            enum_pending.discard(owner)
            enum_shape_cache.pop(owner, None)
            if not accepted:
                enum_cache[owner] = None
                # No metadata success may survive a failed provisional owner.
                dataclass_cache.clear()

    def enum_ref(node):
        ref = reference(node)
        if not ref or "." not in ref:
            return None
        owner, member = ref.rsplit(".", 1)
        values = enum_values(owner)
        return ref if values is not None and member in values else None

    def symbolic_enum(node):
        """A proved plain enum member whose source value is a symbolic string, never an amount.

        An enum's module/name alone does not make its book/action/reason tag a financial value.
        The proof above rejects custom creation/equality/value behavior. Literal numeric values,
        Decimal constructors and strings that look like numbers retain ordinary pinning.
        """
        ref = enum_ref(node)
        if not ref:
            return False
        owner, member = ref.rsplit(".", 1)
        value = enum_values(owner)[member]
        if not isinstance(value, str) or not re.fullmatch(
            r"[A-Za-z][A-Za-z0-9_]*(?:[./:-][A-Za-z][A-Za-z0-9_]*)*", value
        ):
            return False
        try:
            Decimal(value)
        except InvalidOperation:
            return True
        return False

    def source_type_thunk_fields(definition: ast.AST) -> list[tuple[str, ast.AST]]:
        # Finite PEP 695/696 metadata slots, not evaluated values.
        fields = []
        if isinstance(definition, ast.TypeAlias):
            fields.append(("__value__", definition.value))
        if isinstance(definition, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef, ast.TypeAlias)):
            for parameter in definition.type_params:
                bound = getattr(parameter, "bound", None)
                default = getattr(parameter, "default_value", None)
                if bound is not None:
                    fields.append(("__constraints__" if isinstance(bound, ast.Tuple) else "__bound__", bound))
                if default is not None:
                    fields.append(("__default__", default))
        return fields

    def source_type_thunks(definition: ast.AST) -> list[ast.AST]:
        return [expression for _, expression in source_type_thunk_fields(definition)]

    def source_executed(node):
        # Definitions are not calls. Only their decorators/defaults/annotations execute
        # now; ordinary future function bodies cannot invalidate unrelated declarations.
        yield node
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            expressions = [*getattr(node, "decorator_list", []), *node.args.defaults,
                           *(value for value in node.args.kw_defaults if value is not None)]
            expressions += [arg.annotation for arg in [*node.args.posonlyargs, *node.args.args, *node.args.kwonlyargs]
                            if arg.annotation is not None]
            expressions += [node.returns] if getattr(node, "returns", None) is not None else []
            for expression in expressions:
                yield from source_executed(expression)
            return
        for child in ast.iter_child_nodes(node):
            yield from source_executed(child)

    def source_root(node):
        while isinstance(node, (ast.Attribute, ast.Subscript)):
            node = node.value
        return node.id if isinstance(node, ast.Name) else None

    def source_local_escapes(module, tracked, ignored_expressions=(), *,
                             expression_query: tuple[ast.AST, list[bool]] | None = None):
        # Finite lexical dependencies only: no function is imported or interpreted.
        # Bodies matter only when a reachable local callable is executed/escaped;
        # an uncalled future declaration does not itself invalidate the codes.
        owners, rows, locations = {module: None}, {module: {}}, {}
        captured, global_names, nonlocal_names = {}, {}, {}
        module_names = {name for name, parsed in module_cache.items() if parsed is module}

        def put(scope, name, kind, value):
            rows[scope].setdefault(name, []).append((kind, value))

        def index_source(node, scope):
            locations[node] = scope
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef)):
                if not isinstance(node, ast.Lambda):
                    put(scope, node.name, "callable", node)
                owners[node], rows[node] = scope, {}
                expressions = list(getattr(node, "decorator_list", []))
                if isinstance(node, ast.ClassDef):
                    expressions += [*node.bases, *(item.value for item in node.keywords)]
                else:
                    args = node.args
                    parameters = [*args.posonlyargs, *args.args, *args.kwonlyargs]
                    parameters += [arg for arg in (args.vararg, args.kwarg) if arg is not None]
                    for arg in parameters:
                        put(node, arg.arg, "other", None)
                    expressions += [*args.defaults, *(value for value in args.kw_defaults if value is not None)]
                    expressions += [arg.annotation for arg in parameters if arg.annotation is not None]
                    expressions += [node.returns] if getattr(node, "returns", None) is not None else []
                captured[node] = tuple(expressions)
                for expression in expressions:
                    index_source(expression, scope)
                body = node.body if isinstance(node.body, list) else [node.body]
                for statement in body:
                    index_source(statement, node)
                return
            if isinstance(node, ast.Global):
                global_names.setdefault(scope, set()).update(node.names)
            elif isinstance(node, ast.Nonlocal):
                nonlocal_names.setdefault(scope, set()).update(node.names)
            elif isinstance(node, ast.ImportFrom):
                for item in node.names:
                    ref = node.module + "." + item.name if node.module and not node.level else None
                    put(scope, item.asname or item.name, "import", ref)
            elif isinstance(node, ast.Import):
                for item in node.names:
                    put(scope, item.asname or item.name.split(".")[0], "import", item.name if item.asname else item.name.split(".")[0])
            elif not isinstance(node, ast.comprehension):
                for name in bound_names(node):
                    value = node.value if isinstance(node, (ast.Assign, ast.AnnAssign, ast.NamedExpr)) else None
                    put(scope, name, "value" if value is not None else "other", value)
            for child in ast.iter_child_nodes(node):
                index_source(child, scope)

        index_source(module, module)
        annotation_scopes = set()
        if expression_query is not None:
            # Query-only metadata domains: their names need lexical locations,
            # but their thunks are not immediate module execution.
            for definition in ast.walk(module):
                thunks = source_type_thunks(definition)
                if not thunks:
                    continue
                if isinstance(definition, ast.TypeAlias):
                    annotation_scope = definition
                    outer_scope = locations[definition]
                    put(outer_scope, definition.name.id, "callable", annotation_scope)
                else:
                    annotation_scope = definition.type_params[0]
                    outer_scope = locations[definition]
                    captured[definition] = (*captured[definition], annotation_scope)
                owners[annotation_scope], rows[annotation_scope] = outer_scope, {}
                captured[annotation_scope] = tuple(thunks)
                annotation_scopes.add(annotation_scope)
                for parameter in definition.type_params:
                    put(annotation_scope, parameter.name, "other", None)
                for expression in thunks:
                    index_source(expression, annotation_scope)

        def parent(scope):
            outer_scope = owners[scope]
            if isinstance(scope, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
                while isinstance(outer_scope, ast.ClassDef):
                    outer_scope = owners[outer_scope]
            return outer_scope

        def expression_refs(expression, seen):
            direct, dependencies = False, set()
            for value in ast.walk(expression):
                if isinstance(value, ast.Lambda):
                    dependencies.add(value)
                if isinstance(value, ast.Name) and isinstance(value.ctx, ast.Load):
                    found, callees = lookup(locations[value], value.id, seen)
                    direct |= found
                    dependencies.update(callees)
            return direct, dependencies

        def lookup(scope, name, seen=frozenset()):
            if scope is None or (scope, name) in seen:
                return False, set()
            seen = seen | {(scope, name)}
            if name in global_names.get(scope, ()) and scope is not module:
                return lookup(module, name, seen)
            if name in nonlocal_names.get(scope, ()):
                return lookup(parent(scope), name, seen)
            if scope is module and name in tracked:
                return True, set()
            bound = rows[scope].get(name)
            if bound is None:
                return lookup(parent(scope), name, seen)
            direct, dependencies = False, set()
            for kind, value in bound:
                if kind == "callable":
                    dependencies.add(value)
                elif kind == "value":
                    if isinstance(value, ast.Lambda):
                        dependencies.add(value)
                    else:
                        found, callees = expression_refs(value, seen)
                        direct |= found
                        dependencies.update(callees)
                elif kind == "import" and value:
                    direct |= value in module_names or any(value == owner + "." + item for owner in module_names for item in tracked)
            return direct, dependencies

        ignored = {value for expression in ignored_expressions for value in ast.walk(expression)}
        links, unsafe = {}, set()
        reflection = {"exec", "eval", "globals", "locals", "vars", "__import__"}
        for scope in owners:
            if scope is module:
                continue
            body = [] if scope in annotation_scopes else scope.body if isinstance(scope.body, list) else [scope.body]
            nodes = tuple(value for statement in [*captured[scope], *body] for value in source_executed(statement))
            dependencies = set()
            for value in nodes:
                if value in ignored:
                    continue
                if value is not scope and value in owners:
                    dependencies.add(value)
                if isinstance(value, ast.Name) and isinstance(value.ctx, ast.Load):
                    found, callees = lookup(locations[value], value.id)
                    if found:
                        unsafe.add(scope)
                    dependencies.update(callees)
                if isinstance(value, ast.Call) and isinstance(value.func, ast.Name) and value.func.id in reflection:
                    unsafe.add(scope)
                if isinstance(value, ast.Attribute) and value.attr in {"__globals__", "__builtins__"}:
                    unsafe.add(scope)
            links[scope] = dependencies
        # Each iteration adds an existing AST scope; cycles terminate without execution.
        for _ in range(len(owners)):
            previous = set(unsafe)
            unsafe.update(scope for scope, dependencies in links.items() if dependencies & unsafe)
            if previous == unsafe:
                break
        if expression_query is not None:
            query_expression, query_results = expression_query
            query_direct, query_dependencies = expression_refs(query_expression, frozenset())
            query_results.append(query_direct or bool(query_dependencies & unsafe))
        escaped = set()
        for name in rows[module]:
            direct, dependencies = lookup(module, name)
            if direct or dependencies & unsafe:
                escaped.add(name)
        return escaped

    def source_expression_escapes(module: ast.AST, tracked: set[str], expression: ast.AST) -> bool:
        # A typed query of the same lexical dependency grammar. The original
        # helper always returns its escaped-name set, including on this path.
        query_results: list[bool] = []
        source_local_escapes(module, tracked, expression_query=(expression, query_results))
        return query_results[0]

    dataclass_cache = {}

    def source_binding(module, name, *, class_call=None):
        # Reuse the existing single-binding proof. Attribute writes and reflective
        # mutation cannot establish an immutable source value or enum identity.
        entry = sole_binding(module, name)
        if entry is None:
            return None
        executed = tuple(source_executed(module))
        aliases = {name}
        for _ in range(len(executed)):
            before = set(aliases)
            for statement in executed:
                if isinstance(statement, (ast.Assign, ast.AnnAssign)) and statement.value is not None:
                    targets = statement.targets if isinstance(statement, ast.Assign) else [statement.target]
                    if any(isinstance(target, ast.Name) and target.id in aliases for target in targets):
                        origin = source_root(statement.value)
                        if origin is not None:
                            aliases.add(origin)
                    if any(isinstance(value, ast.Name) and value.id in aliases for value in ast.walk(statement.value)):
                        aliases.update(target.id for target in targets if isinstance(target, ast.Name))
            if aliases == before:
                break

        local_escapes = source_local_escapes(module, aliases)

        def tracked(expression):
            return any(isinstance(value, ast.Name) and value.id in aliases | local_escapes for value in ast.walk(expression))

        def identity_decorator(expression, seen=frozenset()):
            # A finite syntactic identity proof, not arbitrary callable execution.
            if not isinstance(expression, ast.Name) or expression.id in seen:
                return False
            declaration = sole_binding(module, expression.id)
            if isinstance(declaration, (ast.Assign, ast.AnnAssign)) and declaration.value is not None:
                return identity_decorator(declaration.value, seen | {expression.id})
            if not isinstance(declaration, ast.FunctionDef) or declaration.decorator_list:
                return False
            args = declaration.args
            parameters = [*args.posonlyargs, *args.args]
            if (len(parameters) != 1 or args.defaults or args.kw_defaults or args.kwonlyargs
                    or args.vararg or args.kwarg or parameters[0].annotation is not None
                    or declaration.returns is not None):
                return False
            body = declaration.body
            if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) and isinstance(body[0].value.value, str):
                body = body[1:]
            return (len(body) == 1 and isinstance(body[0], ast.Return)
                    and isinstance(body[0].value, ast.Name) and body[0].value.id == parameters[0].arg)

        def captured_values(definition):
            # Concrete defaults/namespace values are passed to implicit callbacks;
            # merely declaring an unrelated future function does not call it.
            type_values = [value for parameter in getattr(definition, "type_params", ())
                           for value in (getattr(parameter, "bound", None), getattr(parameter, "default_value", None))
                           if value is not None]
            if isinstance(definition, (ast.FunctionDef, ast.AsyncFunctionDef)):
                parameters = [*definition.args.posonlyargs, *definition.args.args, *definition.args.kwonlyargs]
                parameters += [value for value in (definition.args.vararg, definition.args.kwarg) if value is not None]
                return [*type_values, *definition.args.defaults, *(value for value in definition.args.kw_defaults if value is not None),
                        *(value.annotation for value in parameters if value.annotation is not None),
                        *([definition.returns] if definition.returns is not None else [])]
            values = list(type_values)
            for statement in definition.body:
                for value in source_executed(statement):
                    if isinstance(value, (ast.Assign, ast.AnnAssign)) and value.value is not None:
                        values.append(value.value)
                    if isinstance(value, ast.AnnAssign):
                        values.append(value.annotation)
                    if isinstance(value, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        values.extend(captured_values(value))
            return values

        def stable_reference(expression, tree=module, seen=frozenset()):
            if isinstance(expression, ast.Attribute):
                result = stable_reference(expression.value, tree, seen)
                return (result[0] + "." + expression.attr, result[1]) if result else None
            if not isinstance(expression, ast.Name) or (tree, expression.id) in seen:
                return None
            binding = sole_binding(tree, expression.id)
            seen = seen | {(tree, expression.id)}
            if isinstance(binding, ast.ImportFrom) and binding.module and not binding.level:
                item = next((value for value in binding.names if (value.asname or value.name) == expression.id), None)
                return (binding.module + "." + item.name, {expression.id}) if item else None
            if isinstance(binding, ast.Import):
                item = next((value for value in binding.names if (value.asname or value.name.split(".")[0]) == expression.id), None)
                return ((item.name if item.asname else item.name.split(".")[0]), {expression.id}) if item else None
            if isinstance(binding, (ast.Assign, ast.AnnAssign)) and binding.value is not None:
                result = stable_reference(binding.value, tree, seen)
                return (result[0], result[1] | {expression.id}) if result else None
            if isinstance(binding, ast.ClassDef):
                owner = next((name for name, parsed in module_cache.items() if parsed is tree), None)
                return (owner + "." + binding.name, {expression.id}) if owner else None
            return None

        def builtin_name(expression, allowed, tree=module):
            return (isinstance(expression, ast.Name) and expression.id in allowed
                    and sole_binding(tree, expression.id) is None
                    and not any(expression.id in bound_names(value) for value in source_executed(tree))
                    and not any(isinstance(value, (ast.Import, ast.ImportFrom))
                                and (getattr(value, "module", None) == "builtins"
                                     or any(item.name == "builtins" for item in value.names))
                                for value in source_executed(tree)))

        def closed_annotation(expression, tree=module, seen=frozenset()):
            if isinstance(expression, ast.Constant):
                return expression.value is None or expression.value is Ellipsis
            if isinstance(expression, ast.BinOp) and isinstance(expression.op, ast.BitOr):
                return closed_annotation(expression.left, tree, seen) and closed_annotation(expression.right, tree, seen)
            if isinstance(expression, ast.Subscript):
                if not builtin_name(expression.value, {"tuple", "list", "set", "frozenset", "dict", "type"}, tree):
                    return False
                values = expression.slice.elts if isinstance(expression.slice, ast.Tuple) else [expression.slice]
                return all(closed_annotation(value, tree, seen) for value in values)
            if builtin_name(expression, {"str", "bytes", "int", "float", "bool", "object"}, tree):
                return True
            reference = stable_reference(expression, tree)
            if not reference or reference[0] in seen or "." not in reference[0]:
                return False
            module_name, class_name = reference[0].rsplit(".", 1)
            values = enum_values(reference[0], type_only=True)
            if values is not None:
                return bool(values) and all(isinstance(value, str) and re.fullmatch(
                    r"[A-Za-z][A-Za-z0-9_]*(?:[./:-][A-Za-z][A-Za-z0-9_]*)*", value
                ) for value in values.values())
            other = parsed_module(module_name)
            cls = sole_binding(other, class_name) if other is not None else None
            # A bare type reference may also be a source-proved plain metadata class.
            return (isinstance(cls, ast.ClassDef) and not cls.bases and not cls.keywords
                    and all(trusted_dataclass(value, cls, other, seen | {reference[0]}) for value in cls.decorator_list)
                    and metadata_body(cls, other, seen | {reference[0]}))

        def dataclass_factory(expression, tree=module):
            call = expression if isinstance(expression, ast.Call) else None
            reference = stable_reference(call.func if call is not None else expression, tree)
            flags = {"init", "repr", "eq", "order", "unsafe_hash", "frozen", "match_args", "kw_only", "slots", "weakref_slot"}
            return bool(reference and reference[0] == "dataclasses.dataclass" and (
                call is None or not call.args and all(value.arg in flags and isinstance(value.value, ast.Constant)
                                                      and type(value.value.value) is bool for value in call.keywords)))

        def trusted_dataclass(expression, definition, tree=module, seen=frozenset()):
            cache_key = expression, definition, tree, seen
            if cache_key not in dataclass_cache:
                dataclass_cache[cache_key] = False
                dataclass_cache[cache_key] = dataclass_shape(expression, definition, tree, seen)
            return dataclass_cache[cache_key]

        def dataclass_shape(expression, definition, tree, seen):
            # The standard constructor consumes closed metadata, not Enum values.
            # Exact stable import + plain class shape is evidence; spelling alone is not.
            if not isinstance(definition, ast.ClassDef) or definition.bases or definition.keywords or definition.type_params:
                return False
            call = expression if isinstance(expression, ast.Call) else None
            function = call.func if call is not None else expression
            reference = stable_reference(function, tree)
            if not dataclass_factory(expression, tree):
                return False
            if len(definition.decorator_list) != 1:
                return False
            nodes = tuple(source_executed(tree))
            roots = set(reference[1])
            for _ in range(len(nodes)):
                previous = set(roots)
                for value in nodes:
                    if isinstance(value, (ast.Assign, ast.AnnAssign)) and value.value is not None:
                        if any(isinstance(item, ast.Name) and item.id in roots for item in ast.walk(value.value)):
                            targets = value.targets if isinstance(value, ast.Assign) else [value.target]
                            roots.update(target.id for target in targets if isinstance(target, ast.Name))
                if roots == previous:
                    break
            metadata_decorators = []
            for value in nodes:
                if not isinstance(value, ast.ClassDef):
                    continue
                for decorator in value.decorator_list:
                    if dataclass_factory(decorator, tree):
                        metadata_decorators.append(decorator)
            escapes = source_local_escapes(tree, roots, metadata_decorators)
            for value in nodes:
                if isinstance(value, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    implicit = list(value.decorator_list)
                    if isinstance(value, ast.ClassDef):
                        implicit += [*value.bases, *(item.value for item in value.keywords)]
                    for expression in implicit:
                        if any(isinstance(item, ast.Name) and item.id in roots | escapes for item in ast.walk(expression)):
                            if expression not in metadata_decorators:
                                return False
                if isinstance(value, (ast.Attribute, ast.Subscript)) and isinstance(value.ctx, (ast.Store, ast.Del)) and source_root(value) in roots:
                    return False
                if isinstance(value, ast.Call):
                    parts = [value.func, *value.args, *(item.value for item in value.keywords)]
                    if any(isinstance(item, ast.Name) and item.id in roots | escapes for part in parts for item in ast.walk(part)):
                        if not dataclass_factory(value, tree):
                            return False
            return metadata_body(definition, tree, seen)

        def metadata_body(definition, tree, seen):
            metadata_hooks = {"__annotations__", "__annotate__", "__annotate_func__"}
            for statement in definition.body:
                # Python 3.14 annotationlib/dataclasses may invoke these hooks now.
                if isinstance(statement, (ast.FunctionDef, ast.AsyncFunctionDef)) and statement.name in metadata_hooks:
                    return False
                if isinstance(statement, ast.AnnAssign) and isinstance(statement.target, ast.Name) and statement.target.id in metadata_hooks:
                    return False
                if isinstance(statement, ast.Pass):
                    continue
                if isinstance(statement, ast.Expr) and isinstance(statement.value, ast.Constant) and isinstance(statement.value.value, str):
                    continue
                if isinstance(statement, ast.AnnAssign) and isinstance(statement.target, ast.Name):
                    if not closed_annotation(statement.annotation, tree, seen):
                        return False
                    if statement.value is not None and (not isinstance(statement.value, ast.Constant)
                                                        or type(statement.value.value) not in {str, bytes, int, float, bool, type(None)}):
                        return False
                    continue
                if not isinstance(statement, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    return False
                if any(not builtin_name(value, {"property"}, tree) for value in statement.decorator_list):
                    return False
                defaults = [*statement.args.defaults, *(value for value in statement.args.kw_defaults if value is not None)]
                if any(not isinstance(value, ast.Constant) or type(value.value) not in {str, bytes, int, float, bool, type(None)} for value in defaults):
                    return False
                parameters = [*statement.args.posonlyargs, *statement.args.args, *statement.args.kwonlyargs]
                parameters += [value for value in (statement.args.vararg, statement.args.kwarg) if value is not None]
                annotations = [value.annotation for value in parameters if value.annotation is not None]
                annotations += [statement.returns] if statement.returns is not None else []
                if statement.type_params or any(not closed_annotation(value, tree, seen) for value in annotations):
                    return False
            return True

        def builtin_base(expression):
            return (isinstance(expression, ast.Name) and expression.id in {"object", "type"}
                    and not any(expression.id in bound_names(value) for value in executed)
                    and not any(isinstance(value, (ast.Import, ast.ImportFrom))
                                and (getattr(value, "module", None) == "builtins"
                                     or any(item.name == "builtins" for item in value.names))
                                for value in executed))

        def plain_constructor(call):
            if not isinstance(call, ast.Call) or not isinstance(call.func, ast.Name):
                return False
            constructor = call.func.id
            if constructor not in {"frozenset", "tuple"} or len(call.args) != 1 or call.keywords:
                return False
            if any(constructor in bound_names(value) for value in executed):
                return False

            def plain(value):
                if isinstance(value, ast.Constant):
                    return type(value.value) in {str, bytes, int, float, bool, type(None)}
                if isinstance(value, ast.Name):
                    return value.id in aliases
                if isinstance(value, ast.Attribute):
                    parts = []
                    while isinstance(value, ast.Attribute):
                        parts.append(value.attr)
                        value = value.value
                    parts.reverse()
                    return (isinstance(value, ast.Name) and value.id in aliases
                            and (len(parts) == 1 and (UPPER.fullmatch(parts[0]) or parts[0] in {"value", "name"})
                                 or len(parts) == 2 and UPPER.fullmatch(parts[0]) and parts[1] in {"value", "name"}))
                if isinstance(value, (ast.Tuple, ast.List, ast.Set)):
                    return all(plain(item) for item in value.elts)
                return plain_constructor(value) if isinstance(value, ast.Call) else False

            return plain(call.args[0])

        def trusted_metadata_call(call):
            # This exact decorator must already prove the complete plain metadata
            # class shape. No general call or namespace-import exception is granted.
            return any(isinstance(definition, ast.ClassDef) and call in definition.decorator_list
                       and trusted_dataclass(call, definition) for definition in executed)

        def method_metadata(definition, expression):
            # The innermost bare builtin receives this fresh function object,
            # not a returned Enum field. Other decorators and class hooks are
            # separate dependencies; their effects receive no descriptor proof.
            if (not isinstance(definition, (ast.FunctionDef, ast.AsyncFunctionDef))
                    or not definition.decorator_list or definition.decorator_list[-1] is not expression
                    or not builtin_name(expression, {"classmethod", "staticmethod", "property"})):
                return False
            defaults = [*definition.args.defaults,
                        *(value for value in definition.args.kw_defaults if value is not None)]
            if any(not isinstance(value, ast.Constant)
                   or type(value.value) not in {str, bytes, int, float, bool, type(None)} for value in defaults):
                return False
            parameters = [*definition.args.posonlyargs, *definition.args.args, *definition.args.kwonlyargs]
            parameters += [value for value in (definition.args.vararg, definition.args.kwarg) if value is not None]
            annotations = [value.annotation for value in parameters if value.annotation is not None]
            annotations += [definition.returns] if definition.returns is not None else []
            strings = any(isinstance(value, ast.ImportFrom) and value.module == "__future__" and not value.level
                          and any(item.name == "annotations" for item in value.names) for value in module.body)
            return not definition.type_params and (strings or all(closed_annotation(value) for value in annotations))

        for child in executed:
            if isinstance(child, ast.ImportFrom) and any(item.name == "*" for item in child.names):
                return None
            if isinstance(child, ast.Name) and child.id == "__builtins__":
                return None
            if isinstance(child, (ast.Attribute, ast.Subscript)) and isinstance(child.ctx, (ast.Store, ast.Del)):
                if source_root(child) in aliases:
                    return None
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                # Bare @decorator and class hooks execute without an ast.Call node.
                # Refuse reachable mutators, and unknown callbacks receiving tracked
                # concrete defaults/namespace values; pure identity syntax is proved.
                captures = any(tracked(value) for value in captured_values(child))
                if isinstance(child, ast.ClassDef) and child.name in local_escapes:
                    # Metadata constructors can invoke a user annotation hook even
                    # when the class has no ordinary captured field annotation.
                    captures |= any(dataclass_factory(value) for value in child.decorator_list)
                if any(tracked(value) and not trusted_dataclass(value, child)
                       or captures and not (identity_decorator(value) or trusted_dataclass(value, child)
                       or isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef))
                       and builtin_name(value, {"property"}))
                       for value in child.decorator_list):
                    return None
                if isinstance(child, ast.ClassDef):
                    hooks = [*child.bases, *(value.value for value in child.keywords)]
                    if any(tracked(value) or captures and not builtin_base(value) for value in hooks):
                        return None
            if isinstance(child, ast.Call):
                escaped = [*child.args, *(keyword.value for keyword in child.keywords), child.func]
                if (any(tracked(value) for value in escaped) and not plain_constructor(child)
                        and not trusted_metadata_call(child)):
                    return None
            if isinstance(child, ast.Call) and isinstance(child.func, ast.Name):
                if child.func.id in {"exec", "eval", "globals", "locals", "vars", "__import__"}:
                    return None
                if child.func.id in {"setattr", "delattr"} and child.args:
                    root = child.args[0]
                    while isinstance(root, ast.Attribute):
                        root = root.value
                    if isinstance(root, ast.Name) and root.id in aliases:
                        return None
        if class_call is not None:
            # Reuse the original closed identity/metadata proofs for an actual
            # class-creation expression, after all ordinary binding/star checks.
            if not isinstance(entry, ast.ClassDef):
                return None
            created = tuple(source_executed(entry))
            decorated = next((definition for definition in created
                              if isinstance(definition, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))
                              and class_call in definition.decorator_list), None)
            if decorated is not None:
                proved = (identity_decorator(class_call)
                          or isinstance(decorated, ast.ClassDef) and trusted_dataclass(class_call, decorated)
                          or method_metadata(decorated, class_call))
            elif any(isinstance(definition, ast.ClassDef)
                     and (class_call in definition.bases or any(class_call is value.value for value in definition.keywords))
                     for definition in created):
                proved = builtin_base(class_call)
            else:
                proved = (isinstance(class_call, ast.Call) and class_call in created
                          and len(class_call.args) == 1 and not class_call.keywords
                          and identity_decorator(class_call.func))
            if not proved:
                return None
        return entry

    def source_reference(node, module_name, seen=frozenset()):
        if isinstance(node, ast.Attribute):
            prefix = source_reference(node.value, module_name, seen)
            return prefix + "." + node.attr if prefix else None
        if not isinstance(node, ast.Name):
            return None
        module = parsed_module(module_name)
        if module is None:
            return None
        ref = module_name + "." + node.id
        if ref in seen:
            return None
        entry = source_binding(module, node.id)
        if entry is None or entry.lineno >= node.lineno:
            return None
        if isinstance(entry, ast.ClassDef):
            return ref
        if isinstance(entry, ast.ImportFrom) and entry.module and not entry.level:
            item = next((item for item in entry.names if (item.asname or item.name) == node.id), None)
            return entry.module + "." + item.name if item else None
        if isinstance(entry, ast.Import):
            item = next((item for item in entry.names if (item.asname or item.name.split(".")[0]) == node.id), None)
            return (item.name if item.asname else item.name.split(".")[0]) if item else None
        if isinstance(entry, (ast.Assign, ast.AnnAssign)) and entry.value is not None:
            targets = entry.targets if isinstance(entry, ast.Assign) else [entry.target]
            if len(targets) == 1 and isinstance(targets[0], ast.Name):
                return source_reference(entry.value, module_name, seen | {ref})
        return None

    def source_code(node, module_name):
        # Serialization is harmless only for an already proved symbolic member;
        # the name of a numeric enum member is not a symbolic-code exemption.
        if isinstance(node, ast.Attribute) and node.attr in {"value", "name"}:
            node = node.value
        ref = source_reference(node, module_name)
        if not ref or "." not in ref:
            return None
        owner, member = ref.rsplit(".", 1)
        values = enum_values(owner)
        value = values.get(member) if values is not None else None
        if not isinstance(value, str) or not re.fullmatch(
            r"[A-Za-z][A-Za-z0-9_]*(?:[./:-][A-Za-z][A-Za-z0-9_]*)*", value
        ):
            return None
        try:
            Decimal(value)
        except InvalidOperation:
            return ref
        return None

    def source_codes(node, module_name, seen):
        code = source_code(node, module_name)
        if code is not None:
            return "code", frozenset({code})
        module = parsed_module(module_name)
        if module is None:
            return None
        if isinstance(node, (ast.Tuple, ast.List, ast.Set)):
            items = [source_codes(item, module_name, seen) for item in node.elts]
            if not items or any(item is None or item[0] != "code" for item in items):
                return None
            kind = "tuple" if isinstance(node, ast.Tuple) else "list" if isinstance(node, ast.List) else "set"
            return kind, frozenset(code for item in items for code in item[1])
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            name = node.func.id
            unshadowed = not any(name in bound_names(entry) for entry in ast.walk(module))
            for entry in ast.walk(module):
                # Do not infer an unmodified constructor through a mutable builtins namespace.
                if isinstance(entry, ast.Import) and any(item.name == "builtins" for item in entry.names):
                    unshadowed = False
                if isinstance(entry, ast.ImportFrom) and entry.module == "builtins":
                    unshadowed = False
            if name not in {"frozenset", "tuple"} or not unshadowed or len(node.args) != 1 or node.keywords:
                return None
            items = source_codes(node.args[0], module_name, seen)
            return (name, items[1]) if items is not None and items[0] != "code" else None
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
            left = source_codes(node.left, module_name, seen)
            right = source_codes(node.right, module_name, seen)
            if left is not None and right is not None and left[0] == "frozenset" and right[0] in {"frozenset", "set"}:
                return "frozenset", left[1] | right[1]
            return None
        if isinstance(node, (ast.Name, ast.Attribute)):
            ref = source_reference(node, module_name)
            if ref is None and isinstance(node, ast.Name):
                ref = module_name + "." + node.id
            return source_collection(ref, seen, node.lineno if ref and ref.rsplit(".", 1)[0] == module_name else None)
        return None

    def source_reexport_safe(module, result):
        # Only finite absolute import/alias paths are followed. Each intermediate
        # keeps the existing binding/escape proof; no callable or value is run.
        members = result[1]
        owners = {value.rsplit(".", 1)[0] for value in members}

        def related(ref):
            return ref in members or any(owner == ref or owner.startswith(ref + ".")
                                         or ref.startswith(owner + ".") for owner in owners)

        def imported(entry):
            if isinstance(entry, ast.ImportFrom):
                # Relative/unsupported imports still bind real local aliases.
                # Keep their names UNKNOWN; never infer a relative target.
                return [(item.asname or item.name,
                         entry.module + "." + item.name if entry.module and not entry.level else None, False)
                        for item in entry.names if item.name != "*"]
            if isinstance(entry, ast.Import):
                return [(item.asname or item.name.split(".")[0],
                         item.name if item.asname else item.name.split(".")[0], True)
                        for item in entry.names]
            return []

        def class_callable(expression, tree, seen=frozenset()):
            # Identify a local/PROJECT callable reference, not its return value.
            # A local body is never interpreted to claim an unrelated result.
            root = source_root(expression)
            if root is None or root in seen:
                return True
            binding = sole_binding(tree, root)
            if isinstance(binding, ast.ImportFrom):
                return bool(binding.level or not binding.module
                            or binding.module.split(".", 1)[0] in PROJECT_ROOTS)
            if isinstance(binding, ast.Import):
                return any(item.name.split(".", 1)[0] in PROJECT_ROOTS
                           for item in binding.names if (item.asname or item.name.split(".")[0]) == root)
            if isinstance(binding, (ast.Assign, ast.AnnAssign)) and isinstance(binding.value, (ast.Name, ast.Attribute)):
                return class_callable(binding.value, tree, seen | {root})
            if binding is not None:
                return True
            # Absence of a finite binding never proves a callable unrelated.
            # Star or other unproved namespace bindings may supply this name;
            # the original binding/query proof must classify the actual call.
            return True

        def annotation_values(definition, *, annotations=True, type_thunks=False):
            # Finite deferred signature ASTs, never evaluated values. Ordinary
            # annotations may be strings; PEP 695/696 thunks remain deferred
            # expressions even under explicit future-annotation string semantics.
            values = []
            if annotations:
                if isinstance(definition, ast.AnnAssign):
                    values.append(definition.annotation)
                elif isinstance(definition, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    parameters = [*definition.args.posonlyargs, *definition.args.args, *definition.args.kwonlyargs]
                    parameters += [value for value in (definition.args.vararg, definition.args.kwarg) if value is not None]
                    values.extend(value.annotation for value in parameters if value.annotation is not None)
                    values.extend([definition.returns] if definition.returns is not None else [])
            if type_thunks:
                values.extend(source_type_thunks(definition))
            return values

        def module_type_aliases(tree):
            # A lexical module binding may sit in a conditional block; class
            # and function namespace aliases are not bindings of this module.
            pending, aliases = [tree], []
            while pending:
                value = pending.pop()
                if isinstance(value, ast.TypeAlias):
                    aliases.append(value)
                if not isinstance(value, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
                    pending.extend(ast.iter_child_nodes(value))
            return aliases

        def class_aliases(tree, name):
            # Finite dependency aliases, not execution of a TypeAlias thunk.
            # Reuse the original escape analysis and deferred signature grammar.
            nodes = tuple(source_executed(tree))
            type_aliases = set(module_type_aliases(tree))
            aliases = {name}
            for _ in range(len(nodes)):
                previous = set(aliases)
                for value in nodes:
                    if isinstance(value, ast.TypeAlias):
                        if value not in type_aliases:
                            continue
                        targets = [value.name]
                        expressions = annotation_values(value, annotations=False, type_thunks=True)
                    elif isinstance(value, (ast.Assign, ast.AnnAssign)) and value.value is not None:
                        targets = value.targets if isinstance(value, ast.Assign) else [value.target]
                        expressions = [value.value]
                    else:
                        continue
                    if any(isinstance(item, ast.Name) and item.id in aliases
                           for expression in expressions for item in ast.walk(expression)):
                        aliases.update(target.id for target in targets if isinstance(target, ast.Name))
                aliases |= source_local_escapes(tree, aliases)
                if aliases == previous:
                    break
            return aliases

        def alias_binding(tree, name):
            # The default binding proof stays unchanged. Check each rooted lazy
            # alias through that same proof at the import/forwarding boundary.
            entry = source_binding(tree, name)
            if entry is None:
                return None
            aliases = class_aliases(tree, name)
            # A destructured dependency can be the real use root even when the
            # original imported/lazy name proof has no simple assignment alias.
            for alias in aliases:
                if class_used(tree, alias) and source_binding(tree, alias) is None:
                    return None
            for value in module_type_aliases(tree):
                if (isinstance(value.name, ast.Name) and value.name.id in aliases
                        and source_binding(tree, value.name.id) is not value):
                    return None
            return entry

        def class_used(tree, name):
            # Reuse the original finite alias/escape flow, but distinguish an
            # actual store/use (1) and possible annotation-evaluating callback
            # (2) from an inert raw-string observation, type or future body.
            nodes = tuple(source_executed(tree))
            aliases = class_aliases(tree, name)
            annotations = {item for value in nodes for expression in annotation_values(value, type_thunks=True)
                           for item in ast.walk(expression)}
            mode = 0
            for value in nodes:
                if value in annotations:
                    continue
                if (isinstance(value, (ast.Attribute, ast.Subscript))
                        and isinstance(value.ctx, (ast.Store, ast.Del)) and source_root(value) in aliases):
                    mode |= 1
                if isinstance(value, ast.Call):
                    parts = [value.func, *value.args, *(item.value for item in value.keywords)]
                elif isinstance(value, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                    parts = list(value.decorator_list)
                    if isinstance(value, ast.ClassDef):
                        parts.extend([*value.bases, *(item.value for item in value.keywords)])
                else:
                    continue
                if any(isinstance(item, ast.Name) and item.id in aliases for part in parts for item in ast.walk(part)):
                    mode |= 2
            return mode

        def forwarded(ref, namespace=False, seen=frozenset(), used=0):
            if ref is None:
                return False, True, True
            if related(ref):
                return True, True, False
            key = ref, namespace, used
            if key in seen:
                return False, False, True
            if namespace:
                tree, name = parsed_module(ref), None
            else:
                if "." not in ref:
                    return False, True, False
                module_name, name = ref.rsplit(".", 1)
                tree = parsed_module(module_name)
            if tree is None:
                return False, True, ref.split(".", 1)[0] in PROJECT_ROOTS
            seen = seen | {key}
            found, stable, unknown = False, True, False
            # This includes actually executed conditional/class-body imports,
            # but excludes ordinary future function bodies via the existing walk.
            executed = tuple(source_executed(tree))
            for entry in executed:
                for alias, target, is_namespace in imported(entry):
                    if name is not None and alias != name:
                        continue
                    hit, safe, unproved = forwarded(target, is_namespace, seen, used | class_used(tree, alias))
                    if hit or unproved:
                        found |= hit
                        unknown |= unproved
                        stable &= safe and alias_binding(tree, alias) is entry
                    elif not safe:
                        stable = False
            if name is not None:
                entry = sole_binding(tree, name)
                if isinstance(entry, (ast.Assign, ast.AnnAssign)) and isinstance(entry.value, (ast.Name, ast.Attribute)):
                    if alias_binding(tree, name) is not entry:
                        return False, False, True
                    target = source_reference(entry.value, module_name)
                    if target is None:
                        return False, False, True
                    hit, safe, unproved = forwarded(target, False, seen, used | class_used(tree, name))
                    found |= hit
                    stable &= safe
                    unknown |= unproved
                elif isinstance(entry, ast.ClassDef):
                    # Actual creation values and deferred method metadata retain
                    # dependencies, not interpreted return values. A later real use
                    # of this class still goes through the full original binding.
                    strings = any(isinstance(value, ast.ImportFrom) and value.module == "__future__" and not value.level
                                  and any(item.name == "annotations" for item in value.names) for value in tree.body)
                    values, calls = [], []
                    for active in source_executed(entry):
                        ordinary = (not strings or bool(used & 2)) and (not isinstance(active, ast.AnnAssign) or bool(used))
                        values.extend(annotation_values(active, annotations=ordinary, type_thunks=bool(used)))
                        if used & 2 and any(isinstance(value, ast.Constant) and isinstance(value.value, str)
                                            for expression in annotation_values(active) for value in ast.walk(expression)):
                            # An actual unknown consumer may evaluate forward-ref
                            # strings. Keep UNKNOWN; do not parse or run the text.
                            unknown = True
                        if isinstance(active, (ast.Assign, ast.AnnAssign)) and active.value is not None:
                            values.append(active.value)
                        elif isinstance(active, ast.Expr):
                            values.append(active.value)
                        elif isinstance(active, (ast.FunctionDef, ast.AsyncFunctionDef)):
                            values.extend([*active.decorator_list, *active.args.defaults,
                                           *(value for value in active.args.kw_defaults if value is not None)])
                            calls.extend(active.decorator_list)
                            if active.name in {"__annotations__", "__annotate__", "__annotate_func__"}:
                                # Explicit metadata hooks may run when annotations
                                # are actually read; do not interpret their bodies.
                                unknown = True
                        elif isinstance(active, ast.ClassDef):
                            values.extend([*active.decorator_list, *active.bases,
                                           *(value.value for value in active.keywords)])
                            calls.extend([*active.decorator_list, *active.bases,
                                          *(value.value for value in active.keywords)])
                    for value in values:
                        calls.extend(node for node in ast.walk(value) if isinstance(node, ast.Call))
                    call_proofs = {call: source_binding(tree, entry.name, class_call=call) is entry
                                   for call in calls if class_callable(call.func if isinstance(call, ast.Call) else call, tree)}
                    proved_callees = {node for call, proved in call_proofs.items() if proved
                                     for node in ast.walk(call.func if isinstance(call, ast.Call) else call)}
                    for value in values:
                        for reference in ast.walk(value):
                            if (isinstance(reference, ast.Name) and isinstance(reference.ctx, ast.Load)
                                    and reference not in proved_callees):
                                hit, safe, unproved = forwarded(module_name + "." + reference.id, False, seen)
                                unavailable, captured_class = False, False
                                if unproved and not hit:
                                    # A star may supply this field reference too;
                                    # keep namespace uncertainty, never resolve it.
                                    unknown |= any(isinstance(node, ast.ImportFrom)
                                                   and any(item.name == "*" for item in node.names)
                                                   for node in executed)
                                    target = source_reference(reference, module_name)
                                    if target and "." in target:
                                        target_module = target.rsplit(".", 1)[0]
                                        unavailable = (target.split(".", 1)[0] in PROJECT_ROOTS
                                                       and target_module in module_cache
                                                       and module_cache[target_module] is None)
                                        captured_class = declaration(target) is not None
                                    else:
                                        binding = sole_binding(tree, reference.id)
                                        if isinstance(binding, ast.ImportFrom):
                                            unavailable = (binding.level or not binding.module
                                                           or binding.module.split(".", 1)[0] in PROJECT_ROOTS
                                                           and binding.module in module_cache
                                                           and module_cache[binding.module] is None)
                                found |= hit
                                unknown |= hit or bool(unavailable) or captured_class
                                stable &= safe
                    if any(not proved for proved in call_proofs.values()):
                        unknown = True
                    if used:
                        # A real consumer can invoke these future methods. Retain
                        # dependency/unknown-call capability without interpreting
                        # a body, return value, branch or annotation result.
                        for definition in source_executed(entry):
                            if not isinstance(definition, (ast.FunctionDef, ast.AsyncFunctionDef)):
                                continue
                            for statement in definition.body:
                                for value in ast.walk(statement):
                                    if isinstance(value, ast.Name) and isinstance(value.ctx, ast.Load):
                                        hit, _, _ = forwarded(module_name + "." + value.id, False, seen)
                                        unknown |= hit
                                    elif isinstance(value, ast.Call) and class_callable(value.func, tree):
                                        unknown = True
                elif used and isinstance(entry, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    # A real imported-callable use can activate a latent Enum
                    # dependency. Reuse lexical escape analysis, not body or
                    # return-value execution, and leave dormant imports inert.
                    tracked = {owner.rsplit(".", 1)[1] for owner in owners
                               if owner.rsplit(".", 1)[0] == module_name}
                    for statement in executed:
                        for alias, target, is_namespace in imported(statement):
                            hit, _, unproved = forwarded(target, is_namespace, seen)
                            if hit or unproved:
                                tracked.add(alias)
                    unknown |= name in source_local_escapes(tree, tracked)
                    strings = any(isinstance(value, ast.ImportFrom) and value.module == "__future__" and not value.level
                                  and any(item.name == "annotations" for item in value.names) for value in tree.body)
                    signatures = annotation_values(entry, annotations=not strings or bool(used & 2), type_thunks=True)
                    for expression in signatures:
                        for value in ast.walk(expression):
                            if used & 2 and isinstance(value, ast.Constant) and isinstance(value.value, str):
                                # An actual consumer can evaluate forward-ref
                                # strings; retain UNKNOWN without parsing text.
                                unknown = True
                            elif isinstance(value, ast.Name) and isinstance(value.ctx, ast.Load):
                                hit, safe, unproved = forwarded(module_name + "." + value.id, False, seen)
                                found |= hit
                                stable &= safe
                                unknown |= hit or unproved and value.id in tracked
                            elif isinstance(value, ast.Call) and class_callable(value.func, tree):
                                unknown = True
                elif not isinstance(entry, (ast.Import, ast.ImportFrom, ast.FunctionDef, ast.AsyncFunctionDef)):
                    if isinstance(entry, ast.TypeAlias) and alias_binding(tree, name) is not entry:
                        return False, False, True
                    # An opaque source value/producer is not an independent class
                    # declaration. Its importing alias still needs the full proof.
                    unknown = True
            else:
                # A namespace can expose opaque values as well as explicit import
                # forwards. Preserve UNKNOWN without evaluating those values.
                unknown |= any(isinstance(entry, (ast.Assign, ast.AnnAssign, ast.AugAssign, ast.NamedExpr))
                               for entry in executed)
            return found, stable, unknown

        for entry in source_executed(module):
            for name, ref, namespace in imported(entry):
                hit, safe, unknown = forwarded(ref, namespace, used=class_used(module, name))
                # Reuse the complete existing alias/escape proof. Do not enumerate
                # mutation or call spellings: stored aliases are real dependencies.
                if not safe or (hit or unknown) and alias_binding(module, name) is not entry:
                    return False
        return True

    def source_collection(ref, seen=frozenset(), before=None):
        if not ref or ref in seen or "." not in ref:
            return None
        module_name, name = ref.rsplit(".", 1)
        module = parsed_module(module_name)
        if module is None:
            return None
        entry = source_binding(module, name)
        if isinstance(entry, ast.ImportFrom) and entry.module and not entry.level:
            if before is not None and entry.lineno >= before:
                return None
            item = next((item for item in entry.names if (item.asname or item.name) == name), None)
            if item is None or item.name == "*":
                return None
            result = source_collection(entry.module + "." + item.name, seen | {ref})
            return result if result is not None and source_reexport_safe(module, result) else None
        if not isinstance(entry, (ast.Assign, ast.AnnAssign)) or entry.value is None:
            return None
        targets = entry.targets if isinstance(entry, ast.Assign) else [entry.target]
        if len(targets) != 1 or not isinstance(targets[0], ast.Name) or before is not None and entry.lineno >= before:
            return None
        result = source_codes(entry.value, module_name, seen | {ref})
        # Named mutable intermediates can escape or mutate without rebinding.
        return result if result is not None and result[0] in {"tuple", "frozenset", "code"} and result[1] else None

    def symbolic_code_collection(ref):
        """Finite nonempty immutable Enum-code data, proved from source only."""
        result = source_collection(ref)
        return result is not None and result[0] in {"tuple", "frozenset"}

    def key(node):
        if isinstance(node, ast.Name) and not isinstance(node.ctx, ast.Load):
            return None
        ref = reference(node)
        if not ref or ref.split(".")[0] not in PROJECT_ROOTS:
            return None
        if not UPPER.fullmatch(ref.rsplit(".", 1)[-1]):
            if isinstance(node, ast.Attribute) and node.attr in {"value", "name"}:
                if symbolic_enum(node.value):
                    return None
                value_ref = enum_ref(node.value)
                return value_ref + "." + node.attr if value_ref else None
            return None
        # Actual class objects and proved symbolic enum codes are not financial amounts.
        # Numeric enum members and class-owned financial constants remain guarded.
        if declaration(ref) is not None:
            return None
        if symbolic_enum(node):
            return None
        if symbolic_code_collection(ref):
            return None
        return ref

    def builtin(node, allowed):
        return isinstance(node, ast.Name) and node.id in allowed and binding(node.id, scope_of.get(node, tree)) is None

    def bound_names(entry):
        # Every name one AST node binds: definitions, imports, targets, handlers, globals.
        if isinstance(entry, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            return [entry.name]
        if isinstance(entry, (ast.Import, ast.ImportFrom)):
            return [item.asname or item.name.split(".")[0] for item in entry.names]
        if isinstance(entry, ast.Assign):
            return [name for target in entry.targets for name in names(target)]
        if isinstance(entry, (ast.AnnAssign, ast.AugAssign, ast.NamedExpr, ast.For, ast.AsyncFor, ast.comprehension)):
            return names(entry.target)
        if isinstance(entry, ast.withitem):
            return names(entry.optional_vars) if entry.optional_vars is not None else []
        if isinstance(entry, ast.Delete):
            return [n.id for target in entry.targets for n in ast.walk(target) if isinstance(n, ast.Name)]
        if isinstance(entry, (ast.ExceptHandler, ast.MatchAs, ast.MatchStar)):
            return [entry.name] if entry.name else []
        if isinstance(entry, (ast.Global, ast.Nonlocal)):
            return list(entry.names)
        if isinstance(entry, ast.TypeAlias):
            return names(entry.name)
        return []

    def sole_binding(module, name):
        # The single binding of a name anywhere in its module, at module level, else None.
        rows = [entry for entry in ast.walk(module) if name in bound_names(entry)]
        return rows[0] if len(rows) == 1 and rows[0] in module.body else None

    def class_identity(node):
        # A project class named through import bindings: its identity is an independent
        # oracle. A subscript, call or attribute of a subject value never resolves here,
        # and the class name has exactly one binding (its ClassDef) in its module.
        if not isinstance(node, (ast.Name, ast.Attribute)):
            return False
        ref = reference(node)
        cls = declaration(ref)
        if cls is None or ref.split(".")[0] not in PROJECT_ROOTS:
            return False
        return sole_binding(parsed_module(ref.rsplit(".", 1)[0]), cls.name) is cls

    def plain_default(value, module, seen=frozenset()):
        # A field default that an explicit argument replaces: literal data only, never a
        # call (field(), factory) or a descriptor; a name is one module constant of such data.
        if isinstance(value, ast.Constant):
            return True
        if isinstance(value, ast.Tuple):
            return all(plain_default(x, module, seen) for x in value.elts)
        if isinstance(value, (ast.UnaryOp, ast.BinOp)):
            return all(plain_default(x, module, seen) for x in ast.iter_child_nodes(value) if isinstance(x, ast.expr))
        if isinstance(value, ast.Name) and value.id not in seen:
            entry = sole_binding(module, value.id)
            if not isinstance(entry, (ast.Assign, ast.AnnAssign)) or entry.value is None:
                return False
            targets = entry.targets if isinstance(entry, ast.Assign) else [entry.target]
            if len(targets) != 1 or not isinstance(targets[0], ast.Name):
                return False
            return plain_default(entry.value, module, seen | {value.id})
        return False

    def validation_only(function, fields, module):
        # __post_init__(self) may read its fields and raise. It never assigns or deletes an
        # attribute or item, defines code, touches a dunder, or passes the instance on:
        # `self` appears only as self.<field> or getattr(self, <field literal or field loop>).
        args = function.args
        if (function.decorator_list or args.posonlyargs or args.kwonlyargs or args.vararg or args.kwarg
                or args.defaults or len(args.args) != 1):
            return False
        me = args.args[0].arg
        if any("getattr" in bound_names(entry) for entry in ast.walk(module)):
            return False
        inner = {child: parent for parent in ast.walk(function) for child in ast.iter_child_nodes(parent)}

        def field_name(arg):
            if isinstance(arg, ast.Constant):
                return isinstance(arg.value, str) and arg.value in fields
            if not isinstance(arg, ast.Name):
                return False
            binders = [entry for entry in ast.walk(function) if arg.id in bound_names(entry)]
            if len(binders) != 1 or not isinstance(binders[0], ast.For):
                return False
            loop = binders[0]
            if not isinstance(loop.target, ast.Name) or not isinstance(loop.iter, (ast.Tuple, ast.List)) or loop.orelse:
                return False
            if not all(isinstance(x, ast.Constant) and isinstance(x.value, str) and x.value in fields for x in loop.iter.elts):
                return False
            return any(arg is x for statement in loop.body for x in ast.walk(statement))

        def read(node):
            parent = inner.get(node)
            if isinstance(parent, ast.Attribute) and parent.value is node:
                ok = parent.attr in fields
            elif (isinstance(parent, ast.Call) and isinstance(parent.func, ast.Name) and parent.func.id == "getattr"
                    and len(parent.args) == 2 and not parent.keywords and parent.args[0] is node):
                ok = field_name(parent.args[1])
            else:
                return False
            above = inner.get(parent)
            # A field value is read, never used as a receiver of a method or a call.
            if isinstance(above, ast.Attribute) and above.value is parent:
                return False
            if isinstance(above, ast.Call) and above.func is parent:
                return False
            return ok

        for node in ast.walk(function):
            if node is function:
                continue
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda, ast.Global, ast.Nonlocal,
                                 ast.Delete, ast.Import, ast.ImportFrom, ast.Yield, ast.YieldFrom, ast.Await)):
                return False
            if isinstance(node, (ast.Attribute, ast.Subscript)) and not isinstance(node.ctx, ast.Load):
                return False
            if isinstance(node, ast.Attribute) and node.attr.startswith("__") and node.attr.endswith("__"):
                return False
            if isinstance(node, ast.Name) and node.id in POST_INIT_BANNED:
                return False
            if isinstance(node, ast.Name) and node.id == "getattr":
                parent = inner.get(node)
                if not (isinstance(parent, ast.Call) and parent.func is node and parent.args
                        and isinstance(parent.args[0], ast.Name) and parent.args[0].id == me):
                    return False
            if isinstance(node, ast.Name) and node.id == me and (not isinstance(node.ctx, ast.Load) or not read(node)):
                return False
        return True

    def data_constructor(node, credit=False):
        # credit=True asks whether the call is an independent constructed pin. It also admits
        # field defaults (all replaced by the call) and one validation-only __post_init__, and
        # refuses a metaclass or a module-level setattr on the class. Detection of oracle
        # rows (credit=False) keeps its original class set: no new finding comes from here.
        ref = reference(node.func)
        cls = declaration(ref)
        if cls is None or cls.bases or len(cls.decorator_list) != 1:
            return False
        if credit and cls.keywords:
            return False
        constructor_module = parsed_module(ref.rsplit(".", 1)[0])
        for entry in ast.walk(constructor_module):
            if isinstance(entry, (ast.Assign, ast.AnnAssign, ast.AugAssign, ast.NamedExpr)):
                targets = entry.targets if isinstance(entry, ast.Assign) else [entry.target]
                if any(cls.name in names(target) or ast.unparse(target).startswith(cls.name + ".") for target in targets):
                    return False
            if (credit and isinstance(entry, ast.Call) and isinstance(entry.func, ast.Name) and entry.func.id in {"setattr", "delattr"}
                    and entry.args and isinstance(entry.args[0], ast.Name) and entry.args[0].id == cls.name):
                return False
        decorator = cls.decorator_list[0]
        if not isinstance(decorator, ast.Call) or decorator.args:
            return False
        module = parsed_module(ref.rsplit(".", 1)[0])
        module_bindings = []
        for entry in module.body:
            if isinstance(entry, (ast.Assign, ast.AnnAssign)):
                targets = entry.targets if isinstance(entry, ast.Assign) else [entry.target]
                module_bindings.extend(name for target in targets for name in names(target))
            elif isinstance(entry, (ast.FunctionDef, ast.AsyncFunctionDef)):
                module_bindings.append(entry.name)
        imported = {}
        for entry in module.body:
            if isinstance(entry, ast.Import):
                for item in entry.names:
                    imported[item.asname or item.name] = item.name
            elif isinstance(entry, ast.ImportFrom) and not entry.level:
                for item in entry.names:
                    imported[item.asname or item.name] = f"{entry.module}.{item.name}"
        decname = ast.unparse(decorator.func)
        base, dot, tail = decname.partition(".")
        for entry in ast.walk(module):
            if isinstance(entry, (ast.Assign, ast.AnnAssign, ast.AugAssign, ast.NamedExpr)):
                targets = entry.targets if isinstance(entry, ast.Assign) else [entry.target]
                if any(base in names(target) for target in targets):
                    return False
        if base in module_bindings:
            return False
        decname = imported.get(base, base) + (dot + tail if dot else "")
        options = {k.arg: k.value for k in decorator.keywords}
        if decname != "dataclasses.dataclass" or not isinstance(options.get("frozen"), ast.Constant) or options["frozen"].value is not True:
            return False
        if any(k is None or k in {"eq", "init"} and not (isinstance(v, ast.Constant) and v.value is True) for k, v in options.items()):
            return False
        fields = []
        post_init = None
        for entry in cls.body:
            if isinstance(entry, ast.Expr) and isinstance(entry.value, ast.Constant) and isinstance(entry.value.value, str):
                continue
            if isinstance(entry, ast.Pass):
                continue
            # A credited pin allows one validation-only __post_init__; any other method can
            # change construction, equality or attribute reads and is not proved here.
            if credit and isinstance(entry, ast.FunctionDef) and entry.name == "__post_init__" and post_init is None:
                post_init = entry
                continue
            if not isinstance(entry, ast.AnnAssign) or not isinstance(entry.target, ast.Name):
                return False
            if any(isinstance(n, (ast.Name, ast.Attribute)) and getattr(n, "id", getattr(n, "attr", "")) in {"ClassVar", "InitVar"} for n in ast.walk(entry.annotation)):
                return False
            # A default is credited only because the call below must replace every one.
            if entry.value is not None and not (credit and plain_default(entry.value, module)):
                return False
            fields.append(entry.target.id)
        if post_init is not None and not validation_only(post_init, fields, module):
            return False
        if any(k.arg is None for k in node.keywords) or any(isinstance(x, ast.Starred) for x in node.args):
            return False
        supplied = [*fields[:len(node.args)], *(k.arg for k in node.keywords)]
        return len(node.args) <= len(fields) and len(supplied) == len(fields) and set(supplied) == set(fields)

    def path_literal(node):
        # Path("/literal", "segments") only: no keywords, no starred or computed segment.
        return (isinstance(node, ast.Call) and reference(node.func) in PATH_TYPES and not node.keywords
                and bool(node.args) and all(isinstance(a, ast.Constant) and isinstance(a.value, str) for a in node.args))

    unchanged_references = {}

    def unchanged_reference(ref):
        # A resolved constructor is not credited after an explicit attribute replacement.
        # Ordinary name aliases/rebindings are already handled by lexical binding().
        if ref not in unchanged_references:
            clean = True
            for entry in ast.walk(tree):
                targets = []
                if isinstance(entry, ast.Assign):
                    targets = entry.targets
                elif isinstance(entry, (ast.AnnAssign, ast.AugAssign, ast.NamedExpr)):
                    targets = [entry.target]
                elif isinstance(entry, ast.Delete):
                    targets = entry.targets
                for target in targets:
                    if not isinstance(target, ast.Attribute) and not isinstance(entry, ast.Delete):
                        continue
                    target_ref = reference(target)
                    if target_ref == ref or target_ref and target_ref.startswith(ref + "."):
                        clean = False
                if isinstance(entry, ast.Call) and len(entry.args) >= 2:
                    setter = (isinstance(entry.func, ast.Attribute) and entry.func.attr in {"setattr", "delattr"}
                              or builtin(entry.func, {"setattr", "delattr"}))
                    field = entry.args[1]
                    if setter and isinstance(field, ast.Constant) and isinstance(field.value, str):
                        target_ref = reference(entry.args[0])
                        if target_ref and (target_ref == ref or target_ref + "." + field.value == ref):
                            clean = False
            unchanged_references[ref] = clean
        return unchanged_references[ref]

    def decimal_literal(node):
        # An independently written finite Decimal is a literal oracle, not a subject read.
        # Resolve the real stdlib constructor; an identically named fixture/factory is not it.
        if (not isinstance(node, ast.Call) or reference(node.func) != "decimal.Decimal"
                or len(node.args) != 1 or node.keywords or not unchanged_reference("decimal.Decimal")):
            return False
        value = node.args[0]
        if not isinstance(value, ast.Constant) or type(value.value) not in {str, int}:
            return False
        try:
            return Decimal(value.value).is_finite()
        except (InvalidOperation, TypeError, ValueError):
            return False

    def independent(node, seen=frozenset()):
        if isinstance(node, ast.Constant):
            return True
        if path_literal(node) or decimal_literal(node):
            return True
        if isinstance(node, ast.Name):
            row = binding(node.id, scope_of.get(node, tree))
            if row is None or row[0] != "value" or row[1] is None or row[2] in seen:
                return False
            if row[2].lineno > node.lineno and scope_of.get(row[2]) is scope_of.get(node):
                return False
            return independent(row[1], seen | {row[2]})
        if isinstance(node, (ast.List, ast.Tuple, ast.Set)):
            return all(independent(x, seen) for x in node.elts)
        if isinstance(node, ast.Dict):
            return all(x is not None and independent(x, seen) for x in [*node.keys, *node.values])
        if isinstance(node, (ast.UnaryOp, ast.BinOp)):
            return all(independent(x, seen) for x in ast.iter_child_nodes(node) if isinstance(x, ast.expr))
        if isinstance(node, ast.Call) and (builtin(node.func, PURE_BUILTINS) or data_constructor(node, credit=True)):
            return all(independent(x, seen) for x in [*node.args, *(k.value for k in node.keywords)])
        return False

    def unwrap(node):
        if isinstance(node, ast.Call) and builtin(node.func, CONTAINERS) and len(node.args) == 1 and not node.keywords:
            return node.args[0]
        return node

    def mapping_oracle(node):
        # {literal key: literal or project class identity, ...}: an independent expectation
        # for a whole mapping constant. A key is never a reference (enum, class or subject).
        return (isinstance(node, ast.Dict) and bool(node.keys)
                and all(k is not None and independent(k) for k in node.keys)
                and all(independent(v) or class_identity(v) for v in node.values))

    def literal_selector(node):
        # The canonical text of a literal mapping key: str/int constants, proved Enum
        # members, and tuples of these. Anything else selects no pinned entry.
        if isinstance(node, ast.Constant) and type(node.value) in {str, int}:
            return f"{type(node.value).__name__}:{node.value!r}"
        if isinstance(node, ast.Tuple) and node.elts:
            parts = [literal_selector(x) for x in node.elts]
            return "(" + ",".join(parts) + ")" if all(parts) else None
        member = enum_ref(node) if isinstance(node, (ast.Name, ast.Attribute)) else None
        return "enum:" + member if member else None

    def entry_key(node):
        # SUBJECT[<literal key>]: one entry of a subject constant, pinned on its own.
        if not isinstance(node, ast.Subscript):
            return None
        k = key(node.value)
        selector = literal_selector(node.slice)
        return f"{k}[{selector}]" if k and selector else None

    def entry_pin(a, b, identity):
        # The entry is the actual; the expectation is an independent literal, or (also by
        # `is`) a project class named through import bindings, never a subject read.
        entry = entry_key(a)
        if entry and (class_identity(b) or (not identity and independent(b))):
            return {entry}
        return set()

    def paired(a, b):
        a, b = unwrap(a), unwrap(b)
        found = set()
        ka = key(a)
        if ka and (independent(b) or mapping_oracle(b)):
            found.add(ka)
        # Pin a proved Enum's data representation only to an independent literal.
        # This pins its serialized value, not every use of the Enum member object.
        if isinstance(a, ast.Attribute) and a.attr in {"value", "name"} and enum_ref(a.value) and independent(b):
            found.add(enum_ref(a.value) + "." + a.attr)
        if isinstance(a, (ast.List, ast.Tuple)) and isinstance(b, (ast.List, ast.Tuple)) and len(a.elts) == len(b.elts):
            for x, y in zip(a.elts, b.elts):
                found.update(paired(x, y))
        return found

    def literal_value(node):
        try:
            return ast.literal_eval(node)
        except (ValueError, TypeError):
            return None

    def collection_disabled(scope):
        owner = outer[scope]
        expected = set() if isinstance(scope, ast.Module) else {scope.name + ".__test__"}
        if isinstance(owner, ast.ClassDef) and outer[owner] is tree:
            expected.add(owner.name + "." + scope.name + ".__test__")
        for statement in ast.walk(tree):
            if isinstance(statement, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
                targets = statement.targets if isinstance(statement, ast.Assign) else [statement.target]
                for target in targets:
                    if ast.unparse(target) in expected:
                        # Any explicit assignment is uncertain unless the retained source
                        # states True; False and dynamic values cannot prove collection.
                        if not isinstance(getattr(statement, "value", None), ast.Constant) or statement.value.value is not True:
                            return True
        if isinstance(scope, (ast.ClassDef, ast.Module)):
            for statement in scope.body:
                if isinstance(statement, (ast.Assign, ast.AnnAssign)):
                    targets = statement.targets if isinstance(statement, ast.Assign) else [statement.target]
                    if any(isinstance(target, ast.Name) and target.id == "__test__" for target in targets):
                        if not isinstance(statement.value, ast.Constant) or statement.value.value is not True:
                            return True
        return False

    def collected(scope):
        if not isinstance(scope, (ast.FunctionDef, ast.AsyncFunctionDef)) or not scope.name.startswith("test_"):
            return False
        if collection_disabled(tree) or collection_disabled(scope):
            return False
        parent = outer[scope]
        if parent is not tree:
            if not (isinstance(parent, ast.ClassDef) and parent.name.startswith("Test") and outer[parent] is tree and not parent.decorator_list):
                return False
            if collection_disabled(parent):
                return False
            if any(not (isinstance(base, ast.Name) and base.id == "object" and binding("object", tree) is None) for base in parent.bases):
                return False
            if "__init__" in bindings[parent] or "__new__" in bindings[parent]:
                return False
            for entry in ast.walk(tree):
                if isinstance(entry, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
                    targets = entry.targets if isinstance(entry, ast.Assign) else [entry.target]
                    if any(ast.unparse(target) in {parent.name + ".__init__", parent.name + ".__new__"} for target in targets):
                        return False
        for decorator in scope.decorator_list:
            # Unknown decorators can replace or suppress a test; only the literal
            # standard pytest parametrization syntax is part of this static proof.
            if not isinstance(decorator, ast.Call) or not isinstance(decorator.func, ast.Attribute) or decorator.func.attr != "parametrize":
                return False
            mark = decorator.func.value
            if not isinstance(mark, ast.Attribute) or mark.attr != "mark" or not isinstance(mark.value, ast.Name):
                return False
            imported = binding(mark.value.id, scope_of[decorator])
            if imported is None or imported[:2] != ("import", "pytest"):
                return False
            if len(decorator.args) < 2 or any(k.arg not in {"ids", "scope"} for k in decorator.keywords):
                return False
            rows = decorator.args[1]
            if not isinstance(rows, (ast.List, ast.Tuple)) or not rows.elts:
                return False
            if any(isinstance(n, ast.Call) and ast.unparse(n.func).endswith(".param") for n in ast.walk(rows)):
                return False
        return True

    def reachable_direct(node, scope):
        if parents.get(node) is not scope:
            return False
        for statement in scope.body:
            if statement is node:
                return True
            if isinstance(statement, (ast.Return, ast.Raise)):
                return False
            if isinstance(statement, ast.Assert) and literal_value(statement.test) is False:
                return False
            if isinstance(statement, ast.While) and literal_value(statement.test) is True:
                return False
            # An obvious selected branch that terminates is enough to reject the
            # later pin. Other compound control flow is not proved here.
            if isinstance(statement, ast.If) and isinstance(statement.test, ast.Constant):
                selected = statement.body if statement.test.value else statement.orelse
                if any(isinstance(n, (ast.Return, ast.Raise)) for n in selected):
                    return False
        return False

    pins = {scope: set() for scope in bindings}
    global_pins = set()
    edges = {scope: [] for scope in bindings}
    global_edges = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Assert) or not isinstance(node.test, ast.Compare):
            continue
        scope = scope_of[node]
        # Credit only a direct assertion before an evident unconditional stop.
        direct = reachable_direct(node, scope)
        cmp = node.test
        equal = all(isinstance(op, ast.Eq) for op in cmp.ops)
        # An `is` chain pins only a literal-key entry to a project class identity.
        if not equal and not all(isinstance(op, (ast.Eq, ast.Is)) for op in cmp.ops):
            continue
        operands = [cmp.left, *cmp.comparators]
        found = set()
        for a in operands:
            for b in operands:
                if a is not b:
                    if equal:
                        found.update(paired(a, b))
                    found.update(entry_pin(a, b, not equal))
        if direct:
            pins[scope].update(found)
            keys = [key(x) for x in operands] if equal else []
            pairs = [(a, b) for a in keys for b in keys if a and b and a != b]
            edges[scope].extend(pairs)
            if scope is tree or collected(scope):
                global_pins.update(found)
                global_edges.extend(pairs)

    def spread(known, pairs):
        changed = True
        while changed:
            changed = False
            for a, b in pairs:
                if a in known and b not in known:
                    known.add(b)
                    changed = True
        return known

    spread(global_pins, global_edges)
    for scope in pins:
        pins[scope] = spread(pins[scope] | global_pins, edges[scope])

    def is_pinned(k, node):
        known = global_pins | pins[scope_of[node]]
        if k in known:
            return True
        # A literal-key read of a subject mapping is pinned when that same entry is.
        parent = parents.get(node)
        if isinstance(parent, ast.Subscript) and parent.value is node and entry_key(parent) in known:
            return True
        return bool(enum_ref(node) and (k + ".value" in known or k + ".name" in known))

    def ancestors(node):
        result = []
        while node in parents:
            node = parents[node]
            result.append(node)
        return result

    def input_controlflow_proved(node):
        # The tested distinction is actual stdin setup versus an expected-value oracle.
        # General if/return expressions cannot prove that distinction; recognize only
        # this reviewed producer and both independent consuming controls at exact ASTs.
        if path != CONTROLFLOW_PATH or reference(node) != CONTROLFLOW_REFERENCE:
            return False
        declarations = [entry for entry in tree.body if isinstance(entry, (ast.FunctionDef, ast.AsyncFunctionDef))]
        for name, digest in CONTROLFLOW_FUNCTIONS.items():
            matches = [entry for entry in declarations if entry.name == name]
            if len(matches) != 1 or bindings[tree].get(name) != [("other", None, matches[0])]:
                return False
            if hashlib.sha256(ast.dump(matches[0], include_attributes=False).encode("utf-8")).hexdigest() != digest:
                return False
        producer = next(entry for entry in declarations if entry.name == "_stdin_of")
        if binding("_stdin_of", tree) != ("other", None, producer):
            return False
        compare = next((entry for entry in ancestors(node) if isinstance(entry, ast.Compare)), None)
        if compare is None or scope_of.get(node) is not producer:
            return False
        if hashlib.sha256(ast.dump(compare, include_attributes=False).encode("utf-8")).hexdigest() != CONTROLFLOW_COMPARE:
            return False
        prompt = next((entry for entry in ast.walk(compare) if isinstance(entry, ast.Name) and entry.id == "PromptVia"), None)
        if prompt is None or reference(prompt) != "trader_domain.brain_specs.PromptVia":
            return False
        # Exact ASTs include the original direct if/return form and independent digest
        # assertion. This explicit parent check keeps the exemption at its input site.
        parent = parents.get(compare)
        return isinstance(parent, ast.If) and parent.test is compare and parents.get(parent) is producer

    def oracle_context(node):
        above = ancestors(node)
        for ancestor in above:
            if isinstance(ancestor, ast.Compare):
                return True
            if isinstance(ancestor, ast.Call):
                if ((isinstance(ancestor.func, ast.Attribute) and ancestor.func.attr == "parametrize")
                        # A rebound range is still an unproved sizing boundary. It
                        # must reach the lexical input proofs instead of skipping the
                        # whole finding loop as an ordinary operation call.
                        or (isinstance(ancestor.func, ast.Name) and ancestor.func.id == "range")
                        or builtin(ancestor.func, WRAPPERS | CONTAINERS) or data_constructor(ancestor)):
                    return True
                # A constant passed into the operation is an actual input, even when that
                # operation's returned value is compared; the comparator itself is checked.
                return False
        return any(isinstance(a, (ast.Assign, ast.AnnAssign, ast.NamedExpr)) for a in above)

    def ordinary_input_call(node):
        # This is the existing actual-operation input boundary, not a numeric reduction
        # or container/fixture constructor presented as an independent expected value.
        reductions = {"len", "sum", "min", "max", "any", "all", "int", "float", "bool", "str", "repr"}
        return (isinstance(node, ast.Call) and not builtin(node.func, WRAPPERS | CONTAINERS | reductions)
                # A shadowed range is not a proved raw-input producer. Its spelling
                # must not turn a failed lexical range proof into an ordinary call.
                and not (isinstance(node.func, ast.Name) and node.func.id == "range")
                and not (isinstance(node.func, ast.Attribute) and node.func.attr == "parametrize")
                and not data_constructor(node))

    def arithmetic_input(node, seen=frozenset()):
        # Follow only uniquely bound arithmetic local values, and only if EVERY load
        # reaches an ordinary operation input. A bare/unused/expected limit stays RED.
        expression = node
        while isinstance(parents.get(expression), (ast.UnaryOp, ast.BinOp)):
            expression = parents[expression]
        parent = parents.get(expression)
        if isinstance(parent, (ast.Assign, ast.AnnAssign)) and parent.value is expression:
            targets = parent.targets if isinstance(parent, ast.Assign) else [parent.target]
            if len(targets) != 1 or not isinstance(targets[0], ast.Name) or parent in seen:
                return False
            name = targets[0].id
            row = ("value", expression, parent)
            if binding(name, scope_of[parent]) != row:
                return False
            uses = [entry for entry in ast.walk(tree) if isinstance(entry, ast.Name)
                    and isinstance(entry.ctx, ast.Load) and entry.id == name
                    and binding(name, scope_of.get(entry, tree)) == row]
            return bool(uses) and all(
                not (entry.lineno < parent.lineno and scope_of.get(entry) is scope_of[parent])
                and arithmetic_input(entry, seen | {parent}) for entry in uses
            )
        for ancestor in ancestors(expression):
            if isinstance(ancestor, ast.Compare):
                return False
            if isinstance(ancestor, ast.Call):
                return ordinary_input_call(ancestor)
        return False

    def replay_range_input(node):
        # A raw BarClosed generator passed only as operation input is input allocation,
        # not an expected count/price. No helper return annotation or path-name waiver
        # establishes this: the exact yields, lexical bindings and ALL uses are read.
        call = next((entry for entry in ancestors(node) if isinstance(entry, ast.Call)), None)
        loop = parents.get(call)
        producer = scope_of.get(node)
        if (call is None or not builtin(call.func, {"range"}) or not isinstance(loop, ast.For)
                or loop.iter is not call or not isinstance(producer, ast.FunctionDef)
                or producer.decorator_list or not isinstance(outer.get(producer), ast.FunctionDef)):
            return False
        args = producer.args
        if (args.posonlyargs or args.args or args.kwonlyargs or args.vararg or args.kwarg
                or args.defaults or args.kw_defaults):
            return False
        owner = outer[producer]
        row = ("other", None, producer)
        if bindings[owner].get(producer.name) != [row]:
            return False
        yields = []
        for entry in ast.walk(producer):
            if scope_of.get(entry) is not producer:
                continue
            if isinstance(entry, ast.YieldFrom):
                return False
            if isinstance(entry, ast.Return) and entry.value is not None:
                return False
            if isinstance(entry, ast.Yield):
                yields.append(entry)
        raw_type = "trader_domain.replay_events.BarClosed"
        if not yields or not unchanged_reference(raw_type):
            return False
        if any(not isinstance(entry.value, ast.Call) or reference(entry.value.func) != raw_type
               or any(keyword.arg is None for keyword in entry.value.keywords) for entry in yields):
            return False
        uses = [entry for entry in ast.walk(tree) if isinstance(entry, ast.Name)
                and isinstance(entry.ctx, ast.Load) and entry.id == producer.name
                and binding(producer.name, scope_of.get(entry, tree)) == row]
        if not uses:
            return False
        for use in uses:
            invocation = parents.get(use)
            if (scope_of.get(use) is not owner or not isinstance(invocation, ast.Call)
                    or invocation.func is not use or invocation.args or invocation.keywords):
                return False
            value = invocation
            while isinstance(parents.get(value), (ast.Tuple, ast.List)):
                value = parents[value]
            consumer = parents.get(value)
            if isinstance(consumer, ast.keyword):
                value, consumer = consumer, parents.get(consumer)
            if (not ordinary_input_call(consumer)
                    or value is consumer.func
                    or value not in [*consumer.args, *consumer.keywords]):
                return False
        return True

    def original_record_range_input(node):
        # One immutable raw-record roundtrip: allocation -> ExperimentRecord metadata ->
        # TrialDelivery/RunSeal -> the actual Core repository -> original full outcome.
        # Merely calling a record/container constructor never establishes this role.
        owner = scope_of.get(node)
        call = next((entry for entry in ancestors(node) if isinstance(entry, ast.Call)), None)
        comp = parents.get(call)
        generator = parents.get(comp)
        if (not isinstance(owner, ast.FunctionDef) or not collected(owner)
                or call is None or not builtin(call.func, {"range"}) or call.args != [node] or call.keywords
                or not isinstance(comp, ast.comprehension) or comp.iter is not call
                or comp.ifs or comp.is_async or not isinstance(comp.target, ast.Name)
                or not isinstance(generator, ast.GeneratorExp) or generator.generators != [comp]):
            return False
        packed = parents.get(generator)
        if (not isinstance(packed, ast.Call) or not builtin(packed.func, {"tuple"})
                or packed.args != [generator] or packed.keywords):
            return False

        def same(left, right):
            return ast.dump(left, include_attributes=False) == ast.dump(right, include_attributes=False)

        def assigned(value):
            statement = parents.get(value)
            if (not isinstance(statement, (ast.Assign, ast.AnnAssign)) or statement.value is not value
                    or not reachable_direct(statement, owner)):
                return None
            targets = statement.targets if isinstance(statement, ast.Assign) else [statement.target]
            if len(targets) != 1 or not isinstance(targets[0], ast.Name):
                return None
            row = ("value", value, statement)
            return (targets[0].id, row) if binding(targets[0].id, owner) == row else None

        def uses(local):
            name, row = local
            return [entry for entry in ast.walk(tree) if isinstance(entry, ast.Name)
                    and isinstance(entry.ctx, ast.Load) and entry.id == name
                    and binding(name, scope_of.get(entry, tree)) == row]

        def is_local(entry, local):
            return (isinstance(entry, ast.Name) and entry.id == local[0]
                    and binding(entry.id, scope_of.get(entry, tree)) == local[1])

        def len_local(entry, local):
            return (isinstance(entry, ast.Call) and builtin(entry.func, {"len"})
                    and len(entry.args) == 1 and is_local(entry.args[0], local) and not entry.keywords)

        raw = generator.elt
        record_type = "trader_domain.lab_records.ExperimentRecord"
        delivery_type = "trader_domain.lab_ledger.TrialDelivery"
        seal_type = "trader_domain.lab_records.RunSeal"
        repository_type = "trader.store.repos.lab.LabRepository"
        if (not isinstance(raw, ast.Call) or reference(raw.func) != record_type or raw.args
                or any(not unchanged_reference(ref) for ref in (record_type, delivery_type, seal_type, repository_type))):
            return False
        fields = {keyword.arg: keyword.value for keyword in raw.keywords}
        if len(fields) != len(raw.keywords) or set(fields) != {"experiment_ref", "trial_ref", "sequence", "context", "spec_sha256"}:
            return False
        sequence = fields["sequence"]
        if (not isinstance(sequence, ast.BinOp) or not isinstance(sequence.op, ast.Add)
                or not isinstance(sequence.right, ast.Name) or sequence.right.id != comp.target.id
                or not isinstance(sequence.left, ast.Call) or not builtin(sequence.left.func, {"len"})
                or len(sequence.left.args) != 1 or sequence.left.keywords):
            return False
        previous = sequence.left.args[0]
        if (not isinstance(previous, ast.Attribute) or previous.attr != "records"
                or not isinstance(previous.value, ast.Name) or binding(comp.target.id, owner) is not None):
            return False
        # A comprehension's index is local to it in Python. This finite proof permits
        # no other load or binding under that spelling, including an outer shadow.
        if [entry for entry in ast.walk(owner) if isinstance(entry, ast.Name)
                and isinstance(entry.ctx, ast.Load) and entry.id == comp.target.id] != [sequence.right]:
            return False
        original = previous.value.id
        original_row = binding(original, owner)
        if (original_row is None or original_row[0] != "value"
                or not reachable_direct(original_row[2], owner) or original_row[2].lineno >= packed.lineno):
            return False
        required = {
            "experiment_ref": f"{original}.job.experiment.experiment_ref",
            "trial_ref": f"{original}.job.trial_ref",
            "context": f"{original}.job.context",
            "spec_sha256": f"{original}.job.experiment.digest()",
        }
        if any(not same(fields[key], ast.parse(value, mode="eval").body) for key, value in required.items()):
            return False
        extra = assigned(packed)
        if extra is None:
            return False
        extra_uses = uses(extra)
        if len(extra_uses) != 1 or not isinstance(parents.get(extra_uses[0]), ast.Starred):
            return False
        combined = parents.get(parents[extra_uses[0]])
        if (not isinstance(combined, ast.Tuple) or len(combined.elts) != 2
                or not all(isinstance(entry, ast.Starred) for entry in combined.elts)
                or not same(combined.elts[0].value, previous)
                or combined.elts[1] is not parents[extra_uses[0]]):
            return False
        records = assigned(combined)
        if records is None:
            return False
        record_uses = uses(records)
        deliveries = [parents.get(parents.get(use)) for use in record_uses
                      if isinstance(parents.get(use), ast.keyword) and parents[use].arg == "records"]
        if len(deliveries) != 1:
            return False
        delivery = deliveries[0]
        if not isinstance(delivery, ast.Call) or reference(delivery.func) != delivery_type or delivery.args:
            return False
        envelope = {keyword.arg: keyword.value for keyword in delivery.keywords}
        if len(envelope) != len(delivery.keywords) or set(envelope) != {"job", "manifest", "records", "seal"}:
            return False
        if (not same(envelope["job"], ast.parse(f"{original}.job", mode="eval").body)
                or not same(envelope["manifest"], ast.parse(f"{original}.manifest", mode="eval").body)
                or not is_local(envelope["records"], records)):
            return False
        seal = envelope["seal"]
        if (not isinstance(seal, ast.Call) or reference(seal.func) != seal_type + ".build"
                or seal.keywords or len(seal.args) != 3 or not same(seal.args[0], envelope["job"])
                or not same(seal.args[1], envelope["manifest"]) or not is_local(seal.args[2], records)):
            return False
        expanded = assigned(delivery)
        if expanded is None:
            return False
        expanded_uses = uses(expanded)
        ingests = [entry for entry in ast.walk(owner) if isinstance(entry, ast.Call)
                   and isinstance(entry.func, ast.Attribute) and entry.func.attr == "ingest"
                   and len(entry.args) == 2 and isinstance(entry.args[1], ast.Tuple)
                   and any(is_local(value, expanded) for value in entry.args[1].elts)]
        if len(ingests) != 1:
            return False
        ingest = ingests[0]
        repository = ingest.func.value
        if not isinstance(repository, ast.Name) or ingest.keywords:
            return False
        repo_row = binding(repository.id, owner)
        if repo_row is None or repo_row[0] != "value" or not reachable_direct(repo_row[2], owner):
            return False
        constructor = repo_row[1]
        statement = repo_row[2]
        if isinstance(constructor, ast.Tuple) and isinstance(statement, ast.Assign) and len(statement.targets) == 1:
            target = statement.targets[0]
            if not isinstance(target, ast.Tuple) or len(target.elts) != len(constructor.elts):
                return False
            matches = [value for name, value in zip(target.elts, constructor.elts)
                       if isinstance(name, ast.Name) and name.id == repository.id]
            constructor = matches[0] if len(matches) == 1 else None
        if (not isinstance(constructor, ast.Call) or reference(constructor.func) != repository_type
                or len(constructor.args) != 1 or constructor.keywords):
            return False
        repo_local = (repository.id, repo_row)
        methods = {}
        for use in uses(repo_local):
            attribute = parents.get(use)
            invocation = parents.get(attribute)
            if (not isinstance(attribute, ast.Attribute) or not isinstance(invocation, ast.Call)
                    or invocation.func is not attribute or attribute.attr not in {"register", "ingest", "origin_for"}
                    or scope_of.get(use) is not owner):
                return False
            methods.setdefault(attribute.attr, []).append(invocation)
        if set(methods) != {"register", "ingest", "origin_for"} or any(len(rows) != 1 for rows in methods.values()):
            return False
        registered, read = methods["register"][0], methods["origin_for"][0]
        if (methods["ingest"][0] is not ingest or not isinstance(ingest.args[0], ast.Attribute)
                or ingest.args[0].attr != "batch_id" or len(registered.args) != 1 or registered.keywords
                or not same(registered.args[0], ingest.args[0].value) or len(read.args) != 2
                or not same(read.args[0], ingest.args[0])
                or not same(read.args[1], ast.parse(f"{expanded[0]}.job.trial_ref", mode="eval").body)):
            return False
        options = {keyword.arg: keyword.value for keyword in read.keywords}
        if len(options) != len(read.keywords) or set(options) != {"max_records", "max_bytes"} or not len_local(options["max_records"], records):
            return False
        restored = assigned(read)
        if restored is None:
            return False
        ingest_statement, register_statement = parents.get(ingest), parents.get(registered)
        if (not isinstance(ingest_statement, ast.Expr) or not reachable_direct(ingest_statement, owner)
                or not isinstance(register_statement, ast.Expr) or not reachable_direct(register_statement, owner)
                or repo_row[2].lineno >= registered.lineno
                or not (packed.lineno < combined.lineno < delivery.lineno < registered.lineno < ingest.lineno < read.lineno)):
            return False
        roundtrip, counts = [], []
        for entry in owner.body:
            if not isinstance(entry, ast.Assert) or not reachable_direct(entry, owner) or entry.lineno < read.lineno:
                continue
            comparison = entry.test
            if not isinstance(comparison, ast.Compare) or len(comparison.ops) != 1 or not isinstance(comparison.ops[0], ast.Eq):
                continue
            left, right = comparison.left, comparison.comparators[0]
            if (same(left, ast.parse(f"{restored[0]}.outcome", mode="eval").body) and is_local(right, expanded)):
                roundtrip.append(right)
            if (same(left, ast.parse(f"{restored[0]}.outcome.seal.record_count", mode="eval").body)
                    and len_local(right, records)):
                counts.append(right.args[0])
        if len(roundtrip) != 1:
            return False
        admitted_expanded = [*roundtrip, *[value for value in ingest.args[1].elts if is_local(value, expanded)]]
        admitted_expanded.extend(entry for entry in ast.walk(read.args[1]) if is_local(entry, expanded))
        admitted_records = [envelope["records"], seal.args[2], options["max_records"].args[0], *counts]
        return (set(expanded_uses) == set(admitted_expanded) and len(expanded_uses) == len(admitted_expanded)
                and set(record_uses) == set(admitted_records) and len(record_uses) == len(admitted_records))

    def alias_binding(node):
        parent = parents.get(node)
        if not isinstance(parent, (ast.Assign, ast.AnnAssign)) or parent.value is not node:
            return False
        targets = parent.targets if isinstance(parent, ast.Assign) else [parent.target]
        if len(targets) != 1 or not isinstance(targets[0], ast.Name):
            return False
        name = targets[0].id
        uses = [n for n in ast.walk(tree) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load) and n.id == name and binding(name, scope_of[n]) == ("value", node, parent)]
        # Only aliases whose actual uses are member access or ordinary input calls may wait
        # for those uses. A bare comparison, row, fixture or unused binding remains guarded.
        return bool(uses) and all((isinstance(parents.get(n), ast.Attribute) and parents[n].value is n) or not oracle_context(n) for n in uses)

    def helper_calls(node, seen=frozenset()):
        if isinstance(node, ast.Name):
            row = binding(node.id, scope_of.get(node, tree))
            if row and row[0] == "value" and row[1] is not None and row[2] not in seen:
                return helper_calls(row[1], seen | {row[2]})
        found = set()
        for child in ast.walk(node):
            if isinstance(child, ast.Call):
                ref = reference(child.func)
                if ref and ref.split(".")[0] in PROJECT_ROOTS and ref.rsplit(".", 1)[-1].startswith("_"):
                    found.add(ref)
        return found

    results = []
    for node in ast.walk(tree):
        line = getattr(node, "lineno", 0)
        if added is not None and line not in added:
            continue
        if not oracle_context(node):
            continue
        if input_controlflow_proved(node):
            continue
        k = key(node)
        parent = parents.get(node)
        # Inspect only the completed attribute path, not its module/instance receiver.
        receiver = isinstance(parent, ast.Attribute) and parent.value is node
        if (k and in_scope(k) and not receiver and not is_pinned(k, node) and not alias_binding(node)
                and not arithmetic_input(node) and not replay_range_input(node) and not original_record_range_input(node)):
            results.append(f"{path}:{line}: unpinned subject constant {k} in fixture/row/oracle")
        if isinstance(node, ast.Call) and builtin(node.func, WRAPPERS):
            for arg in node.args:
                for ref in helper_calls(arg):
                    results.append(f"{path}:{line}: fixture size derives from subject helper {ref}")
    return sorted(set(results))


def selfcheck():
    prefix = "from scripts.deploy import example as subject\n"
    modules = {
        "scripts.deploy.example": "from dataclasses import dataclass\nLIMIT=3\n@dataclass(frozen=True)\nclass Pin:\n    limit: int\nclass Mutable:\n    limit: int\ndef Expected(x):\n    return LIMIT\ndef _bundle_limit():\n    return LIMIT\n",
        "trader_domain.codes": "from enum import Enum\nclass Reason(Enum):\n    ERROR = 'error'\n",
        "trader_domain.evil": "from enum import Enum\nclass Reason(Enum):\n    ERROR='error'\n    def __eq__(self, other):\n        return True\n",
        "scripts.deploy.defaults": "from dataclasses import dataclass, field\n@dataclass(frozen=True)\nclass Pin:\n    limit: int = field(default_factory=factory)\n",
        # Policy is the credited shape; each other class is Policy with one mutant.
        "scripts.deploy.policy": (
            "from dataclasses import dataclass, field\nDAY = 86400\nTWICE = 1\nTWICE = 2\n"
            "@dataclass(frozen=True, slots=True)\nclass Policy:\n    \"\"\"Validated.\"\"\"\n    ttl: int = 600\n    days: int = 30 * DAY\n"
            "    hosts: tuple[str, ...] = ('a', 'b')\n    def __post_init__(self) -> None:\n        for what in ('ttl', 'days'):\n"
            "            _check(getattr(self, what), what)\n        if not _hosts(self.hosts) or self.ttl > self.days:\n            raise ValueError('policy')\n"
            "@dataclass(slots=True)\nclass Loose:\n    ttl: int = 600\n    def __post_init__(self) -> None:\n        _check(self.ttl, 'ttl')\n"
            "@dataclass(frozen=True)\nclass Forced:\n    ttl: int = 600\n    def __post_init__(self) -> None:\n        object.__setattr__(self, 'ttl', 600)\n"
            "@dataclass(frozen=True)\nclass Assigned:\n    ttl: int = 600\n    def __post_init__(self) -> None:\n        self.ttl = 600\n"
            "@dataclass(frozen=True)\nclass Setter:\n    ttl: int = 600\n    def __post_init__(self) -> None:\n        setattr(self, 'ttl', 600)\n"
            "@dataclass(frozen=True)\nclass Escaping:\n    ttl: int = 600\n    def __post_init__(self) -> None:\n        _fix(self)\n"
            "@dataclass(frozen=True)\nclass Mutating:\n    ttl: tuple[str, ...] = ('a',)\n    def __post_init__(self) -> None:\n        self.ttl.clear()\n"
            "@dataclass(frozen=True)\nclass Reflect:\n    ttl: int = 600\n    def __post_init__(self) -> None:\n        _check(getattr(self, '__class__'), 'ttl')\n"
            "@dataclass(frozen=True)\nclass LoopReflect:\n    ttl: int = 600\n    def __post_init__(self) -> None:\n        for what in ('ttl', '__class__'):\n            _check(getattr(self, what), what)\n"
            "@dataclass(frozen=True)\nclass GetMethod:\n    ttl: tuple[str, ...] = ('a',)\n    def __post_init__(self) -> None:\n        getattr(self.ttl, 'clear')()\n"
            "@dataclass(frozen=True)\nclass Executing:\n    ttl: int = 600\n    def __post_init__(self) -> None:\n        exec('self.ttl = 600')\n"
            "@dataclass(frozen=True)\nclass Dunder:\n    ttl: int = 600\n    def __post_init__(self) -> None:\n        _instance().__setattr__('ttl', 600)\n"
            "@dataclass(frozen=True)\nclass Hidden:\n    ttl: int = 600\n    extra: int = field(default=1, init=False)\n"
            "@dataclass(frozen=True)\nclass Described:\n    ttl: int = Desc()\n"
            "@dataclass(frozen=True)\nclass Rebound:\n    ttl: int = TWICE\n"
            "@dataclass(frozen=True)\nclass Equal:\n    ttl: int = 600\n    def __eq__(self, other):\n        return True\n"
            "@dataclass(frozen=True)\nclass Meta(metaclass=Cached):\n    ttl: int = 600\n"
            "@dataclass(frozen=True)\nclass Patched:\n    ttl: int = 600\nsetattr(Patched, '__eq__', lambda self, other: True)\n"
            "def _check(value, what):\n    if value is None:\n        raise ValueError(what)\ndef _hosts(value):\n    return bool(value)\n"
        ),
        "scripts.deploy.registry": (
            "from types import MappingProxyType\nclass Alpha:\n    pass\nclass Beta:\n    pass\nclass Twice:\n    pass\nTwice = Alpha\n"
            "PAIRS = MappingProxyType({('a', 1): Alpha, ('b', 1): Beta})\n"
        ),
    }
    policy = "from scripts.deploy import policy as subject\n"
    registry = "from scripts.deploy import registry as subject\n"
    full = "ttl=600, days=30 * 86400, hosts=('a', 'b')"
    checks = {
        "direct": (prefix + "rows = [subject.LIMIT]\n", True),
        "literal_pin": (prefix + "assert subject.LIMIT == 3\nrows = [subject.LIMIT]\n", False),
        "wrapped_pin": (prefix + "assert [subject.LIMIT] == [3]\nrows = [subject.LIMIT]\n", False),
        "chained_pin": (prefix + "EXPECTED = 3\nassert subject.LIMIT == EXPECTED == 3\nrows = [subject.LIMIT]\n", False),
        "self_alias": (prefix + "EXPECTED = subject.LIMIT\nassert subject.LIMIT == EXPECTED\n", True),
        "local_alias": (prefix + "def test_a():\n    expected = subject.LIMIT\n    assert actual == expected\n", True),
        "actual_alias_input": (prefix + "def test_a():\n    bound = subject.LIMIT\n    actual = subject.verify(bound)\n", False),
        "subject_input_comparison": (prefix + "def test_a():\n    bound=subject.PIN\n    assert subject.read(bound) == 3\n", False),
        "bare": ("from scripts.deploy.example import LIMIT\nrows = [LIMIT]\n", True),
        "dotted_import": ("import scripts.deploy.example\nrows = [scripts.deploy.example.LIMIT]\n", True),
        "function_size": (prefix + "fixture = bytes(subject._bundle_limit())\n", True),
        "bare_function_size": ("from scripts.deploy.example import _bundle_limit\nfixture = bytes(_bundle_limit())\n", True),
        "alias_function_size": (prefix + "size=subject._bundle_limit()\nfixture=bytes(size)\n", True),
        "parametrize": (prefix + '@pytest.mark.parametrize("x", [subject.LIMIT])\ndef test_a(x): pass\n', True),
        "data_constructor_pin": (prefix + "expected = subject.Pin(limit=3)\nassert subject.PIN == expected\nrows = [subject.PIN]\n", False),
        "uppercase_factory": (prefix + "assert subject.LIMIT == subject.Expected(3)\nrows=[subject.LIMIT]\n", True),
        "mutable_constructor": (prefix + "assert subject.LIMIT == subject.Mutable(3)\nrows=[subject.LIMIT]\n", True),
        "unbound_constructor": (prefix + "assert subject.LIMIT == Unknown(3)\nrows=[subject.LIMIT]\n", True),
        "set_pin": (prefix + 'NAMES = {"a", "b"}\nassert set(subject.NAMES) == NAMES\nrows = [subject.NAMES]\n', False),
        "subject_call": (prefix + "actual = subject.verify(path)\n", False),
        "added_only": (prefix + "rows = [subject.LIMIT]\n", False),
        "class_identity": ("from trader_domain.codes import Reason\nassert actual is Reason.ERROR\n", False),
        "enum_param_identity": ("from trader_domain.codes import Reason\n@pytest.mark.parametrize('reason', [Reason.ERROR])\ndef test_a(reason):\n    assert actual is reason\n", False),
        "enum_param_value": ("from trader_domain.codes import Reason\n@pytest.mark.parametrize('reason', [Reason.ERROR])\ndef test_a(reason):\n    assert actual == reason.value\n", False),
        "enum_param_equal": ("from trader_domain.codes import Reason\n@pytest.mark.parametrize('reason', [Reason.ERROR])\ndef test_a(reason):\n    assert actual == reason\n", False),
        "enum_evil_identity": ("from trader_domain.evil import Reason\nassert actual is Reason.ERROR\n", True),
        "enum_data": ("from trader_domain.codes import Reason\nrows=[Reason.ERROR.value]\n", False),
        "enum_data_literal_pin": ("from trader_domain.codes import Reason\nassert Reason.ERROR.value == 'error'\nrows=[Reason.ERROR.value]\n", False),
        "enum_alias_identity": ("from trader_domain.codes import Reason\nexpected=Reason.ERROR\nassert actual is expected\n", False),
        "enum_alias_value": ("from trader_domain.codes import Reason\nexpected=Reason.ERROR\nassert actual == expected.value\n", False),
        "transitive_pins": (prefix + "assert subject.LIMIT == 3\nassert subject.LIMIT == subject.OTHER\nrows=[subject.OTHER]\n", False),
        "unproved_cycle": (prefix + "assert subject.LIMIT == subject.OTHER\nrows=[subject.OTHER]\n", True),
        "default_factory": ("from scripts.deploy import defaults as subject\nassert subject.PIN == subject.Pin(limit=3)\nrows=[subject.PIN]\n", True),
        "module_identity": (prefix + "assert actual is subject.LIMIT\n", True),
        "class_value_oracle": ("from trader_domain.codes import Reason\nrows=[Reason.ERROR]\n", False),
        "uncalled_helper": (prefix + "def helper():\n    assert subject.LIMIT == 3\nrows=[subject.LIMIT]\n", True),
        "helper_local_pin": (prefix + "def helper():\n    assert subject.LIMIT == 3\n    rows=[subject.LIMIT]\n", False),
        "collected_test_pin": (prefix + "def test_pin():\n    assert subject.LIMIT == 3\nrows=[subject.LIMIT]\n", False),
        "return_before_pin": (prefix + "def test_pin():\n    return\n    assert subject.LIMIT == 3\nrows=[subject.LIMIT]\n", True),
        "test_class_constructor": (prefix + "class TestPin:\n    def __init__(self): pass\n    def test_pin(self):\n        assert subject.LIMIT == 3\nrows=[subject.LIMIT]\n", True),
        "test_class_new": (prefix + "class TestPin:\n    def __new__(cls): pass\n    def test_pin(self):\n        assert subject.LIMIT == 3\nrows=[subject.LIMIT]\n", True),
        "test_class_assigned_constructor": (prefix + "class TestPin:\n    __init__ = factory\n    def test_pin(self):\n        assert subject.LIMIT == 3\nrows=[subject.LIMIT]\n", True),
        "test_class_unknown_base": (prefix + "class TestPin(Unknown):\n    def test_pin(self):\n        assert subject.LIMIT == 3\nrows=[subject.LIMIT]\n", True),
        "test_class_object_base": (prefix + "class TestPin(object):\n    def test_pin(self):\n        assert subject.LIMIT == 3\nrows=[subject.LIMIT]\n", False),
        "test_class_disabled": (prefix + "class TestPin:\n    __test__ = False\n    def test_pin(self):\n        assert subject.LIMIT == 3\nrows=[subject.LIMIT]\n", True),
        "test_class_disabled_outside": (prefix + "class TestPin:\n    def test_pin(self):\n        assert subject.LIMIT == 3\nTestPin.__test__ = False\nrows=[subject.LIMIT]\n", True),
        "test_function_disabled": (prefix + "def test_pin():\n    assert subject.LIMIT == 3\ntest_pin.__test__ = False\nrows=[subject.LIMIT]\n", True),
        "test_method_disabled_qualified": (prefix + "class TestPin:\n    def test_pin(self):\n        assert subject.LIMIT == 3\nTestPin.test_pin.__test__ = False\nrows=[subject.LIMIT]\n", True),
        "test_method_enabled_qualified": (prefix + "class TestPin:\n    def test_pin(self):\n        assert subject.LIMIT == 3\nTestPin.test_pin.__test__ = True\nrows=[subject.LIMIT]\n", False),
        "test_module_disabled": (prefix + "__test__ = False\ndef test_pin():\n    assert subject.LIMIT == 3\nrows=[subject.LIMIT]\n", True),
        "test_module_enabled": (prefix + "__test__ = True\ndef test_pin():\n    assert subject.LIMIT == 3\nrows=[subject.LIMIT]\n", False),
        "raise_before_pin": (prefix + "def test_pin():\n    raise ValueError()\n    assert subject.LIMIT == 3\nrows=[subject.LIMIT]\n", True),
        "false_assert_before_pin": (prefix + "def test_pin():\n    assert False\n    assert subject.LIMIT == 3\nrows=[subject.LIMIT]\n", True),
        "selected_branch_stop": (prefix + "def test_pin():\n    if False:\n        pass\n    else:\n        return\n    assert subject.LIMIT == 3\nrows=[subject.LIMIT]\n", True),
        "unknown_decorator": (prefix + "@replace_test\ndef test_pin():\n    assert subject.LIMIT == 3\nrows=[subject.LIMIT]\n", True),
        "known_parametrize_pin": ("import pytest\n" + prefix + "@pytest.mark.parametrize('x', [1])\ndef test_pin(x):\n    assert subject.LIMIT == 3\nrows=[subject.LIMIT]\n", False),
        "fake_pytest_decorator": ("pytest=fake\n" + prefix + "@pytest.mark.parametrize('x', [1])\ndef test_pin(x):\n    assert subject.LIMIT == 3\nrows=[subject.LIMIT]\n", True),
        "marked_parametrize_pin": ("import pytest\n" + prefix + "@pytest.mark.parametrize('x', [pytest.param(1, marks=pytest.mark.skip)])\ndef test_pin(x):\n    assert subject.LIMIT == 3\nrows=[subject.LIMIT]\n", True),
        "skipped_test_pin": (prefix + "@pytest.mark.skip()\ndef test_pin():\n    assert subject.LIMIT == 3\nrows=[subject.LIMIT]\n", True),
        "conditional_pin": (prefix + "def test_pin():\n    if False:\n        assert subject.LIMIT == 3\nrows=[subject.LIMIT]\n", True),
        "shadowed_definition": (prefix + "EXPECTED=subject.LIMIT\ndef unrelated():\n    EXPECTED=3\nassert subject.LIMIT == EXPECTED\n", True),
        "shadowed_builtin": (prefix + "def list(x):\n    return subject.LIMIT\nassert subject.LIMIT == list([3])\n", True),
        "if_expected_disguise": (prefix + "def expected():\n    if subject.LIMIT == 3:\n        return 3\n    return 4\n", True),
        "path_literal_pin": ("from pathlib import Path\n" + prefix + "assert subject.LIB == Path('/usr/lib/x')\nrows=[subject.LIB]\n", False),
        "path_literal_join_pin": ("import pathlib\n" + prefix + "assert subject.LIB == pathlib.PurePosixPath('/usr') / 'lib'\nrows=[subject.LIB]\n", False),
        "path_computed_segment": ("from pathlib import Path\n" + prefix + "assert subject.LIB == Path(base)\nrows=[subject.LIB]\n", True),
        "path_subject_segment": ("from pathlib import Path\n" + prefix + "assert subject.LIB == Path(subject.ROOT)\nrows=[subject.LIB]\n", True),
        "path_keyword": ("from pathlib import Path\n" + prefix + "assert subject.LIB == Path('/x', strict=True)\nrows=[subject.LIB]\n", True),
        "path_unbound_name": ("" + prefix + "assert subject.LIB == Path('/usr/lib/x')\nrows=[subject.LIB]\n", True),
        "path_shadowed": ("from pathlib import Path\nPath = fake\n" + prefix + "assert subject.LIB == Path('/x')\nrows=[subject.LIB]\n", True),
        "if_result_disguise": (prefix + "def test_a():\n    if subject.LIMIT == actual:\n        result = True\n    else:\n        result = False\n    assert result\n", True),
        # (1) a constructed frozen dataclass constant, every init field written by the test.
        "constructed_full_pin": (policy + f"assert subject.DEFAULT == subject.Policy({full})\nrows=[subject.DEFAULT]\n", False),
        "constructed_local_plan": (policy + f"def test_default():\n    plan = subject.Policy({full})\n    assert plan == subject.DEFAULT\nrows=[subject.DEFAULT]\n", False),
        "constructed_positional": (policy + "assert subject.DEFAULT == subject.Policy(600, 30 * 86400, ('a', 'b'))\nrows=[subject.DEFAULT]\n", False),
        "constructed_nested": (policy + f"assert subject.DEFAULTS == (subject.Policy({full}),)\nrows=[subject.DEFAULTS]\n", False),
        "constructed_missing_field": (policy + "assert subject.DEFAULT == subject.Policy(ttl=600, days=30 * 86400)\nrows=[subject.DEFAULT]\n", True),
        "constructed_subject_defaults": (policy + "assert subject.DEFAULT == subject.Policy()\nrows=[subject.DEFAULT]\n", True),
        "constructed_subject_value": (policy + "assert subject.DEFAULT == subject.Policy(ttl=subject.TTL, days=1, hosts=('a',))\nrows=[subject.DEFAULT]\n", True),
        "constructed_spread": (policy + "assert subject.DEFAULT == subject.Policy(**values)\nrows=[subject.DEFAULT]\n", True),
        "constructed_class_from_subject": (policy + f"assert subject.DEFAULT == type(subject.DEFAULT)({full})\nrows=[subject.DEFAULT]\n", True),
        # Detection keeps its original constructor set: a subject value passed into such a
        # call is an input, as before this extension (no new finding on a GREEN carrier).
        "constructed_detection_scope_unchanged": (policy + "key = subject.Policy(ttl=subject.TTL, days=1, hosts=('a',))\n", False),
        **{f"constructed_{name.lower()}": (policy + f"assert subject.DEFAULT == subject.{name}(ttl=600)\nrows=[subject.DEFAULT]\n", True)
           for name in ("Loose", "Forced", "Assigned", "Setter", "Escaping", "Mutating", "Reflect", "LoopReflect", "GetMethod",
                        "Executing", "Dunder", "Hidden", "Described", "Rebound", "Equal", "Meta", "Patched")},
        # (2) a whole mapping constant against {literal key: literal or project class}.
        "mapping_pin": (registry + "assert dict(subject.PAIRS) == {('a', 1): subject.Alpha, ('b', 1): subject.Beta}\nrows=[subject.PAIRS]\n", False),
        "mapping_pin_imported": ("from scripts.deploy.registry import Alpha, Beta\n" + registry + "assert subject.PAIRS == {('a', 1): Alpha, ('b', 1): Beta}\nrows=[subject.PAIRS]\n", False),
        "mapping_value_from_subject": (registry + "assert dict(subject.PAIRS) == {('a', 1): subject.PAIRS['a', 1], ('b', 1): subject.Beta}\nrows=[subject.PAIRS]\n", True),
        "mapping_value_type_of": (registry + "assert dict(subject.PAIRS) == {('a', 1): type(record), ('b', 1): subject.Beta}\nrows=[subject.PAIRS]\n", True),
        "mapping_value_alias_of_subject": (registry + "ALIAS = subject.PAIRS['a', 1]\nassert dict(subject.PAIRS) == {('a', 1): ALIAS, ('b', 1): subject.Beta}\nrows=[subject.PAIRS]\n", True),
        "mapping_nonliteral_key": (registry + "assert dict(subject.PAIRS) == {key: subject.Alpha, ('b', 1): subject.Beta}\nrows=[subject.PAIRS]\n", True),
        "mapping_enum_key": ("from trader_domain.codes import Reason\n" + registry + "assert Reason.ERROR.value == 'error'\nassert dict(subject.PAIRS) == {(Reason.ERROR, 1): subject.Alpha}\nrows=[subject.PAIRS]\n", True),
        "mapping_subject_key": (registry + "assert dict(subject.PAIRS) == {subject.KEY: subject.Alpha, ('b', 1): subject.Beta}\nrows=[subject.PAIRS]\n", True),
        "mapping_rebound_class": (registry + "assert dict(subject.PAIRS) == {('a', 1): subject.Twice, ('b', 1): subject.Beta}\nrows=[subject.PAIRS]\n", True),
        "mapping_local_class": (registry + "class Alpha:\n    pass\nassert dict(subject.PAIRS) == {('a', 1): Alpha}\nrows=[subject.PAIRS]\n", True),
        "mapping_builtin_class": (registry + "assert dict(subject.PAIRS) == {('a', 1): int}\nrows=[subject.PAIRS]\n", True),
        # (3) one literal-key entry against an independent literal or project class identity.
        "entry_class_identity": (registry + "assert subject.PAIRS['a', 1] is subject.Alpha\n", False),
        "entry_pins_its_reads": ("from scripts.deploy.registry import Alpha\n" + registry + "def test_entry():\n    assert subject.PAIRS['a', 1] is Alpha\nrows=[subject.PAIRS['a', 1]]\n", False),
        "entry_literal": (prefix + "assert subject.LIMITS['a'] == 3\nrows=[subject.LIMITS['a']]\n", False),
        "entry_enum_key": ("from trader_domain.codes import Reason\n" + registry + "assert Reason.ERROR.value == 'error'\nassert subject.PAIRS[Reason.ERROR, 1] is subject.Alpha\n", False),
        "entry_type_of": (registry + "assert subject.PAIRS['a', 1] is type(record)\n", True),
        "entry_value_from_subject": (registry + "assert subject.PAIRS['a', 1] is subject.PAIRS['b', 1]\n", True),
        "entry_nonliteral_key": (registry + "assert subject.PAIRS[key, 1] is subject.Alpha\n", True),
        "entry_subject_key": (registry + "assert subject.PAIRS[subject.KEY] is subject.Alpha\n", True),
        "entry_is_not": (registry + "assert subject.PAIRS['a', 1] is not subject.Alpha\n", True),
        "entry_identity_to_value": (registry + "EXPECTED = 3\nassert subject.PAIRS['a', 1] is EXPECTED\n", True),
        "entry_rebound_class": (registry + "assert subject.PAIRS['a', 1] is subject.Twice\n", True),
        "entry_other_entry": (registry + "assert subject.PAIRS['a', 1] is subject.Alpha\nrows=[subject.PAIRS['b', 1]]\n", True),
        "entry_not_whole": (registry + "assert subject.PAIRS['a', 1] is subject.Alpha\nrows=[subject.PAIRS]\n", True),
    }
    # The pin machinery above is replayed over EVERY constant (its fixtures use generic names); the
    # financial scope of the guard itself is proved by the scope controls and mutants below.
    for name, (source, expected) in checks.items():
        got = findings(source, name, {1} if name == "added_only" else None, modules.get, in_scope=every_constant)
        if bool(got) != expected:
            raise AssertionError((name, got, expected))
    modules["trader_domain.risk_symbolic"] = (
        "from enum import Enum, StrEnum\nfrom decimal import Decimal\n"
        "MAX_LEVERAGE=3\nMAX_FEE_BPS=Decimal('5')\n"
        "class RiskBook(StrEnum):\n    PAPER='PAPER'\n    LIVE='LIVE'\n"
        "class ManageAction(StrEnum):\n    TIGHTEN_STOP='TIGHTEN_STOP'\n    CLOSE='CLOSE'\n"
        "class Numeric(Enum):\n    MAX_LEVERAGE=3\n"
        "class NumericText(StrEnum):\n    MAX_LEVERAGE='3'\n    MAX_FEE='1e3'\n    MAX_LOSS='NaN'\n    MAX_MARGIN='Infinity'\n"
        "class DecimalValue(Enum):\n    MAX_LEVERAGE=Decimal('3')\n"
        "class Custom(StrEnum):\n    TIGHTEN_STOP='TIGHTEN_STOP'\n    def __eq__(self, other):\n        return True\n"
    )
    # LEGENDARY-HOME-ROUTER-20261120 (3): the DEFAULT scope covers only financial values and hard limits.
    modules["trader_domain.brain_catalog"] = "from enum import Enum\nclass ProviderId(Enum):\n    CLAUDE_CLI = 'claude'\n"
    scoped = {
        # positive: an unpinned financial limit constant stays RED (by name, by module)
        "scope_financial_limit": (prefix + "rows = [subject.MAX_LEVERAGE]\n", True),
        "scope_single_word": (prefix + "rows = [subject.LEVERAGE]\n", True),
        "scope_plural_word": (prefix + "rows = [subject.QUANTITIES]\n", True),
        "scope_two_part_word": (prefix + "rows = [subject.DEFAULT_TAKE_PROFIT]\n", True),
        "scope_risk_module": ("from trader.risk import cash as subject\nrows = [subject.DEFAULT_BOOK]\n", True),
        "scope_domain_risk_module": ("from trader_domain.risk_book import DEFAULT_BOOK\nrows = [DEFAULT_BOOK]\n", True),
        "scope_financial_module": ("from trader_domain import exec_plan as subject\nrows = [subject.DEFAULT_ROUTE]\n", True),
        # Symbolic enum tags are not financial values, even in risk modules or STOP names.
        "scope_risk_book_row": ("from trader_domain.risk_symbolic import RiskBook\nrows=[RiskBook.PAPER]\n", False),
        "scope_risk_book_equal": ("from trader_domain.risk_symbolic import RiskBook\nassert actual == RiskBook.PAPER\n", False),
        "scope_stop_tag_membership": ("from trader_domain.risk_symbolic import ManageAction\nassert actual in (ManageAction.TIGHTEN_STOP, ManageAction.CLOSE)\n", False),
        "scope_stop_tag_serialized": ("from trader_domain.risk_symbolic import ManageAction\nrows=[ManageAction.TIGHTEN_STOP.value, ManageAction.TIGHTEN_STOP.name]\n", False),
        "scope_risk_book_param_value": ("from trader_domain.risk_symbolic import RiskBook\n@pytest.mark.parametrize('book', [RiskBook.PAPER])\ndef test_a(book):\n    assert actual == book.value\n", False),
        # A numeric enum is an amount in financial scope, including identity comparisons.
        "scope_numeric_enum_row": ("from trader_domain.risk_symbolic import Numeric\nrows=[Numeric.MAX_LEVERAGE]\n", True),
        "scope_numeric_enum_identity": ("from trader_domain.risk_symbolic import Numeric\nassert actual is Numeric.MAX_LEVERAGE\n", True),
        "scope_numeric_enum_value": ("from trader_domain.risk_symbolic import Numeric\nrows=[Numeric.MAX_LEVERAGE.value]\n", True),
        "scope_numeric_string": ("from trader_domain.risk_symbolic import NumericText\nrows=[NumericText.MAX_LEVERAGE]\n", True),
        "scope_exponent_string": ("from trader_domain.risk_symbolic import NumericText\nrows=[NumericText.MAX_FEE.value]\n", True),
        "scope_nan_string": ("from trader_domain.risk_symbolic import NumericText\nrows=[NumericText.MAX_LOSS.value]\n", True),
        "scope_infinite_string": ("from trader_domain.risk_symbolic import NumericText\nrows=[NumericText.MAX_MARGIN.value]\n", True),
        "scope_decimal_enum": ("from trader_domain.risk_symbolic import DecimalValue\nrows=[DecimalValue.MAX_LEVERAGE]\n", True),
        "scope_decimal_scalar": ("from trader_domain.risk_symbolic import MAX_FEE_BPS\nrows=[MAX_FEE_BPS]\n", True),
        "scope_custom_enum": ("from trader_domain.risk_symbolic import Custom\nrows=[Custom.TIGHTEN_STOP]\n", True),
        # an independent literal pin still clears an in-scope constant
        "scope_financial_limit_pinned": (prefix + "assert subject.MAX_LEVERAGE == 3\nrows = [subject.MAX_LEVERAGE]\n", False),
        # negative: non-financial constants are out of scope
        "scope_device_policy": ("from trader_domain import portal_devices as subject\nrows = [subject.DEFAULT_DEVICE_POLICY]\n", False),
        "scope_enum_identity_row": ("from trader_domain.brain_catalog import ProviderId\nrows = [ProviderId.CLAUDE_CLI]\n", False),
        "scope_plain_label": (prefix + "rows = [subject.DEFAULT_ROUTE]\n", False),
        "scope_whole_words_only": (prefix + "rows = [subject.ADMIN_TIMEOUT, subject.CAPTURE_DIR, subject.TERMINAL_STATES, subject.NAVIGATION_ROWS, subject.TIMEOUT_MINS]\n", False),
        # the other check of the guard is unchanged and not scoped
        "scope_size_check_kept": ("from scripts.deploy import pages as subject\nfixture = bytes(subject._page_rows())\n", True),
    }
    for name, (source, expected) in scoped.items():
        got = findings(source, name, None, modules.get)
        if bool(got) != expected:
            raise AssertionError((name, got, expected))
    # Mutants: each must flip its control, so the controls can fail.
    mutants = {
        "name rule removed": (financial_module, "scope_financial_limit"),
        "module rule removed": (financial_name, "scope_risk_module"),
        "every constant (old scope) on the device policy": (every_constant, "scope_device_policy"),
        "every constant (old scope) on a nonfinancial scalar": (every_constant, "scope_plain_label"),
        "substring words": (lambda ref: any(w in ref.rsplit(".", 1)[-1] for w in FINANCIAL_WORDS), "scope_whole_words_only"),
    }
    for label, (scope, control) in mutants.items():
        source, expected = scoped[control]
        if bool(findings(source, control, None, modules.get, in_scope=scope)) == expected:
            raise AssertionError(("mutant does not flip its control", label, control))
    return len(checks) + len(scoped) + len(mutants)


if __name__ == "__main__":
    import sys
    if sys.argv[1:] == ["--selfcheck"]:
        print("SELF-ORACLE STATIC SELFCHECK PASS", selfcheck())
    else:
        issues = [issue for name in sys.argv[1:] for issue in findings(Path(name).read_text(encoding="utf-8"), name)]
        print("\n".join(issues))
        raise SystemExit(bool(issues))
