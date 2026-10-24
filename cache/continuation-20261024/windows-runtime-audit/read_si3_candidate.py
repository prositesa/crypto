"""Read selected saved SI3 assembly/decision metadata without executing it."""
import json
from pathlib import Path

root = Path("C:/Users/NSDAA/CRYPTO")
base = root / ".cache/si-impl/SI3/candidate"
results = json.loads((base / "results.json").read_text(encoding="utf-8"))
for key in ["task", "status", "inputs", "step1_part_pins", "step2_merged_tree", "statics3", "union_run_linux_x64", "windows_supplementary", "deviations", "open_items", "nothing_adopted"]:
    value = results.get(key)
    print(json.dumps({"key": key, "value": value}, ensure_ascii=True))
prov = json.loads((base / "provenance.json").read_text(encoding="utf-8"))
for key in ["task", "part_pins_sha256", "builder_sha256", "from_part_counts", "not_newest", "not_merged", "paths"]:
    print(json.dumps({"provenance_key": key, "value": prov.get(key)}, ensure_ascii=True))
files = prov.get("files", {})
if isinstance(files, dict):
    print(json.dumps({"selected_files_provenance": {path: value for path, value in files.items() if path.endswith(("/filevault.py", "/vaultkey.py", "/composition.py", "/_duration.py"))}}, ensure_ascii=True))
