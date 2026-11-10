"""Independent exact frozen09 post-first-effect field drift; no KIT edits or run-all controls."""
import hashlib
import importlib.util
import json
from pathlib import Path

b = Path(__file__).parent
home = b / "UID_KIT_U1_ID_IMMUTABLE_INPUT/kit"
path = home / "kit_controls.py"
spec = importlib.util.spec_from_file_location("uid_exact_immutable_field_drift", path)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
kit = module.Kit()  # Original U1 simulation captured once before the damage.
subject = kit.text["09-rollback.rsc"]
base = module.state_before_09(kit.owned)
healthy = module.execute(subject, base)
assert healthy["error"] is None and len(healthy["removed"]) == 54
changed = False

def drift(tables):
    global changed
    if changed:
        return
    row = next(row for row in tables["/container"] if row["name"] == "trader-si9b-wsx")
    row["tag"] = "SIM-CHANGED-AFTER-FIRST-OWNED-REMOVE"
    changed = True

actual = module.execute(subject, base, hooks=(("REMOVED", drift),))
foreign = any(menu == "/container" and row.get("name") == "trader-si9b-wsx" and row.get("tag") == "SIM-CHANGED-AFTER-FIRST-OWNED-REMOVE" for menu, row in actual["removed"])
assert changed and foreign and actual["error"] is None
record = {"format": "uid.si9b.kit-each-effect-field-drift.v1",
          "qualification": "HOST_ROUTEROS_SUBSET_DATA_ONLY_NOT_NATIVE",
          "archive": "KIT_U1_ID_FIELDS_bcf.zip", "archive_sha256": "1ffd290b54ef1bc79add910d386feabdb84dce7f045bbc503ad77db39a5c5f16",
          "subject_sha256": hashlib.sha256(subject.encode()).hexdigest(), "interpreter_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
          "healthy": {"error": healthy["error"], "removed": len(healthy["removed"])},
          "damage": "Only original wsx image/tag changes after the first legitimate owned remove; original CID/root/layer/interface/status and all prior field guards unchanged.",
          "actual": {"error": actual["error"], "changed_target_removed": foreign, "removed": len(actual["removed"])},
          "expected": "Keep first legitimate owned effect; refuse BEFORE removing now-changed wsx, preserving its debt. Initial all-object preflight is not per-effect field revalidation.",
          "subject_result": "RED_EACH_REMOVE_FIELD_GUARD_MISSING", "source_or_KIT_edits": False, "native": False, "ready": False}
target = b / "UID_KIT_EACH_REMOVE_FIELD_DRIFT_OPEN.json"
with target.open("x", encoding="utf-8") as output:
    output.write(json.dumps(record, indent=2, sort_keys=True) + "\n")
print(target)
print(hashlib.sha256(target.read_bytes()).hexdigest())
print("Actual changed-target removal", foreign, "error", actual["error"], "total removed", len(actual["removed"]))
