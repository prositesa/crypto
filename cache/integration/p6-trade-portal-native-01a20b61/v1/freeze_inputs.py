"""Static import/resource closure only; never import product or open bootstrap files."""

import ast
import hashlib
import json
import subprocess
import sys
from pathlib import Path

PACKET = Path(__file__).parent
ROOT = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-phase-join-01a20b61")
BASE = "59016bd750c82c31467cf7a4bf73207fda908a67"


def git(*args: str, data: bytes | None = None) -> bytes:
    return subprocess.run(["git", "-C", str(ROOT), *args], input=data, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, check=True).stdout


names = git("ls-tree", "-r", "--name-only", "-z", BASE).decode().split("\0")
python_names = [name for name in names if name.endswith(".py") and name.startswith(("src/", "tests/"))]
modules = {}
for name in python_names:
    module = name.removeprefix("src/").removesuffix(".py").replace("/", ".")
    if module.endswith(".__init__"):
        module = module.removesuffix(".__init__")
    modules[module] = name
fixture_module = "tests.unit.service.trade_portal_native_controls"
fixture_name = "tests/unit/service/trade_portal_native_controls.py"
modules[fixture_module] = fixture_name

# Only Python module bytes are read. No existing bootstrap*.toml is opened/hashed.
batch = git("cat-file", "--batch", data="".join(BASE + ":" + name + "\n" for name in python_names).encode())
contents = {}
offset = 0
for name in python_names:
    stop = batch.index(b"\n", offset)
    _oid, kind, width = batch[offset:stop].split()
    if kind != b"blob":
        raise ValueError("non-blob source")
    size = int(width)
    contents[name] = batch[stop + 1:stop + 1 + size]
    offset = stop + size + 2
if offset != len(batch):
    raise ValueError("batch framing")
contents[fixture_name] = (PACKET / "source" / fixture_name).read_bytes()
queue = [fixture_module]
visited = set()
external = set()
while queue:
    module = queue.pop()
    if module in visited:
        continue
    name = modules.get(module)
    if name is None:
        external.add(module.split(".")[0])
        continue
    visited.add(module)
    package = module if name.endswith("/__init__.py") else module.rpartition(".")[0]
    parent = package
    while parent:
        if parent in modules and parent not in visited:
            queue.append(parent)
        parent = parent.rpartition(".")[0]
    tree = ast.parse(contents[name], filename=name)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            queue.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                parts = package.split(".")
                prefix = ".".join(parts[:len(parts) - node.level + 1])
                source = ".".join(filter(None, (prefix, node.module)))
            else:
                source = node.module or ""
            if source:
                queue.append(source)
            for alias in node.names:
                candidate = source + "." + alias.name
                if candidate in modules:
                    queue.append(candidate)
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "import_module":
            if node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
                queue.append(node.args[0].value)

export = {modules[module] for module in visited}
export.update(name for name in names if name.startswith(("src/trader_dash/static/", "tests/unit/domain/data/")))
export.add("scripts/linux_trade_portal_control.py")
if any(Path(name).name.lower().startswith("bootstrap") and name.lower().endswith(".toml") for name in export):
    raise ValueError("bootstrap source capture refused")
source_pins = {name: hashlib.sha256(contents[name]).hexdigest() for name in sorted(export) if name in contents}
non_python = sorted(export - contents.keys() - {"scripts/linux_trade_portal_control.py"})
for name in non_python:
    value = git("cat-file", "blob", BASE + ":" + name)
    source_pins[name] = hashlib.sha256(value).hexdigest()
helper = PACKET / "source/scripts/linux_trade_portal_control.py"
text = helper.read_text()
if "EXPORT_SOURCE = " in text:
    start = text.index("EXPORT_SOURCE = ")
    end = text.index("\n\n", start)
    text = text[:start] + text[end + 2:]
marker = "\n\ndef require("
definition = "\n\nEXPORT_SOURCE = (\n" + "".join("    " + repr(name) + ",\n" for name in sorted(export)) + ")\n"
if text.count(marker) != 1:
    raise ValueError("helper boundary moved")
text = text.replace(marker, definition + marker)
helper.write_text(text, encoding="utf-8", newline="\n")
third_party = sorted(external - sys.stdlib_module_names - {"__future__"})
result = {"base": BASE, "runtime": "UNRUN", "method": "static import closure including TYPE_CHECKING + exact declared assets/market fixture JSON", "python_modules": len(visited), "export_files": len(export), "external_roots": third_party, "source_sha256": source_pins, "unresolved_dynamic_import_limit": "official exact Linux run remains necessary; no static closure is runtime credit"}
(PACKET / "source-input-closure.json").write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
print("Static modules", len(visited), "export", len(export), "third-party", third_party)
