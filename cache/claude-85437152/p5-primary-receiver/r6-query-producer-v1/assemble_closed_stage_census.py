"""Bind the actual original census body to its defining auth/supplier closure."""

original = node_text(store, ["PaperRepository", "_native_primary_stage_debts"])
header, body = original.split("\n", 1)
header = header.replace("(self,", "(self: PaperRepository,")
body = body.replace("_primary_reservation_originals()", "authenticate()")
body = body.replace("_primary_unknown_reservation(", "supplied(")
factory = '''def _make_primary_stage_census() -> Callable[..., tuple[tuple[PaperPrimaryEffectDebt, ...], tuple[DispatchKey, ...]]]:
    """One defining method closure, not caller registration or a borrowed resolver."""
    authenticate, supplied = _primary_reservation_originals, _primary_unknown_reservation
    kind_of, paired, any_true, error_kind, function_kind = type, zip, any, RepositoryError, FunctionType
    roles = tuple(
        (fn, fn.__code__, fn.__globals__, fn.__closure__,
         tuple(cell.cell_contents for cell in fn.__closure__ or ()), fn.__defaults__, fn.__kwdefaults__)
        for fn in (authenticate, supplied)
    )

'''
check = '''        for fn, code, scope, closure, cells, defaults, keywords in roles:
            if (
                kind_of(fn) is not function_kind or fn.__code__ is not code or fn.__globals__ is not scope
                or fn.__closure__ is not closure or fn.__defaults__ is not defaults or fn.__kwdefaults__ is not keywords
                or any_true(cell.cell_contents is not value for cell, value in paired(closure or (), cells, strict=True))
            ):
                raise error_kind("PAPER_PRIMARY_QUERY_ORIGINAL_RESERVATION_SUPPLIER_REQUIRED")
'''
factory += header + "\n" + check + body + "\n    return _native_primary_stage_debts\n\n\n"
store = once(store, original, "    _native_primary_stage_debts = _make_primary_stage_census()\n")
supplier_text = (E / "query_unknown_supplier.py.txt").read_text(encoding="utf-8")
store = once(store, supplier_text, "")
store = once(store, "\n\nclass PaperRepository:\n", "\n\n" + supplier_text + factory + "class PaperRepository:\n")

# These exact three query roles carry defaults as well as code/cells. Existing
# foreign roles retain their original tuple grammar and strict checks.
capture = '''        elif name in {"_native_primary_stage_debts", "_primary_reservation_originals", "_primary_unknown_reservation"}:
            closure = operation.__closure__
            if closure is None:
                raise InvalidCommit("PAPER_PRIMARY_QUERY_ORIGINAL_CENSUS_CLOSURE_REQUIRED")
            code = (code, closure, tuple(cell.cell_contents for cell in closure), operation.__defaults__, operation.__kwdefaults__)
'''
marker = '        elif name in {\n            "_native_system_context",\n'
native = once(native, marker, capture + marker)
current = '''            elif name in {"_native_primary_stage_debts", "_primary_reservation_originals", "_primary_unknown_reservation"}:
                if type(operation) is not FunctionType or type(code) is not tuple or len(code) != len(("code", "closure", "cells", "defaults", "keywords")):
                    raise InvalidCommit("PAPER_PRIMARY_QUERY_ORIGINAL_CENSUS_CLOSURE_REQUIRED")
                original_code, original_closure, contents, defaults, keywords = code
                if (
                    operation.__closure__ is not original_closure
                    or operation.__defaults__ is not defaults or operation.__kwdefaults__ is not keywords
                    or type(contents) is not tuple or len(contents) != len(original_closure or ())
                    or any(cell.cell_contents is not value for cell, value in zip(original_closure or (), contents, strict=True))
                ):
                    raise InvalidCommit("PAPER_PRIMARY_QUERY_ORIGINAL_CENSUS_CLOSURE_REQUIRED")
'''
marker = '            elif name in {\n                "_native_system_context",\n'
native = once(native, marker, current + marker)
native = once(native, "    def canonical(self, *, current: bool = True) -> None:\n", "    def canonical(self, *, current: bool = True) -> None:  # noqa: C901, PLR0912 -- Preserve existing foreign fences plus the finite query closure/default roles.\n")
outputs.update({np_name:native,store_name:store})
