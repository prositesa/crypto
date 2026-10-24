"""Print current named oracle source for read-only review; execute no project code."""

import ast
import json
from pathlib import Path
import sys

ROOT = Path("C:/Users/NSDAA/CRYPTO")
SOURCE = ROOT / ".cache/continuation-20261024/linux-archives/P4-RESIDUAL-CLOSURE/source"
TABLE = ROOT / ".cache/continuation-20261024/h4-execution/packs/root-legacy/R10-static-catalogue.json"
pack = json.loads(TABLE.read_bytes())
selected = sorted({node for row in pack["mutations"] for node in row.get("namedprimary_nodes", [])})
files = sorted({node.split("::")[0] for node in selected})
for file in files:
    if len(sys.argv) > 1 and not any(part in file for part in sys.argv[1:]):
        continue
    text = (SOURCE / file).read_text(encoding="utf-8")
    lines = text.splitlines(keepends=True)
    tree = ast.parse(text)
    for selector in selected:
        path, name = selector.split("::", 1)
        if path != file:
            continue
        name = name.split("[", 1)[0]
        node = next(item for item in tree.body if isinstance(item, ast.FunctionDef) and item.name == name)
        first = min([node.lineno, *(item.lineno for item in node.decorator_list)])
        print("\n" + selector + ":" + str(first))
        print("".join(lines[first - 1:node.end_lineno]))
