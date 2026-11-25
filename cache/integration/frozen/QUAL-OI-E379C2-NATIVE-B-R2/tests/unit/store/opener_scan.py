"""Static scan for database openers and database imports (AR-D-07 enforcement, SW-1, SW-3, SW-4).

ARCHITECTURE.md AR-D-07 "Enforcement": "a CI test over every connection opener and the import
graph". This module is the analysis; ``test_single_writer.py`` runs it over ``src/`` and over
planted violations (a scan that cannot fail proves nothing).
"""

import ast
from dataclasses import dataclass

# Fully qualified names of callables that open a database (SQLite directly, or an engine).
OPENER_CALLS = frozenset(
    {
        "sqlite3.connect",
        "sqlite3.Connection",
        "sqlite3.dbapi2.connect",
        "sqlite3.dbapi2.Connection",
        "apsw.Connection",
        "aiosqlite.connect",
        "sqlalchemy.create_engine",
        "sqlalchemy.engine.create_engine",
        "sqlalchemy.create_async_engine",
        "sqlalchemy.ext.asyncio.create_async_engine",
        "sqlalchemy.ext.asyncio.engine.create_async_engine",
    }
)
# Top-level modules a package must not import when it never touches a database (SW-4).
DATABASE_MODULES = frozenset({"sqlite3", "apsw", "aiosqlite", "sqlalchemy", "alembic"})
STORE_MODULE = "trader.store"


@dataclass(frozen=True)
class Finding:
    """One place in a source file."""

    line: int
    what: str


def _import_table(tree: ast.AST) -> dict[str, str]:
    """Map every local name an import binds to the fully qualified name it refers to."""
    table: dict[str, str] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                table[alias.asname or alias.name.split(".")[0]] = (
                    alias.name if alias.asname else alias.name.split(".")[0]
                )
        elif isinstance(node, ast.ImportFrom) and node.module is not None and node.level == 0:
            for alias in node.names:
                table[alias.asname or alias.name] = f"{node.module}.{alias.name}"
    return table


def _dotted(node: ast.expr) -> str | None:
    """``a.b.c`` for a Name/Attribute chain, else None."""
    parts: list[str] = []
    current: ast.expr = node
    while isinstance(current, ast.Attribute):
        parts.append(current.attr)
        current = current.value
    if not isinstance(current, ast.Name):
        return None
    parts.append(current.id)
    return ".".join(reversed(parts))


def find_openers(source: str) -> list[Finding]:
    """Calls in ``source`` that open a database connection or create an engine."""
    tree = ast.parse(source)
    imports = _import_table(tree)
    findings: list[Finding] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        dotted = _dotted(node.func)
        if dotted is None:
            continue
        head, _, rest = dotted.partition(".")
        resolved = imports.get(head)
        full = dotted if resolved is None else (f"{resolved}.{rest}" if rest else resolved)
        if full in OPENER_CALLS:
            findings.append(Finding(node.lineno, full))
    return findings


def find_database_imports(source: str) -> list[Finding]:
    """Imports of a database module or of ``trader.store`` in ``source``."""
    tree = ast.parse(source)
    findings: list[Finding] = []
    for node in ast.walk(tree):
        names: list[str] = []
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module is not None and node.level == 0:
            names = [node.module, *(f"{node.module}.{alias.name}" for alias in node.names)]
        else:
            continue
        for name in names:
            top = name.split(".")[0]
            if (
                top in DATABASE_MODULES
                or name == STORE_MODULE
                or name.startswith(STORE_MODULE + ".")
            ):
                findings.append(Finding(node.lineno, name))
    return findings


def is_read_only_opener_file(source: str) -> bool:
    """A file outside ``store/`` may open a database only if it spells out the read-only rules."""
    return "mode=ro" in source and "query_only" in source
