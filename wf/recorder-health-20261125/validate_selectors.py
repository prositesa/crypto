"""Validate explicit test paths and literal function selectors before Linux dispatch."""
from __future__ import annotations

import ast
import pathlib
import sys

def validate(root: pathlib.Path, selectors: list[str], *, dispatch: bool = False) -> None:
    root = root.resolve(strict=True)
    if not selectors:
        raise ValueError("explicit test selectors required")
    for selector in selectors:
        relative, separator, function = selector.partition("::")
        if not relative.startswith("tests/") or ".." in relative.split("/") or "\\" in relative:
            raise ValueError("explicit tests/ path required: " + selector)
        unresolved = root / relative
        path = unresolved.resolve(strict=True)
        if not path.is_relative_to(root) or unresolved.is_symlink() or unresolved.is_junction():
            raise ValueError("selector leaves source: " + selector)
        if not separator:
            if not (path.is_dir() or (path.is_file() and path.suffix == ".py")):
                raise ValueError("test module or directory required: " + selector)
            continue
        if not path.is_file() or path.suffix != ".py":
            raise ValueError("explicit tests/*.py path required: " + selector)
        if not dispatch and ("[" in function or "::" in function or not function.startswith("test_")):
            raise ValueError("pass a literal whole test function, without parameter IDs")
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=relative)
        nodes = tree.body
        parts = function.split("[", 1)[0].split("::")
        for index, name in enumerate(parts):
            matches = [node for node in nodes if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.name == name]
            if len(matches) != 1 or (index < len(parts) - 1 and not isinstance(matches[0], ast.ClassDef)):
                raise ValueError("source has no unique literal node: " + selector)
            nodes = matches[0].body


if __name__ == "__main__":
    arguments = sys.argv[1:]
    dispatch = "--dispatch" in arguments
    if dispatch:
        arguments.remove("--dispatch")
    try:
        validate(pathlib.Path(arguments[0]), arguments[1:], dispatch=dispatch)
    except (ValueError, OSError, IndexError) as exc:
        raise SystemExit("REFUSED: " + str(exc)) from None
    print("GREEN: explicit test paths and literal nodes match actual source")
