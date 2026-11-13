"""Candidate-only defining metadata for the two existing segment operations."""

import ast
import hashlib
import json
from pathlib import Path


ROOT = Path("//?/C:/Users/NSDAA/CRYPTO")
WORK = ROOT / ".claude/worktrees/wf_716d3a0b-6d1-1"
HERE = Path(__file__).parent
CLAIM = ROOT / ".cache/claude-85437152/p5-primary-receiver/root-takeover-20261113/P5_R12_VEN_SUPPLIER_HYG_CLOCK_LEASE.json"
claim_raw = CLAIM.read_bytes()
assert hashlib.sha256(claim_raw).hexdigest() == "c0a5568953cf4d84b83ed3c4e233df325554aea1a9cc1962e6c8b1487edfb7d8"
claim = json.loads(claim_raw.decode("utf-8"))
for name in claim["VEN_supplier_dependency"]["files"]:
    raw = (WORK / name).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == claim["before_sha256"][name]
    original = HERE / "original" / name
    original.parent.mkdir(parents=True, exist_ok=True)
    if original.exists():
        assert original.read_bytes() == raw
    else:
        original.write_bytes(raw)

logical = "src/trader_domain/venues.py"
original = (HERE / "original" / logical).read_text(encoding="utf-8")
candidate = original.replace("from collections.abc import Mapping", "from collections.abc import Callable, Mapping", 1)
assert candidate != original
candidate = candidate.replace("from types import MappingProxyType", "from types import CellType, CodeType, FunctionType, MappingProxyType", 1)
addition = '''


type _SegmentSupplierMetadata = tuple[FunctionType, CodeType, dict[str, object], tuple[CellType, ...] | None, tuple[object, ...], tuple[object, ...] | None, dict[str, object] | None]


type _NativeSegmentEnumShape = tuple[type[object], tuple[type[object], ...], tuple[tuple[type[object], str, object], ...]]
type _NativeSegmentMemberShape = tuple[object, tuple[tuple[str, object], ...]]


def _native_segment_enum_snapshot() -> tuple[tuple[_NativeSegmentEnumShape, ...], tuple[_SegmentSupplierMetadata, ...], object]:
    """Snapshot only enum slots/property functions consumed by the existing vocabulary."""
    class_field = type.__getattribute__
    missing = object()
    names = ("__getattribute__", "__getattr__", "__instancecheck__", "__get__", "__set__", "__delete__", "__hash__", "__eq__", "__ne__", "__dict__", "value")
    enums = tuple((kind, class_field(kind, "__mro__"), tuple((base, name, class_field(base, "__dict__").get(name, missing)) for base in (*class_field(kind, "__mro__"), *class_field(type(kind), "__mro__")) for name in (*names, *(kind.__members__ if base is kind and kind in (ContractVenue, VenueId, MarginModel) else ())))) for kind in (ContractVenue, VenueId, MarginModel, EnumProperty, DynamicClassAttribute))
    functions = tuple((operation, operation.__code__, operation.__globals__, operation.__closure__, tuple(cell.cell_contents for cell in operation.__closure__ or ()), operation.__defaults__, operation.__kwdefaults__) for _kind, _mro, fields in enums for _base, _name, value in fields for operation in (value.fget if isinstance(value, (property, DynamicClassAttribute)) else value,) if type(operation) is FunctionType)
    return enums, functions, missing


def _native_segment_member_snapshot(descriptors: tuple[DynamicClassAttribute, ...]) -> tuple[tuple[_NativeSegmentMemberShape, ...], object]:
    own_field = object.__getattribute__
    missing = object()
    members = tuple((member, tuple((name, own_field(member, "__dict__").get(name, missing)) for name in ("_value_", "_name_", "__objclass__"))) for kind in (ContractVenue, VenueId, MarginModel) for member in kind)
    members += tuple((descriptor, tuple((name, own_field(descriptor, "__dict__").get(name, missing)) for name in ("fget", "fset", "fdel", "member", "_attr_type", "_cls_type", "name", "clsname"))) for descriptor in descriptors)
    return members, missing


def _complete_native_segment_enum_checks(
    enum_snapshot: tuple[tuple[_NativeSegmentEnumShape, ...], tuple[_SegmentSupplierMetadata, ...], object],
    member_snapshot: Callable[[tuple[DynamicClassAttribute, ...]], tuple[tuple[_NativeSegmentMemberShape, ...], object]],
) -> Callable[[], None]:
    enums, functions, absent_slot = enum_snapshot
    descriptors = tuple(value for _kind, _mro, fields in enums for _base, _name, value in fields if isinstance(value, DynamicClassAttribute))
    members, absent_member = member_snapshot(descriptors)
    class_field, own_field = type.__getattribute__, object.__getattribute__
    length_of, pairwise, every = len, zip, all
    error = ValueError

    def check() -> None:
        for operation, code, scope, cells, values, defaults, keyword_defaults in functions:
            if operation.__code__ is not code or operation.__globals__ is not scope or operation.__closure__ is not cells or operation.__defaults__ is not defaults or operation.__kwdefaults__ is not keyword_defaults or length_of(operation.__closure__ or ()) != length_of(values) or not every(cell.cell_contents is value for cell, value in pairwise(operation.__closure__ or (), values, strict=True)):
                raise error("VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED")
        for kind, mro, fields in enums:
            if class_field(kind, "__mro__") is not mro or not every(class_field(base, "__dict__").get(name, absent_slot) is value for base, name, value in fields):
                raise error("VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED")
        for member, fields in members:
            if not every(own_field(member, "__dict__").get(name, absent_member) is value for name, value in fields):
                raise error("VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED")

    return check


def _complete_native_segment_supplier(enum_check: Callable[[], None]) -> tuple[_SegmentSupplierMetadata, Callable[[], tuple[Callable[[ContractVenue], ContractVenue], Callable[[ContractVenue], MarginModel]]]]:
    """Retain only the existing guard/model and their actually consumed operands."""
    home = globals()
    kind_of, function_kind = type, FunctionType
    length_of, pairwise, every = len, zip, all
    error = ValueError
    missing = object()
    functions = tuple(
        (name, operation, operation.__code__, operation.__globals__, operation.__closure__, tuple(cell.cell_contents for cell in operation.__closure__ or ()), operation.__defaults__, operation.__kwdefaults__)
        for name, operation in (("_segment", _segment), ("venue_of", venue_of), ("require_binance_segment", require_binance_segment), ("margin_model_of", margin_model_of))
    )
    operands = tuple((name, home.get(name, missing)) for name in ("ContractVenue", "VenueId", "MarginModel", "BINANCE_SEGMENTS", "_VENUE_OF_SEGMENT", "_MARGIN_MODELS", "isinstance", "TypeError", "ValueError"))
    builtins_scope = require_binance_segment.__builtins__
    builtin_operands = tuple((name, builtins_scope.get(name, missing)) for name in ("isinstance", "TypeError", "ValueError"))
    tables = tuple((table, tuple(table.items())) for table in (_VENUE_OF_SEGMENT, _MARGIN_MODELS))
    if not isinstance(enum_check, FunctionType):
        raise error("VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED")
    enum_shape = (enum_check, enum_check.__code__, enum_check.__globals__, enum_check.__closure__, tuple(cell.cell_contents for cell in enum_check.__closure__ or ()), enum_check.__defaults__, enum_check.__kwdefaults__)
    operations = (require_binance_segment, margin_model_of)
    declaration: list[_SegmentSupplierMetadata] = []

    def current() -> tuple[Callable[[ContractVenue], ContractVenue], Callable[[ContractVenue], MarginModel]]:
        if length_of(declaration) != 1 or home.get("_NATIVE_SEGMENT_SUPPLIER") is not declaration[0] or home.get("_native_segment_operations") is not declaration[0][0]:
            raise error("VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED")
        for name, operation, code, scope, cells, values, defaults, keyword_defaults in functions:
            if home.get(name) is not operation or kind_of(operation) is not function_kind or operation.__code__ is not code or operation.__globals__ is not scope or operation.__closure__ is not cells or operation.__defaults__ is not defaults or operation.__kwdefaults__ is not keyword_defaults or length_of(operation.__closure__ or ()) != length_of(values) or not every(cell.cell_contents is value for cell, value in pairwise(operation.__closure__ or (), values, strict=True)):
                raise error("VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED")
        if not every(home.get(name, missing) is value for name, value in operands):
            raise error("VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED")
        if not every(builtins_scope.get(name, missing) is value for name, value in builtin_operands):
            raise error("VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED")
        if enum_check.__code__ is not enum_shape[1] or enum_check.__globals__ is not enum_shape[2] or enum_check.__closure__ is not enum_shape[3] or enum_check.__defaults__ is not enum_shape[5] or enum_check.__kwdefaults__ is not enum_shape[6] or not every(cell.cell_contents is value for cell, value in pairwise(enum_check.__closure__ or (), enum_shape[4], strict=True)):
            raise error("VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED")
        enum_check()
        for table, rows in tables:
            if length_of(table) != length_of(rows) or not every(table.get(key, missing) is value for key, value in rows):
                raise error("VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED")
        return operations

    if not isinstance(current, FunctionType):
        raise error("VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED")
    declaration.append((current, current.__code__, current.__globals__, current.__closure__, tuple(cell.cell_contents for cell in current.__closure__ or ()), current.__defaults__, current.__kwdefaults__))
    return declaration[0], current


_NATIVE_SEGMENT_SUPPLIER, _native_segment_operations = _complete_native_segment_supplier(_complete_native_segment_enum_checks(_native_segment_enum_snapshot(), _native_segment_member_snapshot))
del _complete_native_segment_supplier, _complete_native_segment_enum_checks, _native_segment_enum_snapshot, _native_segment_member_snapshot
'''
addition = addition.replace("from enum import EnumProperty", "")
candidate = candidate.replace("from enum import StrEnum", "from enum import StrEnum, property as EnumProperty", 1)
candidate = candidate.replace("from types import CellType, CodeType, FunctionType, MappingProxyType", "from types import CellType, CodeType, DynamicClassAttribute, FunctionType, MappingProxyType", 1)
candidate += addition
tree = ast.parse(candidate)
old_tree = ast.parse(original)
old_names = {node.name for node in old_tree.body if isinstance(node, (ast.FunctionDef, ast.ClassDef))}
new_nodes = {node.name: node for node in tree.body if isinstance(node, (ast.FunctionDef, ast.ClassDef))}
assert all(ast.dump(node, include_attributes=False) == ast.dump(new_nodes[node.name], include_attributes=False) for node in old_tree.body if isinstance(node, (ast.FunctionDef, ast.ClassDef)) and node.name in old_names)
target = HERE / "candidate" / logical
target.parent.mkdir(parents=True, exist_ok=True)
target.write_text(candidate, encoding="utf-8", newline="")
proof = {"status": "WIP_SUPPLIER_CONSUMERS_CONTROLS_STATIC_PENDING", "claim_sha256": hashlib.sha256(claim_raw).hexdigest(), "original_sha256": hashlib.sha256(original.encode("utf-8")).hexdigest(), "candidate_sha256": hashlib.sha256(target.read_bytes()).hexdigest(), "all_old_function_class_ast_exact": True, "original_public_bodies_signatures_tables_unchanged": True, "runtime": "UNRUN", "remaining": ["format/type budgets", "native metadata authentication before getter + local original guard binding", "closed primitive/enum operand audit", "causal donor controls"]}
(HERE / "SUPPLIER_WIP.json").write_text(json.dumps(proof, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(json.dumps(proof, ensure_ascii=True))
