"""Run the exact new pure parser tests without importing Linux-only legacy ctl fixtures."""

import ast
import hashlib
import json
from decimal import Decimal
from pathlib import Path

import pytest

from trader.admin.ctl import risk
from trader_domain.risk_intent import RiskBook


def main() -> None:
    root = Path(__file__).resolve().parents[3]
    source = root / "tests/unit/ctl/test_risk_command.py"
    data = source.read_bytes()
    names = {
        "test_r12_check_parser_detaches_all_options_before_any_runtime",
        "test_r12_check_parser_refuses_unsafe_or_ambiguous_options",
    }
    tree = ast.parse(data, filename=str(source))
    selected = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name in names]
    assert len(selected) == len(names)
    namespace = {"risk": risk, "Decimal": Decimal, "RiskBook": RiskBook, "pytest": pytest}
    exec(compile(ast.Module(body=selected, type_ignores=[]), str(source), "exec"), namespace)
    namespace["test_r12_check_parser_detaches_all_options_before_any_runtime"]()
    reject = namespace["test_r12_check_parser_refuses_unsafe_or_ambiguous_options"]
    rows = reject.pytestmark[0].args[1]
    for args in rows:
        reject(args)
    print(json.dumps({
        "passed": 1 + len(rows),
        "method": "exact new test functions extracted with AST; legacy ctl test module not imported",
        "source": str(source),
        "source_sha256": hashlib.sha256(data).hexdigest(),
        "risk_sha256": hashlib.sha256(Path(risk.__file__).read_bytes()).hexdigest(),
    }))


if __name__ == "__main__":
    main()
