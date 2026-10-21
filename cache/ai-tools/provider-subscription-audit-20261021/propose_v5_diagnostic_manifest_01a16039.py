"""Create an INACTIVE additive proposal only; never writes the active manifest."""
import copy
import hashlib
import json
from pathlib import Path

root = Path(__file__).resolve().parent
active = root.parents[2] / ".cache/sync-router/manifest.json"
original = active.read_bytes()
sha = lambda data: hashlib.sha256(data).hexdigest()
baseline = json.loads(original)
assert len(baseline["entries"]) == 14
assert baseline["entries"][-1]["name"] == "dsh_runtime_verified_rc2_installer_v4"
assert len({e["name"] for e in baseline["entries"]}) == 14
assert sha((root / "candidates-v5-diagnostic/install_verified_dsh.py").read_bytes()) == "7188ab7141132a61a6e0c1341b84d608acc96ab46b43e737f742aa067cd97529"
assert sha((root / "v5-diagnostic-candidate-packet-01a16039.json").read_bytes()) == "bb574f58bd7a73341db425408fd7677e388af9be594f637d5d7aa5374a5e5413"
document = copy.deepcopy(baseline)
entry = {
    "name": "dsh_runtime_verified_rc2_installer_v5_diagnostic",
    "src": "cache/ai-tools/provider-subscription-audit-20261021/candidates-v5-diagnostic/install_verified_dsh.py",
    "dst": "/home/trader/ai-setup/install_verified_dsh_v5_diagnostic.py",
    "mode": "0644",
    "test": {
        "cwd": "cache/ai-tools/provider-subscription-audit-20261021",
        "argv": ["{python}", "-I", "-S", "-B", "validate_v5_diagnostic_deploy_inputs_01a16039.py"],
    },
    "after": ["/usr/local/bin/python3", "-I", "-S", "-B", "/home/trader/ai-setup/install_verified_dsh_v5_diagnostic.py", "--start-staged-install"],
    "restart": None,
}
assert entry["name"] not in {e["name"] for e in baseline["entries"]}
document["entries"].append(entry)
assert document["entries"][:14] == baseline["entries"]
assert {k:v for k,v in document.items() if k != "entries"} == {k:v for k,v in baseline.items() if k != "entries"}
names = ("router-v5-diagnostic-before-manifest.json", "router-v5-diagnostic-proposed-manifest.json", "router-v5-diagnostic-proposal-receipt.json")
assert not any((root / name).exists() for name in names)
with (root / names[0]).open("xb") as output:
    output.write(original)
with (root / names[1]).open("x", encoding="utf-8") as output:
    output.write(json.dumps(document, indent=1)+"\n")
assert active.read_bytes() == original
receipt = {
    "status": "INACTIVE_PROPOSAL_ONLY_NOT_ARMED_NOT_DEPLOYED",
    "base_manifest_sha256": sha(original),
    "proposal_manifest_sha256": sha((root / names[1]).read_bytes()),
    "all14_original_entries_exact": document["entries"][:14] == baseline["entries"],
    "all_other_settings_exact": True, "active_manifest_raw_unchanged": True,
    "new_entry": entry,
    "new_source_sha256": "7188ab7141132a61a6e0c1341b84d608acc96ab46b43e737f742aa067cd97529",
    "precopy_helper_sha256": sha((root / "validate_v5_diagnostic_deploy_inputs_01a16039.py").read_bytes()),
    "precopy_helper_executed": False,
    "router_commands": 0, "launch_acknowledgement_is_install_success": False,
    "one_shot_only": "Existing exact v1 terminal/source/worker/job pins, free oldlock and publication absence are rechecked on router before allocation and inside worker900 budget. Existing v5 namespace never relaunches; old v1 remains untouched.",
    "required_before_actual": "Independent full-source/harness/raw/proposal review; actual local pre-copy PASS; root-controlled manifest adoption and normal deploy only. Terminal readback required after any acknowledged launch.",
}
with (root / names[2]).open("x", encoding="utf-8") as output:
    output.write(json.dumps(receipt, indent=2)+"\n")
print(json.dumps({"proposal": names[1], "proposal_sha256": receipt["proposal_manifest_sha256"], "receipt_sha256": sha((root / names[2]).read_bytes()), "armed": False}))
