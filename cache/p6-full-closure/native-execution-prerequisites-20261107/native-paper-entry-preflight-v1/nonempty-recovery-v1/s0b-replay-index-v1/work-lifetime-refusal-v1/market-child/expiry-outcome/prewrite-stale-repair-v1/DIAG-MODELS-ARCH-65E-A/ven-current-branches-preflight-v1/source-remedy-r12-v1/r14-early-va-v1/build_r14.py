"""Exact R14 cache20: finite VA metadata and the four already-new PAPER helpers."""

import ast
import hashlib
import json
import textwrap
from pathlib import Path


HERE = Path(__file__).parent
PRIOR = HERE.parent
ROOT = Path("//?/C:/Users/NSDAA/CRYPTO")
WORK = ROOT / ".claude/worktrees/wf_716d3a0b-6d1-1"
claim_path = ROOT / ".cache/claude-85437152/p5-primary-receiver/root-takeover-20261113/P5_R14_VEN_EARLY_VA_AMENDMENT.json"
claim_raw = claim_path.read_bytes()
assert hashlib.sha256(claim_raw).hexdigest() == "d34c87293b72f5cdd344a624c8b9007eb7c1bba78b1a77208231e1394a1b4788"
claim = json.loads(claim_raw.decode("utf-8"))
freeze_raw = (PRIOR / "PRETYPE_FREEZE.json").read_bytes()
assert hashlib.sha256(freeze_raw).hexdigest() == claim["prior_freeze19_sha256"]
freeze = json.loads(freeze_raw.decode("utf-8"))
for logical, expected in freeze["candidate_sha256"].items():
    raw = (PRIOR / "delivery" / logical).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == expected
    assert (WORK / logical).read_bytes() == (PRIOR / "original" / logical).read_bytes()
    for area, value in (("candidate", raw), ("original", (PRIOR / "original" / logical).read_bytes())):
        path = HERE / area / logical
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists():
            assert path.read_bytes() == value, (logical, "do not overwrite a later candidate")
        else:
            path.write_bytes(value)
logical = "src/trader/admin/ctl/virtual_account.py"
raw = (WORK / logical).read_bytes()
assert hashlib.sha256(raw).hexdigest() == claim["additional_file_before"][logical]
path = HERE / "original" / logical
path.parent.mkdir(parents=True, exist_ok=True)
if path.exists():
    assert path.read_bytes() == raw
else:
    path.write_bytes(raw)
source = raw.decode("utf-8")


def node_at(raw, name):
    body = ast.parse(raw).body
    for part in name.split("."):
        found = next(n for n in body if isinstance(n, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == part)
        body = found.body
    return found


def replace_span(raw, start, end, value):
    rows = raw.splitlines(keepends=True)
    return "".join(rows[:start - 1]) + value + "".join(rows[end:])


# The existing owner snapshots the actual guard row before any later consumer import.
early = '''


type _PaperSegmentFunction = tuple[FunctionType, CodeType, dict[str, object], tuple[CellType, ...] | None, tuple[object, ...], tuple[object, ...] | None, dict[str, object] | None]

_paper_segment_rows = tuple(
    row for row in _NATIVE_GLOBALS
    if row[0] is _paper_config_module.__dict__ and row[1] == "require_binance_segment"
)
if len(_paper_segment_rows) != 1 or any(
    type(operation) is not FunctionType
    for operation in (
        _paper_segment_rows[0][2],
        _venues_module._native_segment_operations,
        _original_native_functions,
        _original_ordering_fields,
    )
):
    raise PaperConfigurationUnavailable("native original segment dependencies required")
_paper_segment_home = globals()
_paper_segment_builtins = _original_native_functions.__builtins__
_PAPER_SEGMENT_EARLY = (
    tuple(
        (operation, operation.__code__, operation.__globals__, operation.__closure__, tuple(cell.cell_contents for cell in operation.__closure__ or ()), operation.__defaults__, operation.__kwdefaults__)
        for operation in (
            _paper_segment_rows[0][2],
            _venues_module._native_segment_operations,
            _original_native_functions,
            _original_ordering_fields,
        )
        if isinstance(operation, FunctionType)
    ),
    _venues_module._NATIVE_SEGMENT_SUPPLIER,
    _venues_module.__dict__,
    _paper_segment_home,
    tuple(
        (scope, name, scope.get(name, _NATIVE_ABSENT))
        for scope, names in (
            (_paper_segment_home, ("globals", "type", "any", "object", "len", "zip", "FunctionType", "PaperConfigurationUnavailable", "_NATIVE_ABSENT")),
            (_paper_segment_builtins, ("globals", "type", "any", "object", "len", "zip")),
        )
        for name in names
    ),
    _paper_segment_rows[0],
    _NATIVE_ABSENT,
)
del _paper_segment_rows, _paper_segment_home, _paper_segment_builtins
'''
function = node_at(source, "_original_native_functions")
source = replace_span(source, function.end_lineno + 1, function.end_lineno, early)
# Preserve the existing tuple3/tuple2 interfaces. No new callable checking API.
old = '''        if globals().get(name, _NATIVE_ABSENT) is not expected:
            raise PaperConfigurationUnavailable("native configuration invocation changed")
'''
new = '''        if globals().get(name, _NATIVE_ABSENT) is not expected or (
            name == "_PAPER_SEGMENT_ROOT"
            and (
                _PAPER_SEGMENT_ROOT[0] is not _PAPER_SEGMENT_EARLY
                or _PAPER_SEGMENT_ROOT[0][2].get("_NATIVE_SEGMENT_SUPPLIER") is not _PAPER_SEGMENT_ROOT[0][1]
                or _PAPER_SEGMENT_ROOT[0][2].get("_native_segment_operations") is not _PAPER_SEGMENT_ROOT[0][0][1][0]
                or _PAPER_SEGMENT_ROOT[0][3].get("_original_native_functions") is not _PAPER_SEGMENT_ROOT[0][0][2][0]
                or _PAPER_SEGMENT_ROOT[0][3].get("_original_ordering_fields") is not _PAPER_SEGMENT_ROOT[0][0][3][0]
                or _PAPER_SEGMENT_ROOT[0][0][0][0] is not _PAPER_SEGMENT_ROOT[0][5][2]
                or any(
                    type(operation) is not FunctionType
                    or operation.__code__ is not code
                    or operation.__globals__ is not scope
                    or operation.__closure__ is not cells
                    or operation.__defaults__ is not defaults
                    or operation.__kwdefaults__ is not keywords
                    or len(operation.__closure__ or ()) != len(values)
                    or any(cell.cell_contents is not value for cell, value in zip(operation.__closure__ or (), values, strict=True))
                    for operation, code, scope, cells, values, defaults, keywords in _PAPER_SEGMENT_ROOT[0][0]
                )
                or any(scope.get(key, _PAPER_SEGMENT_ROOT[0][6]) is not value for scope, key, value in (*_PAPER_SEGMENT_ROOT[0][4], *_PAPER_SEGMENT_ROOT[1]))
            )
        ):
            raise PaperConfigurationUnavailable("native configuration invocation changed")
'''
assert source.count(old) == 1
source = source.replace(old, new, 1)
# The already-existing held wrapper captures the checker metadata at real VA
# class construction, before the later native consumer is imported.
old = '''    check = _original_native_functions

    def held(*args: P.args, **kwargs: P.kwargs) -> R:
        check()
'''
new = '''    check = _original_native_functions
    check_shape = _PAPER_SEGMENT_EARLY[0][2]
    original_check = check_shape[0]
    primitive_bindings = _PAPER_SEGMENT_EARLY[4]
    absent = _PAPER_SEGMENT_EARLY[6]
    kind_of, function_kind, length_of, any_true, paired, error = type, FunctionType, len, any, zip, PaperConfigurationUnavailable

    def held(*args: P.args, **kwargs: P.kwargs) -> R:
        if (
            kind_of(check) is not function_kind
            or check is not check_shape[0]
            or original_check.__code__ is not check_shape[1]
            or original_check.__globals__ is not check_shape[2]
            or original_check.__closure__ is not check_shape[3]
            or original_check.__defaults__ is not check_shape[5]
            or original_check.__kwdefaults__ is not check_shape[6]
            or length_of(original_check.__closure__ or ()) != length_of(check_shape[4])
            or any_true(cell.cell_contents is not value for cell, value in paired(original_check.__closure__ or (), check_shape[4], strict=True))
            or any_true(scope.get(name, absent) is not value for scope, name, value in primitive_bindings)
        ):
            raise error("native original configuration checker changed")
        check()
'''
assert source.count(old) == 1
source = source.replace(old, new, 1)
table = next(n for n in ast.parse(source).body if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "_LOCAL_FUNCTIONS" for t in n.targets))
late = '''

_PAPER_SEGMENT_ROOT = (
    _PAPER_SEGMENT_EARLY,
    tuple(
        (_PAPER_SEGMENT_EARLY[3], name, _PAPER_SEGMENT_EARLY[3][name])
        for name in (
            "_NATIVE_METHODS", "_NATIVE_DISPATCH", "_NATIVE_KEY_FIELDS", "_NATIVE_GLOBALS",
            "_LOCAL_METHODS", "_LOCAL_DISPATCH", "_original_ordering_fields",
            "_NATIVE_ORDERING_FIELDS", "LimitOrdering", "MemberDescriptorType",
        )
    ),
)
_LOCAL_FUNCTIONS += (
    ("_PAPER_SEGMENT_EARLY", _PAPER_SEGMENT_EARLY),
    ("_PAPER_SEGMENT_ROOT", _PAPER_SEGMENT_ROOT),
)
'''
source = replace_span(source, table.end_lineno + 1, table.end_lineno, late)
first = next(n for n in ast.parse(source).body if isinstance(n, (ast.Import, ast.ImportFrom)))
source = replace_span(source, first.lineno, first.lineno - 1, "from types import CellType, CodeType\nfrom trader_domain import venues as _venues_module\n")
ast.parse(source)
path = HERE / "candidate" / logical
path.parent.mkdir(parents=True, exist_ok=True)
path.write_text(source, encoding="utf-8", newline="")


def paper_helper(name, translator):
    body = '''root, local_table, global_table, primitives, refusal, scope_code, root_error = self.__class__.__dict__["_segment_configuration"]
kind_of, function_kind, tuple_kind, dict_kind, str_kind, length_of, any_true, paired, value_error = primitives
own_role = self.__class__.__dict__["_segment_helper_shape"]
operation = own_role[0]
if (
    operation.__code__ is not own_role[1]
    or operation.__globals__ is not own_role[2]
    or operation.__closure__ is not own_role[3]
    or operation.__defaults__ is not own_role[5]
    or operation.__kwdefaults__ is not own_role[6]
    or any_true(cell.cell_contents is not value for cell, value in paired(operation.__closure__ or (), own_role[4], strict=True))
):
    raise refusal("VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED")
root_size, early_size, role_size, roles_size, binding_size = 2, 7, 7, 4, 3
if (
    kind_of(root) is not tuple_kind or length_of(root) != root_size
    or kind_of(root[0]) is not tuple_kind or length_of(root[0]) != early_size
    or kind_of(root[0][0]) is not tuple_kind or length_of(root[0][0]) != roles_size
    or any_true(kind_of(role) is not tuple_kind or length_of(role) != role_size or kind_of(role[0]) is not function_kind for role in root[0][0])
    or kind_of(root[0][2]) is not dict_kind or kind_of(root[0][3]) is not dict_kind
    or kind_of(root[0][4]) is not tuple_kind or kind_of(root[1]) is not tuple_kind
    or any_true(kind_of(binding) is not tuple_kind or length_of(binding) != binding_size or kind_of(binding[0]) is not dict_kind or kind_of(binding[1]) is not str_kind for binding in (*root[0][4], *root[1]))
):
    raise refusal("VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED")
early, bindings = root
roles, declared, defining_scope, home, primitive_bindings, guard_row, absent = early
if (
    home.get("_PAPER_SEGMENT_EARLY") is not early
    or home.get("_PAPER_SEGMENT_ROOT") is not root
    or home.get("_LOCAL_FUNCTIONS") is not local_table
    or home.get("_NATIVE_GLOBALS") is not global_table
    or not any_true(row is guard_row for row in global_table)
    or roles[0][0] is not guard_row[2]
    or defining_scope.get("_NATIVE_SEGMENT_SUPPLIER") is not declared
    or defining_scope.get("_native_segment_operations") is not roles[1][0]
    or home.get("_original_native_functions") is not roles[2][0]
    or home.get("_original_ordering_fields") is not roles[3][0]
    or any_true(scope.get(key, absent) is not value for scope, key, value in (*primitive_bindings, *bindings))
    or any_true(
        current.__code__ is not code or current.__globals__ is not scope
        or current.__closure__ is not cells or current.__defaults__ is not defaults
        or current.__kwdefaults__ is not keywords
        or length_of(current.__closure__ or ()) != length_of(values)
        or any_true(cell.cell_contents is not value for cell, value in paired(current.__closure__ or (), values, strict=True))
        for current, code, scope, cells, values, defaults, keywords in roles
    )
):
    raise refusal("VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED")
check, getter = roles[2][0], roles[1][0]
try:
    check()
    guard, model = getter()
except (value_error, root_error) as cause:
    raise refusal("VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED") from cause
if guard is not roles[0][0]:
    raise refusal("VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED")
'''
    if translator:
        body = body.replace("guard, model = getter()", "guard, _model = getter()")
        body += '''try:
    result: ContractVenue = guard(segment)
except value_error:
    raise refusal(scope_code) from None
return result
'''
    else:
        body = body.replace("refusal, scope_code, root_error =", "refusal, _scope_code, root_error =")
        body += "return guard, model\n"
    parameter = ", segment: ContractVenue" if translator else ""
    result = "ContractVenue" if translator else "tuple[Callable[[ContractVenue], ContractVenue], Callable[[ContractVenue], MarginModel]]"
    return f"    def {name}(self{parameter}) -> {result}:\n" + '        """Delegate only the earlier original guard held by the existing VA owner."""\n' + textwrap.indent(body, "        ")


targets = (
    ("paper_financial_source.py", "NativePaperFinancialSource", "_segment_guard", True),
    ("paper_plans.py", "NativePaperPlans", "_segment_originals", False),
    ("paper_profiles.py", "NativePaperProfileInputs", "segment_operations", False),
    ("paper_recovery.py", "NativePaperRecoveryOperations", "segment_operations", False),
)
for filename, owner, helper_name, translator in targets:
    path = HERE / "candidate/src/trader/sys/service" / filename
    text = path.read_text(encoding="utf-8")
    helper = node_at(text, owner + "." + helper_name)
    text = replace_span(text, helper.lineno, helper.end_lineno, paper_helper(helper_name, translator))
    cls = node_at(text, owner)
    config = next(n for n in cls.body if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "_segment_configuration" for t in n.targets))
    # Preserve captured exact old scope error class/string from the prior helper.
    old = config.value
    error, scope = ast.unparse(old.elts[3]), ast.unparse(old.elts[4])
    new = f'''    _segment_configuration = (
        tuple(expected for name, expected in _SEGMENT_LOCAL_FUNCTIONS if name == "_PAPER_SEGMENT_ROOT")[0],
        _SEGMENT_LOCAL_FUNCTIONS,
        _SEGMENT_NATIVE_GLOBALS,
        (type, FunctionType, tuple, dict, str, len, any, zip, ValueError),
        {error},
        {scope},
        PaperConfigurationUnavailable,
    )
'''
    text = replace_span(text, config.lineno, config.end_lineno, new)
    # Remove ONLY prior added getter import(s), not original vocabulary bindings.
    tree = ast.parse(text)
    changes = []
    for item in tree.body:
        if isinstance(item, ast.ImportFrom) and item.module == "trader_domain.venues":
            kept = [n for n in item.names if n.name not in {"_NATIVE_SEGMENT_SUPPLIER", "_native_segment_operations"}]
            if len(kept) != len(item.names):
                value = "from trader_domain.venues import " + ", ".join(n.name + (" as " + n.asname if n.asname else "") for n in kept) + "\n" if kept else ""
                changes.append((item.lineno, item.end_lineno, value))
    for a, b, value in reversed(changes):
        text = replace_span(text, a, b, value)
    imports = '''from trader.admin.ctl.virtual_account import _LOCAL_FUNCTIONS as _SEGMENT_LOCAL_FUNCTIONS
from trader.admin.ctl.virtual_account import _NATIVE_GLOBALS as _SEGMENT_NATIVE_GLOBALS
'''
    if not any(isinstance(n, ast.ImportFrom) and n.module == "trader.risk.paper_config" and any(alias.name == "PaperConfigurationUnavailable" for alias in n.names) for n in ast.parse(text).body):
        imports += "from trader.risk.paper_config import PaperConfigurationUnavailable\n"
    first = next(n for n in ast.parse(text).body if isinstance(n, (ast.Import, ast.ImportFrom)) and not (isinstance(n, ast.ImportFrom) and n.module == "__future__"))
    text = replace_span(text, first.lineno, first.lineno - 1, imports)
    if translator:
        old = "                    require_binance_segment(key.segment) and key.segment is not ContractVenue.USD_M\n"
        new = "                    (\n                        require_binance_segment(key.segment),\n                        key.segment is not ContractVenue.USD_M,\n                    )[1]\n"
        assert text.count(old) == 1
        text = text.replace(old, new, 1)
    ast.parse(text)
    path.write_text(text, encoding="utf-8", newline="")

files = {path.relative_to(HERE / "candidate").as_posix(): hashlib.sha256(path.read_bytes()).hexdigest() for path in (HERE / "candidate").rglob("*.py")}
(HERE / "BUILD_WIP.json").write_text(json.dumps({"claim": hashlib.sha256(claim_raw).hexdigest(), "prior19_immutable": claim["prior_freeze19_sha256"], "candidate20": files, "new_callable_API": False, "old_tables_ABI": {"NativeGlobals": 3, "LocalFunctions": 2}, "runtime": "UNRUN", "status": "WIP_STATIC_TYPED_CAUSAL_REVIEW_PENDING"}, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"files": len(files), "scope": "VA1+NEW4+ordered_guard_identity", "status": "WIP_NOT_QUALIFIED", "runtime": "UNRUN"}))
