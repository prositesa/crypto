from __future__ import annotations
import copy
import hashlib
import importlib.util
import json
import re
import sys
from pathlib import Path
B = Path("C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b")
K = B / "kit"
spec = importlib.util.spec_from_file_location("u1_guard_controls", K / "kit_controls.py")
m = importlib.util.module_from_spec(spec); sys.modules[spec.name] = m; spec.loader.exec_module(m)
kit = m.Kit()
# Only the changed09/role/static subjects, never the unchanged253 run-all path.
rows = m.control_rows_original_ids(kit, kit.text["09-rollback.rsc"])
for name in m.ROLE_PREFIX_TARGETS:
    rows += m.control_rows_role_fields(kit, name, kit.text[name])
rows += m.control_rows_09(kit, kit.text["09-rollback.rsc"])
rows += m.static_rows(kit, kit.text, kit.kit["files"], [x["name"] for x in kit.kit["verify"]])
rows += m.native_hash_rows(m.native_kit_names, kit.kit["inputs"]["native_tables"])
failed = [row for row in rows if not row[2]]
for family, name, ok, detail in rows:
    print(("PASS" if ok else "FAIL") + " [" + family + "] " + name + " :: " + detail)

mutants = []
original09 = kit.text["09-rollback.rsc"]
# Remove only the54 actual preflight statements; all near-effect identity checks remain.
lines = original09.splitlines(keepends=True)
preflight_lines = [line for line in lines if "else={ :foreach oldId" in line]
assert len(preflight_lines) == 54
without_preflight = "".join(line for line in lines if line not in preflight_lines)
baseline = m.control_rows_original_ids(kit, without_preflight)
assert baseline[0][2], baseline[0]
red = [row[1] for row in baseline if not row[2]]
assert any("envs" in name or "mounts" in name for name in red), red
mutants.append({"subject": "09 without54 all-object preflight (near-effect guards held)", "actual_RED": red})

stop = kit.text["S-probe.rsc"]
without_ids = "".join(line for line in stop.splitlines(keepends=True) if "SI9B_ORIGINAL_U1_ID_REQUIRED" not in line)
got = m.control_rows_role_fields(kit, "S-probe.rsc", without_ids)
assert got[0][2], got[0]
red = [row[1] for row in got if not row[2]]
assert any("changed .id" in name for name in red), red
mutants.append({"subject": "S-probe without original identity guard lines", "actual_RED": red})

root_guard = r':if \(\[/container/get \$issuedRole root-dir\] != <<VERIFY:OWN_ROOT:[^>]+>>\) do=\{ :error "[^"]+" \}; '
without_root, removed = re.subn(root_guard, "", stop)
assert removed >= 2, removed
got = m.control_rows_role_fields(kit, "S-probe.rsc", without_root)
assert got[0][2], got[0]
red = [row[1] for row in got if not row[2]]
assert any("changed root-dir" in name for name in red), red
mutants.append({"subject": "S-probe without original root field predicate", "actual_RED": red})

start = kit.text["03-ws-first.rsc"]
without_transition, removed = re.subn(r'^:if .*SI9B_SCRIPTED_TRANSITION_REQUIRED.*\n', "", start, flags=re.M)
assert removed >= 1
got = m.control_rows_role_fields(kit, "03-ws-first.rsc", without_transition)
assert got[0][2], got[0]
red = [row[1] for row in got if not row[2]]
assert any("unscripted prior" in name for name in red), red
mutants.append({"subject": "03 without scripted prior-state predicates", "actual_RED": red})
for row in mutants:
    print("KILLED", row["subject"], "::", row["actual_RED"])

# All mutable operations have current/held ID and original immutable-field validation before the act.
# Existing original assignments themselves remain literal, without a permitted-state union.
for name in m.ROLE_PREFIX_TARGETS:
    text = kit.text[name]
    assert "OWN_CONTAINER_ID" in text and "OWN_ROOT" in text and "OWN_LAYER" in text
    assert "OWN_INTERFACE" in text and "OWN_IMAGE_GET" in text
    assert "OWN_CONFIG_LAYER" in text and "OWN_CONFIG_TMP" in text
for name in ("02-probe.rsc","03-ws-first.rsc","04-ws-restart-ws3.rsc","05-wsx-fresh-sbun.rsc","06-sbox-neg.rsc","07-sbox-pos.rsc","08-sbox-restart.rsc"):
    assert "SI9B_SCRIPTED_TRANSITION_REQUIRED" in kit.text[name]
assert "SI9B-U1-ID env" in kit.text["U1-identities.txt"]
assert "/container/envs/get" not in kit.text["U1-identities.txt"]  # no env values exported
assert not failed, failed
result = {
 "format": "E11_KIT_ORIGINAL_U1_ID_FIELD_AFFECTED_CONTROLS_V1",
 "status": "GREEN_HOST_FINITE_DATA_ONLY_NOT_ROUTEROS_OR_NATIVE",
 "scope": "actual parsed09 WHOLE_MODELLED_SCRIPT; actual other-role PREFIX_FIRST_EFFECT only; no unsupported-command success",
 "controls": len(rows), "failed": len(failed), "new_original_ID_and_first_act_rows": 127,
 "guard_deletion_mutants": mutants, "mutants_killed": len(mutants),
 "whole_unchanged253_replayed": False,
 "original01_sha256": hashlib.sha256((K / "01-setup.rsc").read_bytes()).hexdigest(),
 "KIT_sha256": hashlib.sha256((K / "KIT.json").read_bytes()).hexdigest(),
 "original_U1_values": "SIMULATED DATA only here; actual original IDs/root/layer/interface/image/config values still UNMEASURED/HOLD",
 "unknown": ["actual RouterOS parsing/getters/modes/log capacity", "whole-container exit", "actual original U1 and native protection joins"],
 "rows": rows,
}
raw=(json.dumps(result,indent=2)+"\n").encode()
(B / "KIT_U1_ID_FIELD_AFFECTED_PREFLIGHT.json").write_bytes(raw)
print("U1-ID-FIELD AFFECTED GREEN",len(rows),"controls",len(mutants),"mutants RED SHA",hashlib.sha256(raw).hexdigest())
