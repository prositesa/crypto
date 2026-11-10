"""Root-released single-ID DATA subject, using immutable original KIT and its own interpreter."""
import hashlib
import importlib.util
import json
import zipfile
from pathlib import Path

b = Path(__file__).parent
archive = b / "KIT_FINAL_6377513f9.zip"
assert hashlib.sha256(archive.read_bytes()).hexdigest() == "964bc7b405782af4bc0eb15cf368814f3940fe2abf77c4e5fd903498137bb1c2"
home = b / "UID_KIT_ROLE_ID_BASELINE_EVIDENCE"
home.mkdir(exist_ok=False)
with zipfile.ZipFile(archive) as inputs:
    for name in inputs.namelist():
        if not name.startswith("kit/"):
            continue
        relative = Path(name)
        assert not relative.is_absolute() and ".." not in relative.parts
        target = home / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("xb") as output:
            output.write(inputs.read(name))
path = home / "kit/kit_controls.py"
spec = importlib.util.spec_from_file_location("immutable_kit_role_id_baseline", path)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
kit = module.Kit()
healthy_state = module.state_before_09(kit.owned)
healthy = module.execute(kit.text["09-rollback.rsc"], healthy_state)
assert healthy["error"] is None
original = module.state_before_09(kit.owned)
changed = module.state_before_09(kit.owned)
role = next(row for row in changed["/container"] if row["name"] == "trader-si9b-ws")
original_id = role[".id"]
role[".id"] = "*feeed"
assert original != changed
restored = json.loads(json.dumps(changed))
next(row for row in restored["/container"] if row["name"] == "trader-si9b-ws")[".id"] = original_id
assert restored == original  # Exactly one field differs; all roots/status/assignment/other rows held.
actual = module.execute(kit.text["09-rollback.rsc"], changed)
removed_foreign = any(menu == "/container" and row.get(".id") == "*feeed" for menu, row in actual["removed"])
assert actual["error"] is None and removed_foreign
record = {
    "format": "uid.si9b.kit-role-id-original-subject.v1",
    "qualification": "HOST_ROUTEROS_SUBSET_DATA_ONLY_NOT_ROUTEROS_NATIVE",
    "original_zip": {"path": str(archive), "sha256": hashlib.sha256(archive.read_bytes()).hexdigest()},
    "subject09": {"path": str(home / "kit/09-rollback.rsc"), "sha256": hashlib.sha256((home / "kit/09-rollback.rsc").read_bytes()).hexdigest()},
    "interpreter": {"path": str(path), "sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "main_or253_controls_rerun": False},
    "healthy": {"error": healthy["error"], "removed_count": len(healthy["removed"])},
    "single_damage": {"field": "trader-si9b-ws .id", "all_other_fields_exact": True},
    "actual_subject": {"error": actual["error"], "foreign_changed_id_removed": removed_foreign, "removed_count": len(actual["removed"])},
    "required_zero_effects": False,
    "finding": "Original09 adopts the current same-name/root/stopped configuration and removes it without original U1 object-ID join. Exact config-ID guard/all-object preflight is Root-released to E11; this is distinct from filesystem ID9 rename detection.",
    "subject_result": "RED_NO_EFFECTS_EXPECTATION_FAILED",
    "native_executed": False, "source_or_KIT_edited": False, "ready": False,
}
target = b / "UID_KIT_ROLE_ID_BASELINE_RESULT.json"
with target.open("x", encoding="utf-8") as output:
    output.write(json.dumps(record, indent=2, sort_keys=True) + "\n")
print(target)
print(hashlib.sha256(target.read_bytes()).hexdigest())
print("Original subject: changed CID removed", removed_foreign, "removals", len(actual["removed"]), "error", actual["error"])
