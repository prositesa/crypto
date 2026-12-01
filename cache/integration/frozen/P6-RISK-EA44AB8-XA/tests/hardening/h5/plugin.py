"""P5 H5 child plugin: compile one target module from its source with one anchor replaced.

Loaded only in the child pytest process (``-p tests.hardening.h5.plugin``, by runner.py), in the
baseline runs as well as the mutant run, so the two command lines differ in nothing but the
environment. Without ``H5_ROW`` it does nothing. With ``H5_ROW`` (a RUN row of the catalogue in
``H5_CATALOGUE``, default ``rows/``) and ``H5_MARK`` (the applied-marker path) it puts a
meta-path finder in front of every other finder, at plugin import, before any conftest or test
module is imported:

* the finder answers only the row's module, takes the spec the remaining finders give and
  swaps in ``MutantLoader``; a module that is already imported is refused (it could not be
  mutated), and so is a target that is not a ``.py`` source file;
* the loader reads the target's bytes, replaces the anchor (refused unless it occurs exactly
  once, catalogue.make_mutant), compiles the mutated text under the real file name and runs
  it in the module; it never reads or writes a bytecode cache and never writes the source;
* the applied marker (row, module, origin, file, source and mutated SHA-256 and the import
  outcome: ``pending``, ``ok`` or the exception type that ended the import) is written when the
  mutated module is compiled and again when its import ends.
"""

import json
import os
import sys
from collections.abc import Mapping, Sequence
from importlib.machinery import ModuleSpec, SourceFileLoader
from pathlib import Path
from types import CodeType, ModuleType
from typing import Final, override

from tests.hardening.h5.catalogue import (
    CATALOGUE_ENV,
    MARK_ENV,
    ROW_ENV,
    ROWS,
    Kind,
    Mutant,
    Row,
    load_catalogue,
    make_mutant,
)

IMPORT_PENDING: Final = "pending"
IMPORT_OK: Final = "ok"


class MutantLoader(SourceFileLoader):
    """A source loader that compiles the row's mutant instead of the file's text."""

    def __init__(self, fullname: str, path: str, row: Row, mark: Path) -> None:
        super().__init__(fullname, path)
        self._row = row
        self._mark = mark

    def _mutant(self) -> Mutant:
        try:
            return make_mutant(self._row, self.path, self.get_data(self.path))
        except ValueError as error:
            raise ImportError(f"H5 refused row {self._row.row_id}: {error}") from error

    def _write_mark(self, mutant: Mutant, outcome: str) -> None:
        document = {**mutant.identity(), "import": outcome}
        self._mark.write_text(json.dumps(document, sort_keys=True) + "\n", encoding="utf-8")

    @override
    def get_code(self, fullname: str) -> CodeType:
        """The mutant's code object, compiled fresh (no bytecode cache read or written)."""
        if fullname != self.name:
            raise ImportError(f"H5 loader for {self.name} asked for {fullname}")
        return compile(self._mutant().mutated, self.path, "exec", dont_inherit=True)

    @override
    def exec_module(self, module: ModuleType) -> None:
        """Run the mutant in ``module`` and record the applied marker around it."""
        mutant = self._mutant()
        self._write_mark(mutant, IMPORT_PENDING)
        try:
            code = compile(mutant.mutated, self.path, "exec", dont_inherit=True)
            exec(code, module.__dict__)  # noqa: S102 - the in-memory mutant of a RUN row
        except BaseException as error:
            self._write_mark(mutant, type(error).__name__)
            raise
        self._write_mark(mutant, IMPORT_OK)


class MutantFinder:
    """The first meta-path finder: the row's module goes to ``MutantLoader``, nothing else."""

    def __init__(self, row: Row, mark: Path) -> None:
        if row.module is None:
            raise ValueError(f"row {row.row_id!r} names no module")
        self._row = row
        self._module = row.module
        self._mark = mark

    def find_spec(
        self, fullname: str, path: Sequence[str] | None, target: ModuleType | None = None
    ) -> ModuleSpec | None:
        """The real spec of the row's module with the mutant loader; None for any other name."""
        if fullname != self._module:
            return None
        spec: ModuleSpec | None = None
        for finder in sys.meta_path:
            if finder is self:
                continue
            spec = finder.find_spec(fullname, path, target)
            if spec is not None:
                break
        if spec is None:
            return None
        origin = spec.origin
        if origin is None or not spec.has_location or not origin.endswith(".py"):
            raise ImportError(f"H5 target {fullname} is not a .py source file ({origin!r})")
        spec.loader = MutantLoader(fullname, origin, self._row, self._mark)
        return spec


def install(environment: Mapping[str, str]) -> MutantFinder | None:
    """Put the mutant finder of ``environment``'s row first on ``sys.meta_path`` (None: none)."""
    row_id = environment.get(ROW_ENV)
    if row_id is None:
        return None
    mark = environment.get(MARK_ENV)
    if not mark:
        raise RuntimeError(f"{ROW_ENV} without {MARK_ENV}: the mutant could not be proven")
    catalogue = load_catalogue(Path(environment.get(CATALOGUE_ENV) or ROWS))
    row = catalogue.row(row_id)
    if row.kind is not Kind.RUN or row.module is None:
        raise RuntimeError(f"row {row_id!r} is not a RUN row")
    if row.module in sys.modules:
        raise RuntimeError(f"{row.module} was imported before H5 could mutate it")
    finder = MutantFinder(row, Path(mark))
    sys.meta_path.insert(0, finder)
    return finder


FINDER: Final = install(os.environ)
