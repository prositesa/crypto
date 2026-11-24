"""Workflow-only textual AST controls; never imports or executes product code."""

from __future__ import annotations

import ast
import importlib.util
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
SPEC = importlib.util.spec_from_file_location(
    "strict_projection_guard", HERE / "strict_projection_guard.py"
)
assert SPEC is not None and SPEC.loader is not None
GUARD = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = GUARD
SPEC.loader.exec_module(GUARD)

IMPORTS = """from trader_domain.venue_models import AlgoRequest, OrderRequest, VenuePosition
from trader_domain.venue_profile import VenueProfile
"""
SOURCE_ALGO = (
    "def protection_algo_data(source, venue, token, request: AlgoRequest, "
    "deadline_ns) -> AlgoRequest:\n"
    + """
    require_protection_envelope(source, venue, token, request, deadline_ns)
    expected = request.model_dump(mode="python")
    expected["envelope"] = None
    return AlgoRequest.model_validate(expected, strict=True)
""".lstrip("\n")
)
SOURCE_ORDER = SOURCE_ALGO.replace("protection_algo_data", "protection_order_data").replace(
    "AlgoRequest", "OrderRequest"
)
PROFILE = """p = VenueProfile.model_validate(
    {**base.model_dump(mode="python"), "brackets": table}, strict=True
)
"""
POSITION = """position = VenuePosition.model_validate(
    {
        **context.position.model_dump(mode="python"),
        "signed_quantity": quantity if side is Side.BUY else -quantity,
        "liquidation_price": None,
    },
    strict=True,
)
"""
POSTHORIZON = """def _wrong_money_request(request: AlgoRequest | OrderRequest, origin):
    data = request.model_dump(mode="python")
    if isinstance(request, OrderRequest):
        data["quantity"] = request.quantity + request.quantity
        return OrderRequest.model_validate(data, strict=True)
    assert request.trigger_price is not None
    data["trigger_price"] = request.trigger_price + origin.spec.tick
    return AlgoRequest.model_validate(data, strict=True)
"""


def main() -> None:
    start = time.perf_counter()
    cases: list[dict[str, object]] = []

    def check(
        name: str,
        text: str,
        expected: int,
        changed=None,
        missing: tuple[str, ...] | None = None,
        prefix: str = IMPORTS,
    ) -> None:
        source = prefix + text
        findings = GUARD.check_source(source, f"vectors/{name}.py", changed_lines=changed)
        assert len(findings) == expected, (name, expected, findings)
        if missing is not None:
            assert all(f.missing_fields == missing for f in findings), (name, findings)
        cases.append(
            {
                "name": name,
                "expected_findings": expected,
                "actual_findings": len(findings),
                "findings": [str(f) for f in findings],
            }
        )

    check("actual_before_algo", SOURCE_ALGO, 1, missing=("dispatch_key", "key"))
    check("actual_before_order", SOURCE_ORDER, 1, missing=("dispatch_key", "key"))
    check("actual_before_profile", PROFILE, 1, missing=("key",))
    check("actual_before_position", POSITION, 1, missing=("key",))
    check("actual_before_posthorizon", POSTHORIZON, 2, missing=("dispatch_key", "key"))
    for name, source in (
        ("algo", SOURCE_ALGO),
        ("order", SOURCE_ORDER),
        ("profile", PROFILE),
        ("position", POSITION),
        ("posthorizon", POSTHORIZON),
    ):
        fixed = source.replace('request.model_dump(mode="python")', "dict(request)")
        fixed = fixed.replace('base.model_dump(mode="python")', "dict(base)")
        fixed = fixed.replace(
            'context.position.model_dump(mode="python")', "dict(context.position)"
        )
        check(f"corrected_shallow_{name}", fixed, 0)
    for mode in ("", 'mode="python"', 'mode="json"'):
        check(
            f"direct_{mode}",
            f"AlgoRequest.model_validate(request.model_dump({mode}), strict=True)",
            1,
        )
    check(
        "explicit_restore",
        """raw = request.model_dump()
raw["key"] = request.key
raw["dispatch_key"] = request.dispatch_key
AlgoRequest.model_validate(raw, strict=True)
""",
        0,
    )
    check(
        "partial_restore",
        """raw = request.model_dump()
raw["key"] = request.key
AlgoRequest.model_validate(raw, strict=True)
""",
        1,
        missing=("dispatch_key",),
    )
    check(
        "inline_restore",
        """AlgoRequest.model_validate(
    {**request.model_dump(), "key": request.key, "dispatch_key": request.dispatch_key}, strict=True)
""",
        0,
    )
    check(
        "update_restore",
        """raw = request.model_dump()
raw.update({"key": request.key}, dispatch_key=request.dispatch_key)
AlgoRequest.model_validate(raw, strict=True)
""",
        0,
    )
    check(
        "union_restore",
        "VenuePosition.model_validate(request.model_dump() | {'key': request.key})",
        0,
    )
    check(
        "union_overwrites_restoration",
        "VenuePosition.model_validate({'key': request.key} | request.model_dump())",
        1,
    )
    check(
        "nested_unpack_restore",
        "VenuePosition.model_validate({**request.model_dump(), **{'key': request.key}})",
        0,
    )
    check(
        "untyped_key_is_not_restoration",
        """raw = request.model_dump()
raw['key'] = {'symbol': 'BTCUSDT'}
VenuePosition.model_validate(raw)
""",
        1,
    )
    check(
        "dump_update_of_clean_mapping",
        """raw = dict(request)
raw.update(request.model_dump())
VenuePosition.model_validate(raw)
""",
        1,
    )
    check(
        "restoration_then_dump_update",
        """raw = request.model_dump()
raw['key'] = request.key
raw.update(request.model_dump())
VenuePosition.model_validate(raw)
""",
        1,
    )
    check(
        "unknown_helper_replacement_outside_claim",
        """raw = request.model_dump()
raw['key'] = get_validated_native_key()
VenuePosition.model_validate(raw)
""",
        0,
    )
    check(
        "unknown_attribute_replacement_outside_claim",
        """raw = request.model_dump()
raw['key'] = another.key
VenuePosition.model_validate(raw)
""",
        0,
    )
    check(
        "literal_alias_is_not_restoration",
        """bad = {'symbol': 'BTCUSDT'}
raw = request.model_dump()
raw['key'] = bad
VenuePosition.model_validate(raw)
""",
        1,
    )
    check(
        "dump_key_is_not_restoration",
        """raw = request.model_dump()
raw['key'] = request.model_dump()['key']
VenuePosition.model_validate(raw)
""",
        1,
    )
    check(
        "aliased_mapping_restore",
        """raw = request.model_dump()
alias = raw
alias["key"] = request.key
VenuePosition.model_validate(raw, strict=True)
""",
        0,
    )
    check(
        "chained_assignment_restore",
        """a = b = request.model_dump()
b['key'] = request.key
VenuePosition.model_validate(a)
""",
        0,
    )
    check(
        "restored_key_variable",
        """key = request.key
raw = request.model_dump()
raw["key"] = key
VenuePosition.model_validate(raw)
""",
        0,
    )
    check(
        "known_native_types",
        """from trader_domain.venues import InstrumentKey as IK
raw = request.model_dump()
raw["key"] = IK(segment, symbol)
VenuePosition.model_validate(raw)
""",
        0,
    )
    check(
        "annotated_native_key",
        """from trader_domain.venues import InstrumentKey
def f(key: InstrumentKey):
    raw = request.model_dump()
    raw["key"] = key
    return VenuePosition.model_validate(raw)
""",
        0,
    )
    check(
        "json_validation",
        "VenuePosition.model_validate_json(request.model_dump_json(), strict=True)",
        0,
    )
    check("json_transport", "adapter.dump_json(request.model_dump(mode='json'))", 0)
    check("non_target", "VenueCapabilities.model_validate(request.model_dump(), strict=True)", 0)
    check(
        "foreign_same_name",
        "VenuePosition.model_validate(request.model_dump(), strict=True)",
        0,
        prefix="from foreign.venue_models import VenuePosition\n",
    )
    check(
        "relative_foreign_same_name",
        "VenuePosition.model_validate(request.model_dump())",
        0,
        prefix="from .trader_domain.venue_models import VenuePosition\n",
    )
    check(
        "local_same_name",
        """class VenuePosition:
    pass
VenuePosition.model_validate(request.model_dump(), strict=True)
""",
        0,
    )
    check(
        "shadowed_parameter",
        """def f(VenuePosition):
    return VenuePosition.model_validate(request.model_dump(), strict=True)
""",
        0,
    )
    check(
        "symbol_alias",
        "AR.model_validate(request.model_dump())",
        1,
        prefix="from trader_domain.venue_models import AlgoRequest as AR\n",
    )
    check(
        "module_alias",
        "vm.OrderRequest.model_validate(request.model_dump(mode='json'))",
        1,
        prefix="import trader_domain.venue_models as vm\n",
    )
    check(
        "package_module_alias",
        "vm.VenuePosition(**request.model_dump())",
        1,
        prefix="from trader_domain import venue_models as vm\n",
    )
    check(
        "fully_qualified_import",
        "trader_domain.venue_profile.VenueProfile(**request.model_dump())",
        1,
        prefix="import trader_domain.venue_profile\n",
    )
    check(
        "type_annotated",
        """def f(request: AlgoRequest):
    return type(request).model_validate(request.model_dump())
""",
        1,
    )
    check(
        "string_annotated",
        """def f(request: 'AlgoRequest'):
    return type(request).model_validate(request.model_dump())
""",
        1,
    )
    check("constructor_restore", "VenuePosition(**{**request.model_dump(), 'key': request.key})", 0)
    check("constructor_red", "AlgoRequest(**request.model_dump())", 1)
    check(
        "dict_keyword_restore",
        "VenuePosition.model_validate(dict(request.model_dump(), key=request.key))",
        0,
    )
    check("new_target_import", SOURCE_ALGO, 1, changed={1})
    check(
        "new_type_annotation",
        """def f(request: AlgoRequest):
    return type(request).model_validate(request.model_dump())
""",
        1,
        changed={3},
    )
    check(
        "reassigned_shallow",
        """raw = request.model_dump()
raw = dict(request)
VenuePosition.model_validate(raw)
""",
        0,
    )
    check(
        "reassigned_dump",
        """raw = dict(request)
raw = request.model_dump()
VenuePosition.model_validate(raw)
""",
        1,
    )
    check(
        "restoration_both_branches",
        """raw = request.model_dump()
if condition:
    raw["key"] = request.key
else:
    raw["key"] = request.key
VenuePosition.model_validate(raw)
""",
        0,
    )
    check(
        "restoration_one_branch",
        """raw = request.model_dump()
if condition:
    raw["key"] = request.key
VenuePosition.model_validate(raw)
""",
        1,
    )
    check(
        "loop_may_not_execute",
        """raw = request.model_dump()
for item in items:
    raw["key"] = request.key
VenuePosition.model_validate(raw)
""",
        1,
    )
    check("baseline_empty_changes", SOURCE_ALGO, 0, changed=set())
    check("baseline_unrelated_line", SOURCE_ALGO + "unrelated = 1\n", 0, changed={8})
    check("new_producer", SOURCE_ALGO, 1, changed={5})
    check("new_carrier", SOURCE_ALGO, 1, changed={6})
    check("new_sink", SOURCE_ALGO, 1, changed={7})
    check(
        "explicit_non_strict", "VenuePosition.model_validate(request.model_dump(), strict=False)", 0
    )
    try:
        GUARD.check_source("def invalid", "invalid.py")
    except SyntaxError:
        cases.append({"name": "syntax_refusal_preserved", "actual": "SyntaxError"})
    else:
        raise AssertionError("SyntaxError must propagate")
    cli_spec = importlib.util.spec_from_file_location(
        "projection_cli", HERE / "check_projection_cli.py"
    )
    assert cli_spec is not None and cli_spec.loader is not None
    cli = importlib.util.module_from_spec(cli_spec)
    cli_spec.loader.exec_module(cli)
    diff = """diff --git a/src/example.py b/src/example.py
--- a/src/example.py
+++ b/src/example.py
@@ -10 +10,2 @@
-old
+new
+next
"""
    assert cli.added_lines(diff) == {"src/example.py": {10, 11}}
    assert cli.added_lines("--- a/src/deleted.py\n+++ /dev/null\n@@ -1 +0,0 @@\n-old\n") == {}
    cases.append({"name": "git_added_lines_and_deletion", "actual": "GREEN"})
    ast.parse((HERE / "strict_projection_guard.py").read_text(encoding="utf-8"))
    result = {
        "status": "GREEN",
        "control_count": len(cases),
        "elapsed_seconds": time.perf_counter() - start,
        "product_imports": 0,
        "product_execution": 0,
        "cases": cases,
    }
    (HERE / "selftest-result.json").write_text(
        json.dumps(result, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps({k: v for k, v in result.items() if k != "cases"}, sort_keys=True))


if __name__ == "__main__":
    main()
