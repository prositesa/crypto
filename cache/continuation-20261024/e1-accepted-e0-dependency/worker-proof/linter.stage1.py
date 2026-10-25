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
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from tests.architecture.rules.sources import SRC_ROOT
from tests.conftest import PROJECT_ROOT

<<<<<<<<< Temporary merge branch 1
_DRIVER = """
import hashlib
import importlib.util
import json
from pathlib import Path
import os
import sys
import tomllib
from importlinter.cli import lint_imports

status = lint_imports(no_cache=True, no_logo=True)
configuration = tomllib.loads(Path('pyproject.toml').read_text(encoding='utf-8'))
plugin = sys.modules.get('tests.architecture.rules.exec_static')
plugin_path = Path(plugin.__file__).resolve() if plugin is not None else None
proof = {
    'plugin': None if plugin_path is None else {
        'path': plugin_path.as_posix(),
        'sha256': hashlib.sha256(plugin_path.read_bytes()).hexdigest(),
    },
    'pythonpath': os.environ['PYTHONPATH'].split(os.pathsep),
    'roots': {},
}
for name in configuration['tool']['importlinter']['root_packages']:
    spec = importlib.util.find_spec(name)
    origin = None if spec is None or spec.origin is None else Path(spec.origin).resolve()
    proof['roots'][name] = {
        'origin': None if origin is None else origin.as_posix(),
        'sha256': None if origin is None else hashlib.sha256(origin.read_bytes()).hexdigest(),
        'locations': [] if spec is None or spec.submodule_search_locations is None else [
            Path(value).resolve().as_posix() for value in spec.submodule_search_locations
        ],
    }
print('LINTER-PROVENANCE ' + json.dumps(proof, sort_keys=True))
sys.exit(status)
=========
_DRIVER = """import importlib.machinery
import importlib.util
import json
from pathlib import Path
import sys
import tomllib
with open("pyproject.toml", "rb") as config_file:
    config = tomllib.load(config_file)["tool"]["importlinter"]
source_root = Path("src").resolve()
origins = {}
for name in config["root_packages"]:
    spec = importlib.util.find_spec(name)
    expected = source_root / name / "__init__.py"
    if spec is None or spec.origin is None or Path(spec.origin).resolve() != expected:
        raise RuntimeError("fixture package origin mismatch: " + name)
    origins[name] = str(Path(spec.origin).resolve())
plugin_name = "tests.architecture.rules.vault_crypto"
plugin = importlib.util.find_spec(plugin_name)
expected_plugin = Path(sys.argv[1]).resolve()
if plugin is None or plugin.origin is None or Path(plugin.origin).resolve() != expected_plugin:
    raise RuntimeError("vault primitive contract origin mismatch")
origins[plugin_name] = str(expected_plugin)
print("IMPORT_LINTER_ORIGINS " + json.dumps(origins, sort_keys=True), flush=True)
if sys.argv[2] == "fixture":
    source_origins = {}
    for path in sorted(source_root.rglob("*.py")):
        if not path.read_bytes():
            continue
        relative = path.relative_to(source_root)
        if path.name == "__init__.py":
            module = ".".join(relative.parts[:-1])
            search = path.parent.parent
        else:
            module = ".".join((*relative.parts[:-1], path.stem))
            search = path.parent
        spec = importlib.machinery.PathFinder.find_spec(module, [str(search)])
        if spec is None or spec.origin is None or Path(spec.origin).resolve() != path.resolve():
            raise RuntimeError("fixture producer origin mismatch: " + module)
        source_origins[module] = str(path.resolve())
    print("IMPORT_LINTER_SOURCES " + json.dumps(source_origins, sort_keys=True), flush=True)
from importlinter.cli import lint_imports
sys.exit(lint_imports(no_cache=True, no_logo=True))
>>>>>>>>> Temporary merge branch 2
"""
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
<<<<<<<<< Temporary merge branch 1
        # Product roots always resolve in the complete fixture mirror. Only its test-side
        # custom contract is loaded from the real tested checkout, never PROJECT_ROOT/src.
=========
        # The fixture's regular packages win. Only the test plugin comes from the
        # repository root; adding PROJECT_ROOT/src would permit source fallback.
>>>>>>>>> Temporary merge branch 2
        "PYTHONPATH": os.pathsep.join((str(project / "src"), str(PROJECT_ROOT))),
        "PYTHONIOENCODING": "utf-8",
        "PYTHONDONTWRITEBYTECODE": "1",
        "COLUMNS": "1000",
        "NO_COLOR": "1",
    }
    done = subprocess.run(
        [
            sys.executable,
            "-c",
            _DRIVER,
            str(PROJECT_ROOT / "tests/architecture/rules/vault_crypto.py"),
            "real" if project.resolve() == PROJECT_ROOT.resolve() else "fixture",
        ],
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
    with (root / "pyproject.toml").open("rb") as handle:
        roots = tomllib.load(handle)["tool"]["importlinter"]["root_packages"]
    for name in roots:
        init = root / "src" / name / "__init__.py"
        if not init.is_file():
            raise ValueError(f"fixture root package is not a regular package: {name}")
    return root
