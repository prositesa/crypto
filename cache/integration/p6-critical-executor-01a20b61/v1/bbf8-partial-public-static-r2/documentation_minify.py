"""Pure AST documentation transform; never executes an input program."""

from __future__ import annotations
import ast
import copy
import hashlib
from typing import Any


def transform(source: str) -> tuple[str, dict[str, Any]]:
    tree = ast.parse(source)
    before = ast.dump(tree, include_attributes=False)
    removed: list[tuple[ast.AST, ast.stmt]] = []
    details: list[dict[str, Any]] = []
    preserved: list[dict[str, str]] = []
    for node in list(ast.walk(tree)):
        if not isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        body = node.body
        if not body or not isinstance(body[0], ast.Expr):
            continue
        expression = body[0]
        if not isinstance(expression.value, ast.Constant) or not isinstance(
            expression.value.value, str
        ):
            continue
        name = getattr(node, "name", "<module>")
        if getattr(node, "decorator_list", []):
            preserved.append({"name": name, "reason": "decorated"})
            continue
        if not isinstance(node, ast.Module) and len(body) == 1:
            preserved.append({"name": name, "reason": "sole-body"})
            continue
        removed.append((node, copy.deepcopy(expression)))
        details.append(
            {
                "kind": type(node).__name__,
                "name": name,
                "line": expression.lineno,
                "text": expression.value.value,
            }
        )
        del body[0]
    encoded = ast.unparse(tree)
    assert ast.dump(ast.parse(encoded), include_attributes=False) == ast.dump(
        tree, include_attributes=False
    )
    for restored_node, saved_expression in removed:
        assert isinstance(
            restored_node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
        )
        restored_node.body.insert(0, saved_expression)
    assert ast.dump(tree, include_attributes=False) == before
    return (
        encoded,
        {
            "input_sha256": hashlib.sha256(source.encode()).hexdigest(),
            "output_sha256": hashlib.sha256(encoded.encode()).hexdigest(),
            "removed": details,
            "preserved": preserved,
            "AST_exact_after_restoring_only_removed_documentation": True,
        },
    )
