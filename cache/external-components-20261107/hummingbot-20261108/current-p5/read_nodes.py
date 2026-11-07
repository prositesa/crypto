"""Read immutable git or retained public text as DATA; never import a subject."""
import ast
import hashlib
import json
from pathlib import Path
import subprocess
import sys

Q = Path(__file__).resolve().parent
ref, path, *names = sys.argv[1:]
if ref == "primary":
    data = (Q / "primary" / path).read_bytes()
else:
    data = subprocess.run(["git", "show", f"{ref}:{path}"], check=True, capture_output=True).stdout
text = data.decode("utf-8")
tree = ast.parse(text)
lines = text.splitlines()
found = []
for node in ast.walk(tree):
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.name in names:
        first = min([node.lineno] + [d.lineno for d in getattr(node, "decorator_list", [])])
        source = "\n".join(lines[first - 1:node.end_lineno])
        found.append({"name": node.name, "start": first, "end": node.end_lineno,
                      "ast_sha256": hashlib.sha256(ast.dump(node, include_attributes=False).encode("utf-8")).hexdigest(),
                      "source": source})
assert set(names) == {node["name"] for node in found}, (path, set(names) - {node["name"] for node in found})
record = {"ref": ref, "path": path, "file_sha256": hashlib.sha256(data).hexdigest(), "nodes": found}
target = Q / "qualified-nodes" / (ref[:12] + "-" + path.replace("/", "__") + ".json")
target.parent.mkdir(parents=True, exist_ok=True)
if target.exists():
    old = json.loads(target.read_text(encoding="utf-8"))
    assert old["file_sha256"] == record["file_sha256"]
    for node in old["nodes"]:
        if (node["name"], node["start"]) not in {(n["name"], n["start"]) for n in found}:
            found.append(node)
    record["nodes"] = sorted(found, key=lambda n: n["start"])
target.write_bytes((json.dumps(record, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))
for node in found:
    if node["name"] in names:
        print(f"{path}:{node['start']}-{node['end']}\n{node['source']}\n")
