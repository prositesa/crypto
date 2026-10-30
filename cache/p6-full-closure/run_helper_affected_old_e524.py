from pathlib import Path
import ast
import hashlib
import json
import subprocess
import sys

root = Path("C:/Users/NSDAA/CRYPTO")
base = root / ".cache/p6-full-closure/installed-projection-v1/helper-generation-source-v1"
target = base / "native-source4-e524"
source = target / "source"
manifest = json.loads((target / "manifest.json").read_text(encoding="utf-8"))
assert manifest["head"] == "e5247d739e9b16b92200a5e96c5d2d9a105ced02"
assert manifest["archive_sha256"] == "b5ea02f813a7de456d2b30e4c34d04e75f85d9afd567ebabadf98d9b4a498e5c"
map_path = base / "affected-native-selector-basis-934-244.json"
assert hashlib.sha256(map_path.read_bytes()).hexdigest() == "37544da41a7c55eef2861b0ba27dee4744a629dfac037f51f875cb96c4863e38"
packet = json.loads(map_path.read_text(encoding="utf-8"))
exclude = "tests/unit/deploy/test_brain_image.py::test_kernel_source_identity_pin_tracks_final_image_bytes"
selected = []
expected_cases = 0
for row in packet["selectors"]:
    if row["category"] != "affected_ordinary" or row["selector"] == exclude:
        continue
    data = (source / row["path"]).read_bytes()
    assert hashlib.sha256(data).hexdigest() == row["module_sha256"], row["path"]
    tree = ast.parse(data.decode("utf-8"), filename=row["path"])
    nodes = [node for node in tree.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == row["function"]]
    assert len(nodes) == 1
    digest = hashlib.sha256(ast.dump(nodes[0], include_attributes=False).encode("utf-8")).hexdigest()
    assert digest == row["function_AST_sha256"], row["selector"]
    selected.append(row["selector"])
    expected_cases += row["literal_case_count"]
assert len(selected) == 25 and len(set(selected)) == 25 and expected_cases == 43
label = "P6-HELPER-GENERATION-OLD43-E524"
subprocess.run([sys.executable, "-I", str(root / ".cache/p6-full-closure/frozen_native.py"),
                "pytest", str(target), label, "B", *selected], cwd=root, check=True)
result = json.loads((target / (label + "-result.json")).read_text(encoding="utf-8"))
assert result["qualified"] and result["summary"]["steps"]["pytest-B"]["report"]["outcomes"] == {"passed": 43}
print("Exact affected43 qualified; kernelpin1 already qualified separately, conditional9 retained pending input proof.")
