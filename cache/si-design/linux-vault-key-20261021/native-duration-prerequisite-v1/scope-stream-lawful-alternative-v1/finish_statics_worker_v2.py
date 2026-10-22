"""Preserve the first static RED, fix only cache test source, then source-only statics."""

import ast
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path.cwd()
HERE = Path(__file__).resolve().parent
LOGICAL = ("tests/architecture/rules/scope.py", "tests/unit/boundary/test_scope_rule.py")
HISTORY = HERE / "history-source-pre-statics-v2"
HISTORY.mkdir(exist_ok=False)
for logical in LOGICAL:
    target = HISTORY / logical
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes((HERE / "candidate" / logical).read_bytes())
for name in ("source-PREP-packet-worker-v1.json", "source-proposal-and-inverse-proof-worker-v1.json"):
    (HISTORY / name).write_bytes((HERE / name).read_bytes())

test = HERE / "candidate" / LOGICAL[1]
text = test.read_bytes().decode().replace("\r\n", "\n")
text = text.replace("import re\n", "")
text = text.replace("from typing import cast", "from typing import TYPE_CHECKING, cast")
text = text.replace("from tests.architecture.rules.scope import (", "from tests.architecture.rules.scope import (\n    _STREAM_IDENTIFIER,\n    _STREAM_WRITE_VERBS,\n    _docstring_ids,\n    _folded,\n    _http_call_findings,\n    _identifiers,\n    _joined,\n    _stream_literal_hit,")
anchor = "from tests.architecture.rules.sources import Violation, rules_of, scan_text\n"
text = text.replace(anchor, anchor + "\nif TYPE_CHECKING:\n    import re\n")
text = text.replace("class AliasedName(original_name):", "class AliasedName(ast.Name):\n            attr: str\n            name: str\n            body: list[ast.stmt]")
text = text.replace("    original_name, original_attribute, original_function = ast.Name, ast.Attribute, ast.FunctionDef", "    original_attribute, original_function = ast.Attribute, ast.FunctionDef")
text = text.replace("lambda node: [\"listen_key\"]", "lambda _node: [\"listen_key\"]")
text = text.replace("match=\"^generator raised StopIteration$\"", "match=r\"^generator raised StopIteration$\"")
text = text.replace("match=\"^before-generator$\"", "match=r\"^before-generator$\"")
text = text.replace("def identifiers(node: ast.AST) -> list[str]:", "def identifiers(_node: ast.AST) -> list[str]:")
text = text.replace("        class Name(str):\n            index: int", "        class Name(str):\n            __slots__ = (\"index\",)\n            index: int")
start = text.index("        values = [] if kind in")
end = text.index("        tree = ast.parse(\"x = 1\\n\")", start)
setup = text[start:end]
# Keep the concrete protocol fixtures but move them out of the assertion-bearing test.
factory = "def _native_empty_bypass_identifiers(kind: str, events: list[object]) -> Callable[[ast.AST], object]:\n" + "\n".join(line[4:] if line.startswith("    ") else line for line in setup.splitlines()) + "\n    return identifiers\n\n\n"
text = text[:start] + "        identifiers = _native_empty_bypass_identifiers(kind, events)\n\n" + text[end:]
insert = text.index("@pytest.mark.parametrize(\n    \"kind\",")
text = text[:insert] + factory + text[insert:]
test.write_bytes(text.encode())

RUN = HERE / "statics-run0002"
RUN.mkdir(exist_ok=False)
records = []
def execute(name: str, command: list[str], data: bytes | None = None) -> subprocess.CompletedProcess[bytes]:
    result = subprocess.run(command, input=data, capture_output=True, check=False)
    for suffix, raw in (("stdout", result.stdout), ("stderr", result.stderr)):
        (RUN / f"{name}.{suffix}.txt").write_bytes(raw)
    records.append({"name": name, "command": command, "input_sha256": hashlib.sha256(data).hexdigest() if data is not None else None, "exit_code": result.returncode, "stdout_sha256": hashlib.sha256(result.stdout).hexdigest(), "stderr_sha256": hashlib.sha256(result.stderr).hexdigest()})
    return result

ruff = str(ROOT / ".venv/Scripts/ruff.exe")
logical = LOGICAL[1]
# Formatting/import ordering affects only the new test imports/append; old definitions are
# checked independently below. Preserve both the incoming and formatted bytes.
raw = test.read_bytes()
fixed = execute("test-import-order", [ruff, "check", "--no-cache", "--select", "I", "--fix-only", "--stdin-filename", logical, "-"], raw)
if fixed.returncode:
    raise RuntimeError("import ordering failed")
formatted = execute("test-format", [ruff, "format", "--no-cache", "--stdin-filename", logical, "-"], fixed.stdout)
if formatted.returncode:
    raise RuntimeError("formatting failed")
test.write_bytes(formatted.stdout)
old = ast.parse((HERE / "preimages/current" / logical).read_bytes())
new = ast.parse(test.read_bytes())
old_defs = {n.name: ast.dump(n) for n in old.body if isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef)}
new_defs = {n.name: ast.dump(n) for n in new.body if isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef)}
if any(new_defs.get(name) != value for name, value in old_defs.items()):
    raise RuntimeError("an original test definition changed")
for number, logical in enumerate(LOGICAL):
    raw = (HERE / "candidate" / logical).read_bytes()
    execute(f"{number}-check", [ruff, "check", "--no-cache", "--stdin-filename", logical, "-"], raw)
    execute(f"{number}-format-check", [ruff, "format", "--no-cache", "--check", "--stdin-filename", logical, "-"], raw)
command = [str(ROOT / ".venv/Scripts/python.exe"), "-I", "-m", "mypy", "--strict", "--no-incremental", "--cache-dir", str(RUN / "mypy-cache"), "--follow-imports=silent"]
for logical in LOGICAL:
    command.extend(["--shadow-file", logical, str(HERE / "candidate" / logical)])
command.extend(LOGICAL)
execute("strict-mypy-shadow2", command)
(RUN / "receipt.json").write_bytes((json.dumps({"records": records, "original_test_definitions_AST_exact": True, "product_imports_or_pytest": False}, indent=2) + "\n").encode())
print(json.dumps({"checks": [{"name": row["name"], "exit_code": row["exit_code"]} for row in records]}))
