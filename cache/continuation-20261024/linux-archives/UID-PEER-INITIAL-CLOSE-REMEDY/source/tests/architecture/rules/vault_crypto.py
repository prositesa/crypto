"""Direct primitive imports outside admin: an AST contract for external submodules.

import-linter's native forbidden contract supports external *root* packages only.
This separate contract checks the two documented dotted primitive prefixes while
leaving every original graph contract, including the Win32 rule, unchanged.
"""

import ast
import keyword
import os
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, cast

from importlinter.application import output
from importlinter.domain import fields
from importlinter.domain.contract import Contract, ContractCheck, InvalidContractOptions

if TYPE_CHECKING:
    from grimp import ImportGraph


class PrimitiveScanError(ValueError):
    """The configured source cannot be checked completely; never a kept result."""


@dataclass(frozen=True, slots=True)
class PrimitiveImport:
    """One actual, direct AST import of a forbidden dotted prefix."""

    path: str
    line: int
    module: str


def _module_name(value: str) -> bool:
    parts = value.split(".")
    return len(parts) >= 2 and all(
        part.isidentifier() and not keyword.iskeyword(part) for part in parts
    )


def _literal_names(values: Iterable[str], *, option: str) -> tuple[str, ...]:
    names = tuple(sorted(values))
    if not names or any(not _module_name(name) for name in names):
        raise PrimitiveScanError(f"{option} requires nonempty literal dotted module names")
    return names


def scan_primitive_imports(
    source: str, *, label: str, forbidden_modules: Iterable[str]
) -> tuple[PrimitiveImport, ...]:
    """Scan all AST depths; aliases/from-member spellings retain exact dot boundaries."""
    prefixes = _literal_names(forbidden_modules, option="forbidden_modules")
    try:
        tree = ast.parse(source, filename=label)
    except (SyntaxError, ValueError) as error:
        raise PrimitiveScanError(f"cannot parse {label}") from error
    findings: set[PrimitiveImport] = set()
    names: Iterable[str]
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names = (alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and not node.level and node.module:
            names = (node.module, *(f"{node.module}.{alias.name}" for alias in node.names))
        else:
            continue
        for name in names:
            if any(name == prefix or name.startswith(prefix + ".") for prefix in prefixes):
                findings.add(PrimitiveImport(label, node.lineno, name))
    return tuple(sorted(findings, key=lambda row: (row.path, row.line, row.module)))


def _walk_error(error: OSError) -> None:
    raise PrimitiveScanError("cannot enumerate a configured source package") from error


def scan_primitive_packages(
    project: Path, *, source_modules: Iterable[str], forbidden_modules: Iterable[str]
) -> tuple[PrimitiveImport, ...]:
    """Read only the declared regular packages from this project's own src directory."""
    sources = _literal_names(source_modules, option="source_modules")
    prefixes = _literal_names(forbidden_modules, option="forbidden_modules")
    root = (project / "src").resolve()
    if not root.is_dir():
        raise PrimitiveScanError("project src directory is missing")
    findings: list[PrimitiveImport] = []
    paths: set[Path] = set()
    for name in sources:
        package = root.joinpath(*name.split("."))
        if not package.resolve().is_relative_to(root):
            raise PrimitiveScanError("source package leaves this project's src directory")
        if not package.is_dir() or not (package / "__init__.py").is_file():
            raise PrimitiveScanError(f"source package is missing: {name}")
        for directory, subdirectories, filenames in os.walk(package, onerror=_walk_error):
            parent = Path(directory)
            if any((parent / child).is_symlink() for child in subdirectories):
                raise PrimitiveScanError("source package contains a linked directory")
            paths.update(parent / child for child in filenames if child.endswith(".py"))
    for path in sorted(paths):
        if not path.resolve().is_relative_to(root):
            raise PrimitiveScanError("source path leaves this project's src directory")
        label = path.relative_to(root).as_posix()
        try:
            source = path.read_text(encoding="utf-8")
        except (OSError, UnicodeError) as error:
            raise PrimitiveScanError(f"cannot read {label}") from error
        findings.extend(scan_primitive_imports(source, label=label, forbidden_modules=prefixes))
    return tuple(findings)


class VaultPrimitiveImportContract(Contract):
    """Supported import-linter extension for direct cipher/KDF imports outside admin."""

    source_modules = fields.SetField(subfield=fields.StringField())
    forbidden_modules = fields.SetField(subfield=fields.StringField())

    def validate(self) -> None:
        errors: dict[str, str] = {}
        for option in ("source_modules", "forbidden_modules"):
            try:
                _literal_names(getattr(self, option), option=option)
            except PrimitiveScanError as error:
                errors[option] = str(error)
        if errors:
            raise InvalidContractOptions(errors)

    def check(self, graph: "ImportGraph", verbose: bool) -> ContractCheck:
        del graph, verbose
        try:
            findings = scan_primitive_packages(
                Path.cwd(),
                source_modules=cast("Iterable[str]", self.source_modules),
                forbidden_modules=cast("Iterable[str]", self.forbidden_modules),
            )
        except (OSError, PrimitiveScanError) as error:
            return ContractCheck(kept=False, metadata={"violations": [str(error)]})
        violations = [f"{row.path}:{row.line}: imports {row.module}" for row in findings]
        return ContractCheck(kept=not violations, metadata={"violations": violations})

    def render_broken_contract(self, check: ContractCheck) -> None:
        for violation in check.metadata["violations"]:
            output.print_error(violation)
