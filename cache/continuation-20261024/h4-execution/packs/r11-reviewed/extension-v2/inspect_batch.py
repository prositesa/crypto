"""Read-only source extraction for previously unreviewed R11 C3 oracles."""

import ast
import json
from pathlib import Path
import sys

ROOT = Path("C:/Users/NSDAA/CRYPTO")
BASE = ROOT / ".cache/continuation-20261024"
SOURCE = BASE / "linux-archives/P4-RESIDUAL-CLOSURE/source"
INPUT = BASE / "h4-execution/packs/r11-reviewed/catalogue.json"
pack = json.loads(INPUT.read_bytes())
selected = sorted({selector.split("[", 1)[0] for row in pack["mutations"] if row["origin"]["id"].startswith("C3-") for selector in row["primary_nodes"]})
for selector in selected:
    name, function = selector.split("::", 1)
    if len(sys.argv) > 1 and not any(part in name for part in sys.argv[1:]):
        continue
    text = (SOURCE / name).read_text(encoding="utf-8")
    node = next(item for item in ast.parse(text).body if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)) and item.name == function)
    first = min([node.lineno, *(item.lineno for item in node.decorator_list)])
    print("\n" + selector + ":" + str(first))
    print("".join(text.splitlines(keepends=True)[first - 1:node.end_lineno]))
