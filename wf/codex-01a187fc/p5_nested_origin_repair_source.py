from pathlib import Path
import ast
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-quality-copy-baseline'
P = W / 'src/trader_domain/market_source.py'
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
base = subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'show', '3bd64d42e0147cd92269b4f8872df09995c22b68:src/trader_domain/market_source.py'], cwd=W, env=env).decode('utf-8')
text = P.read_text(encoding='utf-8')
tree, old_tree = ast.parse(text), ast.parse(base)
def named(tree, name):
    values = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == name or isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == name for t in n.targets)]
    assert len(values) == 1, name
    return values[0]
def segment(text, node):
    return ''.join(text.splitlines(keepends=True)[node.lineno - 1:node.end_lineno])
original_clone = segment(base, named(old_tree, '_clone'))
new_factory = '''def _complete_nested_market_clone() -> Callable[[object], object]:
    original = _clone
    generic_role = _checked_market_function_role(None, original)[1:]
    groups = (
        (OwnedSession, SessionState),
        (OwnedSeries, InstrumentKey, Candle, CandleGap, SeriesFacts, OwnedContractPrice),
    )
    tuple(get_type_hints(kind) for group in groups for kind in group)
    definitions = tuple(
        tuple(_checked_market_class_definition(cast("Any", kind)) for kind in group)
        for group in groups
    )
    shared = (
        ("_require_checked_market_class", _require_checked_market_class),
        ("_typed", _typed),
        ("_checked_fields", _checked_fields),
        ("fields", fields),
        ("get_type_hints", get_type_hints),
        (None, _CheckedValue.__post_init__),
    )
    roles = tuple(
        tuple(
            _checked_market_function_role(binding, function)
            for binding, function in (
                *shared,
                *((None, vars(kind)["__init__"]) for kind in group),
                *(
                    (None, vars(kind)["__post_init__"])
                    for kind in group
                    if "__post_init__" in vars(kind)
                ),
            )
        )
        for group in groups
    )
    bindings = tuple(tuple((kind.__name__, kind) for kind in group) for group in groups)
    namespace = globals()
    require_class = _require_checked_market_class

    def clone(value: object) -> object:
        # The original generic body is captured at this defining completion,
        # independently of any later module alias or caller-supplied witness.
        function, code, home, cells, contents, defaults, kwdefaults, kwitems = generic_role
        if (
            namespace.get("_clone") is not clone
            or original is not function
            or type(function) is not FunctionType
            or function.__code__ is not code
            or function.__globals__ is not home
            or function.__closure__ is not cells
            or len(function.__closure__ or ()) != len(contents)
            or any(
                cell.cell_contents is not retained
                for cell, retained in zip(function.__closure__ or (), contents, strict=True)
            )
            or function.__defaults__ is not defaults
            or function.__kwdefaults__ is not kwdefaults
            or any(type(name) is not str for name in function.__kwdefaults__ or {})
            or len(function.__kwdefaults__ or {}) != len(kwitems)
            or any(
                (function.__kwdefaults__ or {}).get(name) is not retained
                for name, retained in kwitems
            )
        ):
            raise TypeError("the defining original market clone is required")
        kind = type(value)
        if kind is groups[0][0]:
            index = 0
        elif kind is groups[1][0]:
            index = 1
        else:
            return original(value)
        if any(namespace.get(name) is not retained for name, retained in bindings[index]):
            raise TypeError("the exact original nested market value is required")
        for binding, function, code, home, cells, contents, defaults, kwdefaults, kwitems in roles[
            index
        ]:
            if (
                type(function) is not FunctionType
                or function.__code__ is not code
                or function.__globals__ is not home
                or function.__closure__ is not cells
                or len(function.__closure__ or ()) != len(contents)
                or any(
                    cell.cell_contents is not retained
                    for cell, retained in zip(function.__closure__ or (), contents, strict=True)
                )
                or function.__defaults__ is not defaults
                or function.__kwdefaults__ is not kwdefaults
                or any(type(name) is not str for name in function.__kwdefaults__ or {})
                or len(function.__kwdefaults__ or {}) != len(kwitems)
                or any(
                    (function.__kwdefaults__ or {}).get(name) is not retained
                    for name, retained in kwitems
                )
                or (binding is not None and namespace.get(binding) is not function)
            ):
                raise TypeError("the original nested market constructor is required")
        for definition in definitions[index]:
            require_class(definition)
        try:
            raw = {item.name: getattr(value, item.name) for item in fields(kind)}
        except AttributeError as error:
            raise ValueError("an original declared dataclass field is missing") from error
        return cast("Callable[..., object]", kind)(**raw)

    return clone


# Complete the fixed entry before any old checked/row/quality roles capture it.
# The original generic function body above stays unchanged and remains private
# in the entry's defining closure; there is no globally dispatched copier pair.
_clone = _complete_nested_market_clone()


_CONTRACT_VALUE_ROLES = tuple(
    (name, *_checked_market_function_role(None, operation)[1:])
    for name in (
        "_copy_market_value",
        "_clone",
        "_typed",
        "_checked_fields",
        "_series_with_contract_price",
    )
    for operation in (cast("FunctionType", globals()[name]),)
)


_CHECKED_MARKET_COPY = _make_checked_market_copy()
'''
replacements = [
    (named(tree, '_clone'), original_clone),
    (named(tree, '_CONTRACT_VALUE_ROLES'), ''),
    (named(tree, '_CHECKED_MARKET_COPY'), ''),
    (named(tree, '_make_checked_nested_market_copy'), new_factory),
    (named(tree, '_CHECKED_NESTED_MARKET_COPY'), ''),
]
lines = text.splitlines(keepends=True)
for node, replacement in sorted(replacements, key=lambda pair: pair[0].lineno, reverse=True):
    lines[node.lineno - 1:node.end_lineno] = [replacement]
updated = ''.join(lines)
ast.parse(updated)
updated_clone = [n for n in ast.parse(updated).body if isinstance(n, ast.FunctionDef) and n.name == '_clone']
assert len(updated_clone) == 1
assert ast.dump(updated_clone[0], include_attributes=False) == ast.dump(named(old_tree, '_clone'), include_attributes=False)
P.write_text(updated, encoding='utf-8', newline='\n')
page = W / 'tests/unit/service/test_native_paper_order_records.py'
page_text = page.read_text(encoding='utf-8')
assert page_text.count('(_SourceOperations, "_complete", 828, "PAGE_PUBLISH", 0)') == 1
page.write_text(page_text.replace('(_SourceOperations, "_complete", 828, "PAGE_PUBLISH", 0)', '(_SourceOperations, "_complete", 803, "PAGE_PUBLISH", 0)'), encoding='utf-8', newline='\n')
