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
source = edit_once(source, "from dataclasses import dataclass", "from collections.abc import Callable\nfrom dataclasses import dataclass")
source = edit_once(source, "from types import MappingProxyType, MethodType", "from types import GetSetDescriptorType, MappingProxyType, MemberDescriptorType, MethodType")
source = edit_once(source, "from typing import TYPE_CHECKING, Final, Protocol, cast", "from typing import TYPE_CHECKING, Final, Protocol, cast\n\nfrom pydantic import BaseModel")
source = edit_once(source, "if TYPE_CHECKING:\n    from collections.abc import Callable\n\n", "if TYPE_CHECKING:\n")
source = edit_once(
    source,
    "from trader.risk.paper_config import _ConfigActive",
    "from trader.risk.paper_config import (\n    PaperConfigurationOwner,\n    PaperConfigurationUnavailable,\n    _ConfigActive,\n)",
)
source = edit_once(source, "from trader.risk.stage_a import _decision_rows, _method, _series", "from trader.risk.stage_a import _decision_rows, _series")
source = edit_once(source, "from trader_domain.order_book import BookState", "from trader_domain.order_book import BookState\nfrom trader_domain.paper_config import _same_risk_native")
start = source.index('def _configuration(root: "_Root", book: RiskBook)')
stop = source.index('\ndef _required_keys(', start)
source = source[:start] + '''def _make_configuration_reader() -> Callable[
    ["MemoryRiskRepository", "_Root", RiskBook, RiskMethod | None], tuple[RiskMethod, Settings]
]:
    """Hold the actual class entry and native storage, never donated instance methods."""
    owner_kind, read_selection = PaperConfigurationOwner, PaperConfigurationOwner.risk_selection
    owner_storage = vars(owner_kind)["__dict__"]
    if type(owner_storage) is not GetSetDescriptorType:
        raise TypeError("native configured risk owner requires its original dictionary descriptor")
    virtual_kind, active_kind, settings_kind = _OwnedVirtual, _ConfigActive, Settings
    virtual_config = vars(virtual_kind)["config"]
    active_registration = vars(active_kind)["registration"]
    if type(virtual_config) is not MemberDescriptorType or type(active_registration) is not MemberDescriptorType:
        raise TypeError("native configured risk requires its original association slots")
    book_kind, registry_kind = RiskBook, MappingProxyType
    model_owner, method_kind = BaseModel, RiskMethod
    model_storage = vars(model_owner)["__dict__"]
    if type(model_storage) is not GetSetDescriptorType:
        raise TypeError("native configured method requires its original dictionary descriptor")
    same_method = _same_risk_native
    unavailable = PaperConfigurationUnavailable

    def require_native_method(value: object) -> None:
        if type(value) is not method_kind or vars(model_owner)["__dict__"] is not model_storage:
            raise NativeStageAUnavailable("native configured method storage changed")
        raw: object = model_storage.__get__(value, method_kind)
        if type(raw) is not dict or any(type(name) is not str for name in raw):
            raise NativeStageAUnavailable("native configured method keys changed")

    def configuration(
        repository: "MemoryRiskRepository",
        root: "_Root",
        book: RiskBook,
        expected_method: RiskMethod | None,
    ) -> tuple[RiskMethod, Settings]:
        if repository._capture_root() is not root:  # noqa: SLF001 - same captured predecessor
            raise NativeStageAUnavailable("Stage A configuration predecessor changed")
        virtual = root.books[book].virtual
        if type(virtual) is not virtual_kind or vars(virtual_kind)["config"] is not virtual_config:
            raise NativeStageAUnavailable("Stage A requires the actual active book configuration")
        active: object = virtual_config.__get__(virtual, virtual_kind)
        if type(active) is not active_kind or vars(active_kind)["registration"] is not active_registration:
            raise NativeStageAUnavailable("Stage A active registration changed")
        registration = active_registration.__get__(active, active_kind)
        registry = repository._paper_configurations  # noqa: SLF001 - actual fixed native registry
        if type(registry) is not registry_kind or any(type(key) is not book_kind for key in registry):
            raise NativeStageAUnavailable("Stage A configured owner registry changed")
        owner = registry.get(book)
        if (
            type(owner) is not owner_kind
            or vars(owner_kind).get("risk_selection") is not read_selection
            or vars(owner_kind)["__dict__"] is not owner_storage
        ):
            raise NativeStageAUnavailable("Stage A original configured risk reader changed")
        # The held original descriptor bypasses changed instance field accessors.
        raw: object = owner_storage.__get__(owner, owner_kind)
        if type(raw) is not dict or any(type(name) is not str for name in raw):
            raise NativeStageAUnavailable("Stage A configured owner keys changed")
        if (
            raw.get("_repository") is not repository
            or raw.get("_book") is not book
            or raw.get("_load") is not registration
        ):
            raise NativeStageAUnavailable("Stage A configuration belongs to another source")
        try:
            selected = read_selection(owner)
        except unavailable as exc:
            raise NativeStageAUnavailable("Stage A configured risk reader is unavailable") from exc
        if (
            repository._capture_root() is not root  # noqa: SLF001 - getter captures its own root
            or repository._paper_configurations is not registry  # noqa: SLF001 - retain actual index
        ):
            raise NativeStageAUnavailable("Stage A configuration changed during reading")
        settings = registration.loader_result
        if type(settings) is not settings_kind:
            raise NativeStageAUnavailable("native configured values are absent")
        if selected is None or selected.book is not book:
            raise NativeStageAUnavailable("native configured risk source is unavailable")
        require_native_method(selected.method)
        if expected_method is not None:
            require_native_method(expected_method)
            if not same_method(selected.method, expected_method):
                raise NativeStageAUnavailable("native configured method changed during Stage A")
        # The owner already detached its exact validated originals. Do not invoke
        # an ended loader/validator or the current RiskMethod factory here.
        return selected.method, settings

    return configuration


_configuration = _make_configuration_reader()

''' + source[stop:]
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
