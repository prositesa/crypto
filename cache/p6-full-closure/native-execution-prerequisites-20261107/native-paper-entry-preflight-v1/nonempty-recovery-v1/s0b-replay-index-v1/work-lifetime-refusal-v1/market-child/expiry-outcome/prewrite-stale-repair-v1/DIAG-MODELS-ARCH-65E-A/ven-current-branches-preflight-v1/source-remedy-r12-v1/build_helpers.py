"""R13 new-helper factoring in existing completions; no old method movement."""

import ast
import hashlib
import json
import textwrap
from pathlib import Path


HERE = Path(__file__).parent
changes = {}


def tree_function(tree, name):
    body = tree.body
    for part in name.split("."):
        value = next(node for node in body if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == part)
        body = value.body
    return value


def replace_lines(raw, start, end, replacement):
    lines = raw.splitlines(keepends=True)
    return "".join(lines[:start - 1]) + replacement + "".join(lines[end:])


def remove_inline(raw, name, replacement):
    node = tree_function(ast.parse(raw), name)
    start = next(item for item in node.body if isinstance(item, ast.Assign) and any(isinstance(target, ast.Name) and target.id == "segment_role" for target in item.targets))
    finish = next(item for item in node.body if isinstance(item, ast.Try) and item.lineno > start.lineno and any(isinstance(value, ast.Call) and isinstance(value.func, ast.Name) and value.func.id == "segment_current" for value in ast.walk(item)))
    return replace_lines(raw, start.lineno, finish.end_lineno, replacement)


def helper(kind, error, code, *, translator=False):
    name = "_segment_guard" if translator else "segment_operations" if kind in {"NativePaperProfileInputs", "NativePaperRecoveryOperations"} else "_segment_originals"
    return_type = "ContractVenue" if translator else "tuple[Callable[[ContractVenue], ContractVenue], Callable[[ContractVenue], MarginModel]]"
    parameter = ", segment: ContractVenue" if translator else ""
    body = '''role, getter, primitives, refusal, scope_code = self.__class__.__dict__["_segment_configuration"]
kind_of, function_kind, _tuple_kind, length_of, any_true, paired, value_error = primitives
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
current = role[0]
if (
    kind_of(current) is not function_kind
    or getter is not current
    or current.__code__ is not role[1]
    or current.__globals__ is not role[2]
    or current.__closure__ is not role[3]
    or current.__defaults__ is not role[5]
    or current.__kwdefaults__ is not role[6]
    or length_of(current.__closure__ or ()) != length_of(role[4])
    or any_true(cell.cell_contents is not value for cell, value in paired(current.__closure__ or (), role[4], strict=True))
):
    raise refusal("VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED")
try:
    guard, model = getter()
except value_error as cause:
    raise refusal("VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED") from cause
'''
    if translator:
        body = body.replace('guard, model = getter()', 'guard, _model = getter()')
        body += '''try:
    result: ContractVenue = guard(segment)
except value_error:
    raise refusal(scope_code) from None
return result
'''
    else:
        body = body.replace("refusal, scope_code =", "refusal, _scope_code =")
        body += "return guard, model\n"
    definition = "\n\n    _segment_configuration = (\n        _NATIVE_SEGMENT_SUPPLIER,\n        _native_segment_operations,\n        (type, FunctionType, tuple, len, any, zip, ValueError),\n        " + error + ",\n        " + repr(code) + ",\n    )\n\n"
    definition += f"    def {name}(self{parameter}) -> {return_type}:\n"
    definition += '        """New metadata only; original owner completion authenticates this method first."""\n'
    definition += textwrap.indent(body, "        ")
    definition += f"\n    _segment_helper_shape = (\n        {name},\n        {name}.__code__,\n        {name}.__globals__,\n        {name}.__closure__,\n        tuple(cell.cell_contents for cell in {name}.__closure__ or ()),\n        {name}.__defaults__,\n        {name}.__kwdefaults__,\n    )\n"
    return definition


specifications = (
    ("src/trader/sys/service/paper_financial_source.py", "NativePaperFinancialSource", "NativePaperFinancialSource.__init__", "NativePaperFinancialUnavailableError", "PAPER_FINANCIAL_ORIGINAL_INPUTS_REQUIRED", True),
    ("src/trader/sys/service/paper_plans.py", "NativePaperPlans", "NativePaperPlans.__init__", "NativePaperPlanUnavailableError", "PAPER_PLAN_SUPPORTED_SCOPE_REQUIRED", False),
    ("src/trader/sys/service/paper_profiles.py", "NativePaperProfileInputs", "native_usdm_paper_profile", "PaperConfigurationUnavailable", "PAPER_PROFILE_SUPPORTED_NATIVE_SOURCE_REQUIRED", False),
    ("src/trader/sys/service/paper_recovery.py", "NativePaperRecoveryOperations", "_joined_flat_census", "NativePaperRecoveryUnavailableError", "PAPER_RECOVERY_SUPPORTED_ACCOUNTING_SCOPE_REQUIRED", False),
)
for logical, owner, target, error, code, translator in specifications:
    path = HERE / "candidate" / logical
    raw = path.read_text(encoding="utf-8")
    before = hashlib.sha256(path.read_bytes()).hexdigest()
    if translator:
        original = (HERE / "original" / logical).read_text(encoding="utf-8")
        original_node = tree_function(ast.parse(original), target)
        initial = original_node.body[0]
        lines = original.splitlines(keepends=True)
        old = "".join(lines[initial.lineno - 1:initial.end_lineno])
        guarded = old.replace(
            "            or any(key.segment is not ContractVenue.USD_M for key in keys)\n",
            "            or (\n                (require_binance_segment := self._segment_guard)\n                and any(\n                    require_binance_segment(key.segment)\n                    and key.segment is not ContractVenue.USD_M\n                    for key in keys\n                )\n            )\n",
        )
        assert guarded != old
        current_node = tree_function(ast.parse(raw), target)
        end = next(node.lineno - 1 for node in current_node.body if isinstance(node, ast.If) and "FUNDING_CONSTRUCTOR_CHANGED" in ast.unparse(node))
        raw = replace_lines(raw, current_node.body[0].lineno, end, guarded)
    else:
        source = "self" if owner == "NativePaperPlans" else "inputs" if owner == "NativePaperProfileInputs" else "_NATIVE_OPERATING_RECOVERY_COMPLETION"
        indent = "        " if owner == "NativePaperPlans" else "    "
        raw = remove_inline(raw, target, indent + f"require_binance_segment, _ = {source}.{'_segment_originals' if owner == 'NativePaperPlans' else 'segment_operations'}()\n")
    class_node = tree_function(ast.parse(raw), owner)
    raw = replace_lines(raw, class_node.end_lineno + 1, class_node.end_lineno, helper(owner, error, code, translator=translator))
    if not translator:
        lines = raw.splitlines(keepends=True)
        venue_import = next(node for node in ast.parse(raw).body if isinstance(node, ast.ImportFrom) and node.module == "trader_domain.venues")
        lines.insert(venue_import.end_lineno, "from trader_domain.venues import MarginModel\n")
        raw = "".join(lines)
    if owner == "NativePaperPlans":
        old = "_PLAN_SURFACE = _surface(NativePaperPlans)"
        new = '_PLAN_SURFACE = _surface(NativePaperPlans, ("_segment_configuration", "_segment_helper_shape", "__class__"))'
        assert raw.count(old) == 1
        raw = raw.replace(old, new, 1)
    if owner in {"NativePaperFinancialSource", "NativePaperProfileInputs"}:
        factory_name = "_make_source_factory" if translator else "_make_profile_loader"
        factory = tree_function(ast.parse(raw), factory_name)
        first_nested = next(node for node in factory.body if isinstance(node, ast.FunctionDef))
        method = "_segment_guard" if translator else "segment_operations"
        binding = f'''    segment_kind = {owner}
    segment_fields = vars
    segment_shape = segment_fields(segment_kind)["_segment_helper_shape"]
    segment_configuration = segment_fields(segment_kind)["_segment_configuration"]
    segment_class = segment_fields(segment_kind).get("__class__")
    segment_any = any
    segment_paired = zip

'''
        raw = replace_lines(raw, first_nested.lineno, first_nested.lineno - 1, binding)
        factory = tree_function(ast.parse(raw), factory_name)
        nested = [node for node in factory.body if isinstance(node, ast.FunctionDef) and node.name in {"load", "check"}]
        checks = []
        for node in nested:
            condition = """segment_fields(segment_kind).get("_segment_helper_shape") is not segment_shape
or segment_fields(segment_kind).get("_segment_configuration") is not segment_configuration
or segment_fields(segment_kind).get("__class__") is not segment_class
or segment_fields(segment_kind).get("METHOD") is not segment_shape[0]
or segment_shape[0].__code__ is not segment_shape[1]
or segment_shape[0].__globals__ is not segment_shape[2]
or segment_shape[0].__closure__ is not segment_shape[3]
or segment_shape[0].__defaults__ is not segment_shape[5]
or segment_shape[0].__kwdefaults__ is not segment_shape[6]
or segment_any(cell.cell_contents is not value for cell, value in segment_paired(segment_shape[0].__closure__ or (), segment_shape[4], strict=True))""".replace("METHOD", method)
            guard = next(item for item in node.body if isinstance(item, ast.If) and ("ORIGINAL_CONSTRUCTOR_REQUIRED" in ast.unparse(item) if translator and node.name == "check" else "CONSTRUCTOR_CHANGED" in ast.unparse(item) if node.name == "load" else "ORIGINAL_SOURCE_REQUIRED" in ast.unparse(item)))
            # Preserve the original leading exact type/constructor predicate;
            # check new closed metadata before the original any/getattr dispatch.
            prefix = ast.get_source_segment(raw, guard.test)
            insertion = "(\n" + textwrap.indent(condition, "    ") + "\n)"
            if isinstance(guard.test, ast.BoolOp) and isinstance(guard.test.op, ast.Or):
                leading = ast.get_source_segment(raw, guard.test.values[0])
                rest = " or ".join(ast.get_source_segment(raw, item) for item in guard.test.values[1:])
                updated = leading + " or " + insertion + " or " + rest
            else:
                updated = prefix + " or " + insertion
            original_if = ast.get_source_segment(raw, guard)
            updated_if = original_if.replace(prefix, updated, 1)
            checks.append((guard.lineno, guard.end_lineno, textwrap.indent(updated_if, "        ") + "\n"))
        for start, end, addition in sorted(checks, reverse=True):
            raw = replace_lines(raw, start, end, addition)
        if translator:
            raw = raw.replace('("__getattribute__", "__getattr__", "__new__", "__setattr__", "__delattr__")', '("__getattribute__", "__getattr__", "__new__", "__setattr__", "__delattr__", "__class__")', 1)
    ast.parse(raw)
    path.write_text(raw, encoding="utf-8", newline="")
    changes[logical] = {"before_sha256": before, "after_sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "existing_anchor": "_make_source_factory/load" if translator else "_PLAN_SURFACE.check" if owner == "NativePaperPlans" else "_make_profile_loader/_CHECK" if owner == "NativePaperProfileInputs" else "Store existing NativePaperRecoveryOperations declared class census", "original_public_qualified_scope": target, "original_wait_unmoved": True, "new_helper_only": True, "status": "WIP_STATIC_AND_CAUSAL_CONTROLS_PENDING"}
(HERE / "HELPER_FACTORING_WIP.json").write_text(json.dumps(changes, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"files": len(changes), "status": "CONCRETE_HELPERS_IN_EXISTING_COMPLETIONS_WIP", "no_suppressions_or_old_method_movement": True}, ensure_ascii=True))
