"""Bounded actual Mypy RED74 remedies inside the same20 files, no casts/waivers."""

import ast
import hashlib
import json
from pathlib import Path


HERE = Path(__file__).parent
BASE = HERE.parent
freeze_raw = (BASE / "SOURCE_FREEZE.json").read_bytes()
assert hashlib.sha256(freeze_raw).hexdigest() == "102f88cffafb9506dd5de6ab947b04453e29ff658c20763bd218d46b92e78905"
freeze = json.loads(freeze_raw.decode("utf-8"))
for logical, expected in freeze["candidate_sha256"].items():
    raw = (BASE / "delivery" / logical).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == expected
    for directory, value in (("candidate", raw), ("original", (BASE / "original" / logical).read_bytes())):
        path = HERE / directory / logical
        assert not path.exists()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(value)


def update(logical, transform):
    path = HERE / "candidate" / logical
    before = path.read_text(encoding="utf-8")
    after = transform(before)
    assert after != before, logical
    ast.parse(after)
    path.write_text(after, encoding="utf-8", newline="")


# Keep runtime hostile-data kind checks: static public annotations are not a
# license to remove the original refusal before any donated getter.
for logical in (
    "src/trader_domain/usdm_funding_history.py",
    "src/trader_domain/paper_native_flat.py",
    "src/trader_domain/recon_model.py",
    "src/trader/sys/service/paper_funding.py",
    "src/trader/sys/service/binance_capabilities.py",
    "src/trader/sys/service/paper_service.py",
    "src/trader/sys/service/execution_bootstrap.py",
):
    update(logical, lambda value: value.replace("segment_role = _NATIVE_SEGMENT_SUPPLIER", "segment_role: object = _NATIVE_SEGMENT_SUPPLIER"))


def venues(value):
    value = value.replace("    members = tuple(\n", "    members: tuple[_NativeSegmentMemberShape, ...] = tuple(\n", 1)
    value = value.replace("        for member, fields in members:\n", "        for member, member_fields in members:\n", 1)
    value = value.replace("                for name, value in fields\n", "                for name, value in member_fields\n", 1)
    value = value.replace("builtins_scope = require_binance_segment.__builtins__", 'builtins_scope = object.__getattribute__(require_binance_segment, "__builtins__")', 1)
    return value


update("src/trader_domain/venues.py", venues)


def va(value):
    value = value.replace('    _paper_segment_rows[0][2],\n', '    _paper_segment_rows[0][2],\n')
    value = value.replace("_paper_segment_builtins = _original_native_functions.__builtins__", '_paper_segment_builtins = object.__getattribute__(_original_native_functions, "__builtins__")', 1)
    # Metadata is object until the real runtime FunctionType guard narrows it.
    # No FunctionType cast or static assertion supplies authenticity.
    type_alias = '''type _PaperSegmentFunction = tuple[object, CodeType, dict[str, object], tuple[CellType, ...] | None, tuple[object, ...], tuple[object, ...] | None, dict[str, object] | None]

'''
    root = next(n for n in ast.parse(value).body if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "_PAPER_SEGMENT_EARLY" for t in n.targets))
    role = root.value.elts[0]
    role_source = ast.get_source_segment(value, role)
    rows = value.splitlines(keepends=True)
    original_root = "".join(rows[root.lineno - 1:root.end_lineno])
    updated_root = original_root.replace(role_source, "_paper_segment_functions", 1)
    producer = type_alias + "_paper_segment_functions: tuple[_PaperSegmentFunction, ...] = " + role_source + "\n"
    value = "".join(rows[:root.lineno - 1]) + producer + updated_root + "".join(rows[root.end_lineno:])
    value = value.replace("del _paper_segment_rows, _paper_segment_home, _paper_segment_builtins", "del _paper_segment_rows, _paper_segment_home, _paper_segment_builtins, _paper_segment_functions", 1)
    value = value.replace("    original_check = check_shape[0]\n", '''    original_check = check_shape[0]
    if not isinstance(original_check, FunctionType):
        raise PaperConfigurationUnavailable("native original configuration checker changed")
''', 1)
    # Preserve exact original base tuple AST/runtime bytes; the annotation lives
    # in a type-only block and accurately models its heterogeneous object values.
    table = next(n for n in ast.parse(value).body if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "_LOCAL_FUNCTIONS" for t in n.targets))
    rows = value.splitlines(keepends=True)
    rows.insert(table.lineno - 1, "if TYPE_CHECKING:\n    _LOCAL_FUNCTIONS: tuple[tuple[str, object], ...]\n\n")
    value = "".join(rows)
    first = next(n for n in ast.parse(value).body if isinstance(n, (ast.Import, ast.ImportFrom)))
    rows = value.splitlines(keepends=True)
    rows.insert(first.lineno - 1, "from types import CellType, CodeType\nfrom typing import TYPE_CHECKING\n")
    return "".join(rows)


update("src/trader/admin/ctl/virtual_account.py", va)


# Retain the actual original FunctionType once at the defining factory. The
# original class-built seven-field metadata stays the independent expected row;
# we do not rebuild it from a donated function or cast metadata to FunctionType.
for logical, owner, helper, error in (
    ("src/trader/sys/service/paper_profiles.py", "NativePaperProfileInputs", "segment_operations", "PaperConfigurationUnavailable"),
    ("src/trader/sys/service/paper_financial_source.py", "NativePaperFinancialSource", "_segment_guard", "NativePaperFinancialUnavailableError"),
):
    def transform(value, helper=helper, error=error):
        old = '    segment_shape = segment_fields(segment_kind)["_segment_helper_shape"]\n'
        new = old + f'''    segment_function = segment_fields(segment_kind)["{helper}"]
    if not isinstance(segment_function, FunctionType):
        raise {error}("VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED")
    segment_original, segment_code, segment_namespace, segment_cells, segment_values, segment_defaults, segment_keywords = segment_shape
'''
        assert value.count(old) == 1
        value = value.replace(old, new, 1)
        start = value.index("    segment_kind = ")
        end = value.index("    return load, check", start)
        region = value[start:end]
        mapping = {
            "segment_shape[0]": "segment_original",
            "segment_shape[1]": "segment_code",
            "segment_shape[2]": "segment_namespace",
            "segment_shape[3]": "segment_cells",
            "segment_shape[4]": "segment_values",
            "segment_shape[5]": "segment_defaults",
            "segment_shape[6]": "segment_keywords",
        }
        for old, new in mapping.items():
            region = region.replace(old, new)
        for name in ("__code__", "__globals__", "__closure__", "__defaults__", "__kwdefaults__"):
            region = region.replace("segment_original." + name, "segment_function." + name)
        # Exact captured function must still match the old class declaration row.
        region = region.replace('segment_fields(segment_kind).get("_segment_helper_shape") is not segment_shape', 'segment_function is not segment_original\n                or segment_fields(segment_kind).get("_segment_helper_shape") is not segment_shape')
        return value[:start] + region + value[end:]
    update(logical, transform)


def constructor(value):
    old = '''            or (
                (require_binance_segment := self._segment_guard)
                and any(
'''
    new = '''            or (
                (require_binance_segment := self._segment_guard),
                any(
'''
    assert value.count(old) == 1
    value = value.replace(old, new, 1)
    start = value.index("(require_binance_segment := self._segment_guard)")
    finish = value.index('            raise NativePaperFinancialUnavailableError("PAPER_FINANCIAL_ORIGINAL_INPUTS_REQUIRED")', start)
    region = value[start:finish]
    old_tail = "                )\n            )\n        ):\n"
    assert region.count(old_tail) == 1
    region = region.replace(old_tail, "                ),\n            )[1]\n        ):\n", 1)
    return value[:start] + region + value[finish:]


update("src/trader/sys/service/paper_financial_source.py", constructor)


def flat_test(value):
    value = value.replace("    with pytest.raises(\n", "    with pytest.raises(\n", 1)
    marker = "    with pytest.raises(ValueError, match="
    start = value.index("def test_native_flat_model_guard_does_not_adopt_a_foreign_profile_key")
    region = value[start:]
    anchor = '    with pytest.raises(\n'
    # Invoke the actual original class function rather than a typeshed decorator
    # proxy. Hostile MODEL DATA and the expected original errors remain exact.
    first = region.index("    with pytest.raises")
    region = region[:first] + '''    validator = vars(NativeFlatInstrumentGenesis)["paper_only"]
    assert isinstance(validator, FunctionType)
''' + region[first:]
    region = region.replace("shell.paper_only()", "validator(shell)").replace("healthy.paper_only()", "validator(healthy)")
    value = value[:start] + region
    first = next(n for n in ast.parse(value).body if isinstance(n, (ast.Import, ast.ImportFrom)))
    rows = value.splitlines(keepends=True)
    rows.insert(first.lineno - 1, "from types import FunctionType\n")
    return "".join(rows)


update("tests/unit/paper/test_native_flat_pool.py", flat_test)
(HERE / "PREPARATION.json").write_text(json.dumps({"source_red": "MYPY20-R14-1 RED74 identityTRUE", "prior_freeze": "102f88cffafb9506dd5de6ab947b04453e29ff658c20763bd218d46b92e78905", "scope": "Same20 only; no FunctionType casts, no ignore/waiver, Root memory_store dependencies untouched", "runtime": "UNRUN", "Mypy": "NOT_RUN_WAIT_ROOT"}, indent=2) + "\n", encoding="utf-8")
print("Same20 typed remedies prepared in separate cache; immutable102f untouched")
