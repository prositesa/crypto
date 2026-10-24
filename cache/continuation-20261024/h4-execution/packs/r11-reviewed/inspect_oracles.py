"""Print only the bounded C2 first-pass oracle source; import no project code."""

import ast
import json
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
BASE = ROOT / ".cache/continuation-20261024"
SOURCE = BASE / "linux-archives/P4-RESIDUAL-CLOSURE/source"
INPUT = BASE / "h4-execution/packs/root-legacy/R11-static-catalogue.json"
pack = json.loads(INPUT.read_bytes())
selected = sorted({selector for row in pack["mutations"][:11] for selector in row["namedprimary_nodes"]})
for selector in selected:
    name, function = selector.split("::", 1)
    function = function.split("[", 1)[0]
    text = (SOURCE / name).read_text(encoding="utf-8")
    node = next(item for item in ast.parse(text).body if isinstance(item, ast.FunctionDef) and item.name == function)
    first = min([node.lineno, *(item.lineno for item in node.decorator_list)])
    print("\n" + selector + ":" + str(first))
    print("".join(text.splitlines(keepends=True)[first - 1:node.end_lineno]))
