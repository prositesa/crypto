"""FN22's six-asset references exist; this is no execution or router-acceptance proof."""

import ast
import re
from pathlib import Path

from tests.conftest import PROJECT_ROOT

_REFERENCE = re.compile(r"`(tests/[^`\s]+\.py)::(test_[A-Za-z0-9_]+)`")


def test_the_named_six_asset_controls_exist() -> None:
    report = (PROJECT_ROOT / "docs/evidence/phase-18/report.md").read_text(encoding="utf-8")
    section = report.split("## Six real assets\n", 1)[1].split("\n## ", 1)[0]
    references = _REFERENCE.findall(section)
    assert references
    for name, control in references:
        tree = ast.parse((PROJECT_ROOT / name).read_text(encoding="utf-8"))
        names = {
            node.name
            for node in tree.body
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        }
        assert control in names, f"missing control: {name}::{control}"
    router = Path("deploy/router/routeros/hygiene.rsc")
    assert "FN22-ROUTER" in (PROJECT_ROOT / router).read_text(encoding="utf-8")
    assert "user-only evidence OPEN" in section
