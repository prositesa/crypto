"""Prepare two cache-only review candidates; do not import project code."""

import ast
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
BASE = Path(__file__).resolve().parent
DESTINATION = BASE / "candidates-v2"
SOURCE = "src/trader/admin/ctl/market_source.py"
TEST = "tests/unit/ctl/test_stage_a_wiring.py"


def edit_once(text, before, after):
    assert text.count(before) == 1, before
    return text.replace(before, after)


source = (ROOT / SOURCE).read_text(encoding="utf-8")
source = edit_once(source, "from dataclasses import dataclass", "from collections.abc import Callable, Mapping\nfrom dataclasses import dataclass")
source = edit_once(source, "from types import MappingProxyType, MethodType", "from types import GetSetDescriptorType, MappingProxyType, MemberDescriptorType, MethodType")
source = edit_once(source, "from typing import TYPE_CHECKING, Final, Protocol, cast", "from typing import TYPE_CHECKING, Final, Protocol, cast\n\nfrom pydantic import BaseModel")
source = edit_once(source, "if TYPE_CHECKING:\n    from collections.abc import Callable\n\n", "if TYPE_CHECKING:\n")
source = edit_once(source, "    from trader.risk.memory_store import MemoryRiskRepository, _Root\n", "    from trader.risk.memory_store import MemoryRiskRepository, _Root\n    from trader.risk.paper_config import _NativePaperConfigLoad\n")
source = edit_once(
    source,
    "from trader.risk.paper_config import _ConfigActive",
    "from trader.risk.paper_config import (\n    PaperConfigurationOwner,\n    PaperConfigurationUnavailable,\n    _ConfigActive,\n)",
)
source = edit_once(source, "from trader.risk.stage_a import _decision_rows, _method, _series", "from trader.risk.stage_a import _decision_rows, _series")
source = edit_once(source, "from trader_domain.order_book import BookState", "from trader_domain.order_book import BookState\nfrom trader_domain.paper_config import PaperRiskSelection, _same_risk_native")
start = source.index('def _configuration(root: "_Root", book: RiskBook)')
stop = source.index('\ndef _required_keys(', start)
source = source[:start] + (BASE / "configuration-reader-v2.py").read_text(encoding="utf-8") + source[stop:]
source = edit_once(source, '    method, settings = _configuration(root, intent.book)', '    configuration = _configuration\n    method, settings = configuration(repository, root, intent.book, None)')
source = edit_once(source, '    final = _READ_BRACKET(clock)\n', '    configuration(repository, root, intent.book, method)\n    final = _READ_BRACKET(clock)\n')

tests = (ROOT / TEST).read_text(encoding="utf-8")
tests = edit_once(tests, 'from decimal import Decimal\n', 'from decimal import Decimal\nfrom types import FunctionType, MappingProxyType\n')
tests = edit_once(tests, 'import pytest\n\n', 'import pytest\n\nimport trader.admin.ctl.market_source as market_native\n')
tests = edit_once(tests, 'from trader.risk.inputs import NativeStageA, NativeStageAUnavailable', 'from trader.risk import paper_config as custody\nfrom trader.risk.inputs import NativeStageA, NativeStageAUnavailable')
tests = edit_once(tests, 'from trader.risk.memory_store import Committed', 'from trader.risk.memory_store import Committed\nfrom trader.risk.paper_config import PaperConfigurationOwner')
tests = edit_once(tests, '    from trader_domain.risk_inputs import FeeRates\n', '    from trader_domain.risk_inputs import FeeRates\n    from trader_domain.risk_limits import RiskMethod\n')
tests += (BASE / "test-additions-v1.py").read_text(encoding="utf-8")
tests += (BASE / "test-additions-v2.py").read_text(encoding="utf-8")

for name, text in ((SOURCE, source), (TEST, tests)):
    module = ast.parse(text)
    compile(module, name, "exec")
    path = DESTINATION / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")

original_tests = ast.parse((ROOT / TEST).read_text(encoding="utf-8"))
new_tests = ast.parse(tests)
old_definitions = {node.name: ast.dump(node, include_attributes=False) for node in original_tests.body if isinstance(node, (ast.FunctionDef, ast.ClassDef))}
new_definitions = {node.name: ast.dump(node, include_attributes=False) for node in new_tests.body if isinstance(node, (ast.FunctionDef, ast.ClassDef))}
assert all(new_definitions[name] == value for name, value in old_definitions.items())
new_cases = {}
for node in new_tests.body:
    if not isinstance(node, ast.FunctionDef) or not node.name.startswith("test_") or node.name in old_definitions:
        continue
    count = 1
    for decorator in node.decorator_list:
        if isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Attribute) and decorator.func.attr == "parametrize":
            count *= len(decorator.args[1].elts)
    new_cases[node.name] = count
receipt = {
    "schema": "same-r11-stage-a-configured-risk-cache-candidates-v2",
    "execution": {"product_imports": False, "tests": False, "tracked_edits": False},
    "original_test_definitions_ast_exact": len(old_definitions),
    "new_cases": new_cases,
    "new_case_count": sum(new_cases.values()),
    "paths": {name: {"actual_sha256": hashlib.sha256((ROOT / name).read_bytes()).hexdigest(), "candidate_sha256": hashlib.sha256((DESTINATION / name).read_bytes()).hexdigest()} for name in (SOURCE, TEST)},
}
(BASE / "candidate-prepare-review-01a15df5-v2.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
print(json.dumps(receipt, indent=2))
