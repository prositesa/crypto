"""Static-only alias controls for the isolated self-oracle workflow candidate."""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
PREVIOUS = "25c88a3b759297292a6caab98c306abb8a30df52eec57b848603b4a922b16804"
SOURCES = (
    (
        "tests/unit/risk/test_determinism.py",
        "test_determinism.py.txt",
        "a2d8111f9090708760e1d19f0fa08a4d76f1ded07e3d3d8520a02f9302ebcde8",
        271,
        "LIMIT_STRESS_LOSS",
    ),
    (
        "tests/unit/service/test_paper_observation_boundary.py",
        "test_paper_observation_boundary.py.txt",
        "b9b6447c2f47f8e2e46de690ff3f2f082e9bea69c11fb7664c2909e597a3a708",
        81,
        "STATE_NOT_RESTORED",
    ),
)


def _load(path: Path) -> dict:
    source = path.read_bytes()
    namespace = {"__name__": "isolated_oracle_control", "__file__": str(path)}
    exec(compile(source, str(path), "exec"), namespace)  # noqa: S102 -- Only the isolated helper snapshot.
    return namespace


@pytest.fixture(scope="module")
def guards() -> tuple[dict, dict]:
    previous = ROOT / "tools/p6_oracle_previous.py"
    assert hashlib.sha256(previous.read_bytes()).hexdigest() == PREVIOUS
    return _load(previous), _load(ROOT / "tools/p11_oracle_candidate.py")


def _source(module: str) -> str | None:
    path = ROOT / "src" / (module.replace(".", "/") + ".py")
    return path.read_text(encoding="utf-8") if path.is_file() else None


@pytest.mark.parametrize(("path", "snapshot", "digest", "line", "member"), SOURCES)
def test_actual_consumer_recognizes_symbolic_risk_code(
    guards: tuple[dict, dict], path: str, snapshot: str, digest: str, line: int, member: str
) -> None:
    raw = (ROOT / "tools/p6_oracle_inputs" / snapshot).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == digest
    source = raw.decode("utf-8")
    assert f"RiskCode.{member}" in source.splitlines()[line - 1]
    before, after = guards
    expected = f"trader_domain.risk_codes.RiskCode.{member}"
    assert any(expected in item for item in before["findings"](source, path, {line}, _source))
    assert not any(expected in item for item in after["findings"](source, path, {line}, _source))


@pytest.mark.parametrize(
    ("upstream", "expression", "previous_report", "report"),
    [
        ("class Origin(StrEnum):\n    CODE='RISK.CLOSED'\n", "Alias.MAX_LOSS", True, False),
        ("class Origin(StrEnum):\n    CODE='RISK.CLOSED'\n", "Alias.MAX_LOSS.value", False, False),
        ("class Origin(Enum):\n    CODE=3\n", "Alias.MAX_LOSS", True, True),
        ("class Origin(Enum):\n    CODE=3\n", "Alias.MAX_LOSS.value", False, True),
        ("class Origin(StrEnum):\n    CODE='3'\n", "Alias.MAX_LOSS", True, True),
        ("class Origin(StrEnum):\n    CODE='1e3'\n", "Alias.MAX_LOSS.value", False, True),
        ("class Origin(StrEnum):\n    CODE='NaN'\n", "Alias.MAX_LOSS", True, True),
        ("class Origin(StrEnum):\n    CODE='Infinity'\n", "Alias.MAX_LOSS", True, True),
        ("class Origin(Enum):\n    CODE=Decimal('3')\n", "Alias.MAX_LOSS", True, True),
        (
            (
                "class Origin(StrEnum):\n    CODE='RISK.CLOSED'\n"
                "    def __eq__(self, other):\n        return True\n"
            ),
            "Alias.MAX_LOSS",
            True,
            True,
        ),
        ("class Origin(StrEnum):\n    OTHER='RISK.CLOSED'\n", "Alias.MAX_LOSS", True, True),
    ],
)
def test_alias_keeps_non_symbolic_and_unproved_values_guarded(
    guards: tuple[dict, dict], upstream: str, expression: str, previous_report: bool, report: bool
) -> None:
    modules = {
        "trader_domain.risk_origin": (
            "from enum import Enum, StrEnum\nfrom decimal import Decimal\n" + upstream
        ),
        "trader_domain.risk_alias": (
            "from enum import StrEnum\nfrom trader_domain.risk_origin import Origin\n"
            "class Alias(StrEnum):\n    MAX_LOSS=Origin.CODE.value\n"
        ),
    }
    source = "from trader_domain.risk_alias import Alias\nrows=[" + expression + "]\n"
    before, after = guards
    assert bool(before["findings"](source, "alias", read_module=modules.get)) is previous_report
    assert bool(after["findings"](source, "alias", read_module=modules.get)) is report


@pytest.mark.parametrize(
    "mode",
    ["cycle", "unresolved", "rebound", "ambiguous", "class_shadow", "nested_import", "mutated"],
)
def test_alias_refuses_cycles_missing_and_ambiguous_bindings(
    guards: tuple[dict, dict], mode: str
) -> None:
    origin = "from enum import StrEnum\nclass Origin(StrEnum):\n    CODE='RISK.CLOSED'\n"
    imports = "from trader_domain.risk_origin import Origin\n"
    if mode == "cycle":
        origin = (
            "from enum import StrEnum\nfrom trader_domain.risk_alias import Alias\n"
            "class Origin(StrEnum):\n    CODE=Alias.MAX_LOSS.value\n"
        )
    elif mode == "unresolved":
        origin = "from enum import StrEnum\nclass Origin(StrEnum):\n    OTHER='RISK.CLOSED'\n"
    elif mode == "rebound":
        imports += "Origin = unknown\n"
    elif mode == "ambiguous":
        imports += "from trader_domain.risk_other import Origin\n"
    elif mode == "class_shadow":
        imports += "class Origin: pass\n"
    elif mode == "nested_import":
        imports += "if flag:\n    from trader_domain.risk_other import Origin\n"
    elif mode == "mutated":
        imports += "Origin.CODE = unknown\n"
    modules = {
        "trader_domain.risk_origin": origin,
        "trader_domain.risk_alias": (
            "from enum import StrEnum\n"
            + imports
            + "class Alias(StrEnum):\n    MAX_LOSS=Origin.CODE.value\n"
        ),
    }
    source = "from trader_domain.risk_alias import Alias\nrows=[Alias.MAX_LOSS]\n"
    assert guards[1]["findings"](source, mode, read_module=modules.get)


def test_two_hop_aliases_resolve_in_each_defining_import_context(guards: tuple[dict, dict]) -> None:
    modules = {
        "trader_domain.risk_origin": (
            "from enum import StrEnum\nclass Origin(StrEnum):\n    CODE='RISK.CLOSED'\n"
        ),
        "trader_domain.risk_mid": (
            "from enum import StrEnum as E\n"
            "from trader_domain.risk_origin import Origin as Source\n"
            "class Middle(E):\n    CODE=Source.CODE.value\n"
        ),
        "trader_domain.risk_alias": (
            "from enum import StrEnum\nfrom trader_domain.risk_mid import Middle as Source\n"
            "class Alias(StrEnum):\n    MAX_LOSS=Source.CODE.value\n"
        ),
    }
    source = "from trader_domain.risk_alias import Alias\nrows=[Alias.MAX_LOSS]\n"
    before, after = guards
    assert before["findings"](source, "alias", read_module=modules.get)
    assert not after["findings"](source, "alias", read_module=modules.get)
