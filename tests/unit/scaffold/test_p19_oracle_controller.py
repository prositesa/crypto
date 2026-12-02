"""Frozen orchestration-tool controls; all product modules remain unevaluated source strings."""

import hashlib
import json
import runpy
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import NotRequired, TypedDict, cast

import pytest

ROOT = Path(__file__).resolve().parents[3]
FIXTURES = ROOT / "tests" / "fixtures" / "p19_workflow_guards"
CURRENT_POWER_CONTEXT_SHA256 = "7792d910f2540b40989ac292ff1f3d0bde4b2b044e32212b879a38891a020956"
PARENT_SHA256 = "6cedb73034ad9f1bf496e9630d4db8035b8f2298de8446de1452fa6d1dca5b45"
CHILD_SHA256 = "69232669e399a60df26188faa4f3efd6b22ca3c0aa69d21a4f59a93572f3b8bc"
PRIOR_R6_SHA256 = "63ce5c752e14f5774a77d9906ca8a8da572e7bbc7b7d0db0f17cf061c7ed8851"
PRIOR_R5_SHA256 = "e8e05a049bc751d5f6578bb6093b369cb793843b194978c4b1093de7904dc9f7"
P12_FINAL_CONTROLLER_SHA256 = "b0e0af3700c01f8d9c23b961909cc4b8bcec23140ab8b633cd513a9b61724ed7"
PRIOR_R3_SHA256 = "be0358e7a81e4edd206e2682d34706fc57c05d724b4bb1de4ee2119333ec07f7"
PRIOR_R4_SHA256 = "581927be0a0c818449b329c1e5a53c5692598389e406b7e530474f22b2a593ee"
PRIOR_R2_SHA256 = "341af8a4350b9fd435f13af1365f14ac5e09bef947b9d576be4f6e8026b469ba"
VULNERABLE_SHA256 = "f9519a7ba4e4edda50ac2bc220bdb23d6e4179703b23a6305093398cb101de66"
P12_CONTROLLER_SHA256 = "24d7083203caf82c0132eef8ba3316830fa8517546a2d3457ce9ca85a1465b3e"


class CollectionCase(TypedDict):
    name: str
    modules: dict[str, str]
    test_source: str
    expected_parent_red: bool
    expected_candidate_red: bool
    expected_vulnerable_red: NotRequired[bool]
    expected_r2_red: NotRequired[bool]
    expected_r3_red: NotRequired[bool]
    expected_r4_red: NotRequired[bool]
    expected_r5_red: NotRequired[bool]
    expected_r6_red: NotRequired[bool]


class P11Controls(TypedDict):
    MODULES: dict[str, str]
    PREFIX: str
    CASES: list[tuple[str, str, bool, bool]]


COLLECTION_CASES = cast(
    "list[CollectionCase]",
    json.loads((FIXTURES / "collection_controls.json").read_text(encoding="utf-8")),
)
P11 = cast("P11Controls", json.loads((FIXTURES / "p11_controls.json").read_text(encoding="utf-8")))
P12_CASES = cast(
    "list[tuple[str, int | None]]",
    json.loads((FIXTURES / "p12_cases.json").read_text(encoding="utf-8")),
)


P12_FINAL_CASES = cast(
    "list[tuple[str, int | None]]",
    json.loads((FIXTURES / "p12_final_cases.json").read_text(encoding="utf-8")),
)


type OracleSet = tuple[
    Mapping[str, object],
    Mapping[str, object],
    Mapping[str, object],
    Mapping[str, object],
    Mapping[str, object],
    Mapping[str, object],
    Mapping[str, object],
    Mapping[str, object],
]


def load_guard(name: str, sha256: str) -> Mapping[str, object]:
    path = FIXTURES / name
    raw = path.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == sha256
    compile(raw.decode("utf-8"), str(path), "exec", dont_inherit=True)
    return runpy.run_path(str(path), run_name="p19_isolated_oracle_tool")


@pytest.fixture(scope="module")
def oracles() -> OracleSet:
    return (
        load_guard("parent_guard.py.txt", PARENT_SHA256),
        load_guard("candidate_guard.py.txt", CHILD_SHA256),
        load_guard("vulnerable_guard.py.txt", VULNERABLE_SHA256),
        load_guard("prior_r2_guard.py.txt", PRIOR_R2_SHA256),
        load_guard("prior_r3_guard.py.txt", PRIOR_R3_SHA256),
        load_guard("prior_r4_guard.py.txt", PRIOR_R4_SHA256),
        load_guard("prior_r5_guard.py.txt", PRIOR_R5_SHA256),
        load_guard("prior_r6_guard.py.txt", PRIOR_R6_SHA256),
    )


def scan(
    oracle: Mapping[str, object], source: str, modules: Mapping[str, str], *, path: str
) -> list[str]:
    compile(source, path, "exec", dont_inherit=True)
    findings = cast("Callable[..., list[str]]", oracle["findings"])
    return findings(source, path, read_module=modules.get)


def test_new_parent_and_child_keep_existing_internal_selfchecks(
    oracles: OracleSet,
) -> None:
    parent, child, _vulnerable, _prior_r2, _prior_r3, _prior_r4, _prior_r5, _prior_r6 = oracles
    before = cast("Callable[[], int]", parent["selfcheck"])()
    after = cast("Callable[[], int]", child["selfcheck"])()
    assert before > 0
    assert after == before


@pytest.mark.parametrize("case", COLLECTION_CASES, ids=[case["name"] for case in COLLECTION_CASES])
def test_finite_code_collections_and_numeric_escape_controls(
    oracles: OracleSet,
    case: CollectionCase,
) -> None:
    parent, child, vulnerable, prior_r2, prior_r3, prior_r4, prior_r5, prior_r6 = oracles
    source, modules = case["test_source"], case["modules"]
    assert bool(scan(parent, source, modules, path=case["name"])) is case["expected_parent_red"]
    assert bool(scan(child, source, modules, path=case["name"])) is case["expected_candidate_red"]
    if "expected_vulnerable_red" in case:
        assert (
            bool(scan(vulnerable, source, modules, path=case["name"]))
            is case["expected_vulnerable_red"]
        )

    if "expected_r2_red" in case:
        assert bool(scan(prior_r2, source, modules, path=case["name"])) is case["expected_r2_red"]
    if "expected_r3_red" in case:
        assert bool(scan(prior_r3, source, modules, path=case["name"])) is case["expected_r3_red"]
    if "expected_r4_red" in case:
        assert bool(scan(prior_r4, source, modules, path=case["name"])) is case["expected_r4_red"]
    if "expected_r5_red" in case:
        assert bool(scan(prior_r5, source, modules, path=case["name"])) is case["expected_r5_red"]
    if "expected_r6_red" in case:
        assert bool(scan(prior_r6, source, modules, path=case["name"])) is case["expected_r6_red"]


@pytest.mark.parametrize(("name", "source", "_historical_scope", "expected"), P11["CASES"])
def test_existing_symbolic_enum_and_financial_scope_controls_are_unchanged(
    oracles: OracleSet,
    name: str,
    source: str,
    _historical_scope: bool,
    expected: bool,
) -> None:
    parent, child, _vulnerable, _prior_r2, _prior_r3, _prior_r4, _prior_r5, _prior_r6 = oracles
    text = P11["PREFIX"] + source
    assert bool(scan(parent, text, P11["MODULES"], path=name)) is expected
    assert bool(scan(child, text, P11["MODULES"], path=name)) is expected


def test_actual_p19_independent_reason_assertion_is_not_an_amount(
    oracles: OracleSet,
) -> None:
    parent, child, _vulnerable, _prior_r2, _prior_r3, _prior_r4, _prior_r5, _prior_r6 = oracles
    source = (FIXTURES / "actual_power_test.py.txt").read_text(encoding="utf-8")
    modules = cast(
        "dict[str, str]", json.loads((FIXTURES / "actual_sources.json").read_text(encoding="utf-8"))
    )
    path = "tests/unit/sys/power/test_power_start.py"
    assert scan(parent, source, modules, path=path) == [
        path + ":1067: unpinned subject constant trader.sys.power.power_start.STOP_REASONS"
        " in fixture/row/oracle"
    ]
    assert scan(child, source, modules, path=path) == []


@pytest.fixture(scope="module")
def p12_controller() -> Mapping[str, object]:
    path = FIXTURES / "p12_controller.py.txt"
    raw = path.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == P12_CONTROLLER_SHA256
    code = compile(raw.decode("utf-8"), str(path), "exec", dont_inherit=True)
    namespace: dict[str, object] = {
        "__name__": "p19_frozen_p12_tool_controls",
        "__file__": str(path),
    }
    exec(code, namespace)  # noqa: S102 -- Frozen tool controls, never product source.
    modules = cast(
        "dict[str, str]", json.loads((FIXTURES / "p12_sources.json").read_text(encoding="utf-8"))
    )
    namespace["read_module"] = modules.get
    namespace["FIXTURES"] = FIXTURES
    return namespace


@pytest.mark.parametrize(("name", "index"), P12_CASES)
def test_frozen_p12_controls_also_hold_on_combined_child(
    oracles: OracleSet,
    p12_controller: Mapping[str, object],
    name: str,
    index: int | None,
) -> None:
    _parent, child, _vulnerable, _prior_r2, _prior_r3, _prior_r4, _prior_r5, _prior_r6 = oracles
    function = cast("Callable[..., None]", p12_controller[name])
    kwargs: dict[str, object] = {"oracle": child}
    if index is not None:
        mark = next(
            mark for mark in getattr(function, "pytestmark", []) if mark.name == "parametrize"
        )
        names = cast("str | tuple[str, ...]", mark.args[0])
        arguments = (names,) if isinstance(names, str) else names
        values = mark.args[1][index]
        row = (values,) if isinstance(names, str) else values
        kwargs.update(zip(arguments, row, strict=True))
    function(**kwargs)


@pytest.fixture(scope="module")
def p12_final_controller() -> Mapping[str, object]:
    path = FIXTURES / "p12_final_controller.py.txt"
    raw = path.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == P12_FINAL_CONTROLLER_SHA256
    code = compile(raw.decode("utf-8"), str(path), "exec", dont_inherit=True)
    namespace: dict[str, object] = {
        "__name__": "p19_frozen_p12_tool_controls",
        "__file__": str(path),
    }
    exec(code, namespace)  # noqa: S102 -- Frozen tool controls, never product source.
    modules = cast(
        "dict[str, str]",
        json.loads((FIXTURES / "p12_final_modules.json").read_text(encoding="utf-8")),
    )
    namespace["read_module"] = modules.get
    namespace["FIXTURES"] = FIXTURES
    return namespace


@pytest.mark.parametrize(("name", "index"), P12_FINAL_CASES)
def test_current_p12_controls_also_hold_on_same_combined_child(
    oracles: OracleSet,
    p12_final_controller: Mapping[str, object],
    name: str,
    index: int | None,
) -> None:
    _parent, child, _vulnerable, _prior_r2, _prior_r3, _prior_r4, _prior_r5, _prior_r6 = oracles
    function = cast("Callable[..., None]", p12_final_controller[name])
    kwargs: dict[str, object] = {"oracle": child}
    if index is not None:
        mark = next(
            mark for mark in getattr(function, "pytestmark", []) if mark.name == "parametrize"
        )
        names = cast("str | tuple[str, ...]", mark.args[0])
        arguments = (names,) if isinstance(names, str) else names
        values = mark.args[1][index]
        row = (values,) if isinstance(names, str) else values
        kwargs.update(zip(arguments, row, strict=True))
    function(**kwargs)


def test_current_extracted_power_reason_set_remains_symbolic(oracles: OracleSet) -> None:
    """Frozen 35b context resolves every requested key through its verified frontier."""
    raw = (FIXTURES / "actual_power_35b_sources.json").read_bytes()
    assert hashlib.sha256(raw).hexdigest() == CURRENT_POWER_CONTEXT_SHA256
    modules = cast("dict[str, str | None]", json.loads(raw)["module_map"])
    source = modules["tests.unit.sys.power.test_power_start"]
    assert source is not None
    consulted: list[str] = []
    unresolved: list[str] = []

    def read_module(module: str) -> str | None:
        consulted.append(module)
        if module not in modules:
            unresolved.append(module)
            raise AssertionError(
                f"unresolved frozen35b module {module!r}; resolve its original Git candidates"
            )
        return modules[module]

    path = "tests/unit/sys/power/test_power_start.py"
    compile(source, path, "exec", dont_inherit=True)
    findings = cast("Callable[..., list[str]]", oracles[1]["findings"])
    actual = findings(source, path, read_module=read_module)
    assert not unresolved, (unresolved, consulted)
    assert actual == [], (actual, consulted)
