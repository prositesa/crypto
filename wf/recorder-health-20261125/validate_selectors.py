"""Validate top-level function selectors from source AST before official dispatch."""
from __future__ import annotations

import ast
import pathlib
import sys

root = pathlib.Path(sys.argv[1]).resolve(strict=True)
for selector in sys.argv[2:]:
    relative, separator, function = selector.partition("::")
    if not separator or "[" in function or not function.startswith("test_"):
        raise SystemExit("REFUSED: pass a literal whole test function, without parameter IDs")
    if not relative.startswith("tests/") or not relative.endswith(".py"):
        raise SystemExit("REFUSED: explicit tests/*.py path required")
    path = (root / relative).resolve(strict=True)
    if not path.is_relative_to(root) or path.is_symlink():
        raise SystemExit("REFUSED: selector leaves source")
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=relative)
    matches = [node for node in tree.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == function]
    if len(matches) != 1:
        raise SystemExit("REFUSED: source has no unique literal function: " + selector)
print("GREEN: literal selector functions match actual source AST")
