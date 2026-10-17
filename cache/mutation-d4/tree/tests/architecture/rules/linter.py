"""Run import-linter on the real tree and on deliberately violating mini trees.

The linter runs in a child process: ``grimp`` resolves package locations with ``find_spec``, which
answers from ``sys.modules`` first, so an in-process run could never look at a fixture tree while
the real packages are imported. The child gets ``PYTHONPATH=<tree>/src`` and a copy of the real
pyproject.toml, so the fixture is judged by exactly the contracts that guard the real tree.
"""

import os
import re
import shutil
import subprocess
import sys
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from tests.architecture.rules.sources import SRC_ROOT
from tests.conftest import PROJECT_ROOT

_DRIVER = (
    "import sys\n"
    "from importlinter.cli import lint_imports\n"
    "sys.exit(lint_imports(no_cache=True, no_logo=True))\n"
)
_VERDICT = re.compile(r"^(?P<name>.+) (?P<verdict>KEPT|BROKEN)\s*$")
_ANALYZED = re.compile(r"^Analyzed (?P<files>\d+) files, (?P<edges>\d+) dependencies\.\s*$")
KEPT = "KEPT"
BROKEN = "BROKEN"


@dataclass(frozen=True, slots=True)
class LinterRun:
    """What one ``lint-imports`` run said."""

    returncode: int
    verdicts: Mapping[str, str]
    files: int
    edges: int
    output: str

    def broken(self) -> set[str]:
        """Names of the contracts reported BROKEN."""
        return {name for name, verdict in self.verdicts.items() if verdict == BROKEN}


def parse_output(output: str, returncode: int) -> LinterRun:
    """Read the contract verdicts and the size of the analysed graph from the CLI output."""
    verdicts: dict[str, str] = {}
    files = edges = 0
    for line in output.splitlines():
        if matched := _VERDICT.match(line):
            verdicts[matched["name"]] = matched["verdict"]
        elif analysed := _ANALYZED.match(line):
            files, edges = int(analysed["files"]), int(analysed["edges"])
    return LinterRun(returncode, verdicts, files, edges, output)


def run_import_linter(project: Path) -> LinterRun:
    """Run the linter in ``project`` (pyproject.toml at its root, packages under ``src/``)."""
    environment = {
        **os.environ,
        "PYTHONPATH": str(project / "src"),
        "PYTHONIOENCODING": "utf-8",
        "PYTHONDONTWRITEBYTECODE": "1",
        "COLUMNS": "1000",
        "NO_COLOR": "1",
    }
    done = subprocess.run(
        [sys.executable, "-c", _DRIVER],
        cwd=project,
        env=environment,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    return parse_output(done.stdout + done.stderr, done.returncode)


def build_fixture_project(root: Path, files: Mapping[str, str]) -> Path:
    """Create a mini tree: the real pyproject.toml, an empty mirror of every package, ``files``.

    ``files`` maps a path relative to ``src/`` to its source text. The mirror holds only empty
    ``__init__.py`` files, so the fixture cannot inherit a violation from the real code.
    """
    shutil.copyfile(PROJECT_ROOT / "pyproject.toml", root / "pyproject.toml")
    for init in sorted(SRC_ROOT.rglob("__init__.py")):
        target = root / "src" / init.relative_to(SRC_ROOT)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("", encoding="utf-8")
    for relative, text in files.items():
        target = root / "src" / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
    return root
