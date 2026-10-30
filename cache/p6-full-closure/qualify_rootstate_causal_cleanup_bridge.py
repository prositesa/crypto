from pathlib import Path
import hashlib
import json
import subprocess

base = Path("C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/installed-projection-v1/helper-generation-source-v1")
out = base / "root-state-native-driver-244/P6-ROOT-STATE-BASELINE-244"
frozen = base / "root-state-native-baseline-244"
def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
original_paths = [out / name for name in ("result.json", "owned-container.json", "raw.log")]
original_hashes = {str(path): sha(path) for path in original_paths}
result = json.loads(original_paths[0].read_text(encoding="utf-8"))
owned = json.loads(original_paths[1].read_text(encoding="utf-8"))
assert result["state"] == "INTERRUPTED_OR_INFRA_PRESERVED" and result["qualified"] is False
assert result["source_zip_manifest_before_after_held"] is True
assert result["image_before"] == result["image_after"] == "sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba"
ident = "69d95b489eb723b0adcc534ca67a9f9c5d1e31111ff7f0b7996cbe79d7cb3a31"
assert owned["owned_id"] == ident and owned["created"] and owned["started_immediately"]
assert owned["remove_exit"] == 0 and owned["foreign_touches"] == 0
assert owned["attach_exit"] == 1 and owned["timed_out"] is False
assert not owned["removed"] and not owned["cleanup_completed"]
assert "after_owned_kill_inspect" not in owned and "timeout_observation" not in owned
observed = owned["immediate_inspect"]
assert observed["id"] == ident and observed["name"] == "/trader-linux-slot-1"
assert observed["owner"] == observed["label"] == "P6-ROOT-STATE-BASELINE-244"
assert observed["step"] == "native-root-state-baseline" and observed["user"] == "0:0"
assert observed["image"] == result["image_before"]
assert observed["state"] == "exited" and observed["running"] is False
assert observed["exit_code"] == 1 and observed["oom"] is False
assert observed["network"] == "none" and observed["memory"] == 4294967296
assert observed["privileged"] is False and observed["auto_remove"] is False
assert observed["cap_add"] in (None, []) and observed["security_opt"] in (None, [])
missing = subprocess.run(["docker", "inspect", ident], capture_output=True, text=True, encoding="utf-8", check=False)
assert missing.returncode == 1 and missing.stdout.strip() == "[]"
assert missing.stderr.strip().casefold() == f"error: no such object: {ident}"
listed = subprocess.run(["docker", "ps", "--all", "--quiet", "--filter", f"id={ident}"],
                        capture_output=True, text=True, encoding="utf-8", check=False)
assert listed.returncode == 0 and listed.stdout.strip() == "" and listed.stderr.strip() == ""
raw = original_paths[2].read_text(encoding="utf-8")
objects = [json.loads(line) for line in raw.splitlines() if line.startswith("{")]
proofs = [json.loads(line.removeprefix("BRAIN_ROOT_STATE_PROOF ")) for line in raw.splitlines()
          if line.startswith("BRAIN_ROOT_STATE_PROOF ")]
native = [json.loads(line.removeprefix("LINUX-GATE-RESULT ")) for line in raw.splitlines()
          if line.startswith("LINUX-GATE-RESULT ")]
pre = [item for item in objects if item.get("status") == "ROOT_STATE_PRECONDITIONS"]
final = [item for item in objects if item.get("status") == "ROOT_STATE_DRIVER_FINAL"]
assert len(proofs) == len(native) == len(pre) == len(final) == 1
native, proof, pre, final = native[0], proofs[0], pre[0], final[0]
assert native["python"] == "3.14.8" and native["machine"] == "x86_64"
assert native["steps"]["snapshot"]["files"] == 2018 and native["steps"]["snapshot"]["skipped"] == 0
assert native["steps"]["snapshot"]["exit"] == native["steps"]["install"]["exit"] == 0
assert native["steps"]["run"]["exit"] == 1
assert pre["root"]["uid"] == pre["root"]["gid"] == [0, 0, 0]
assert pre["root"]["cap_eff"] == pre["root"]["cap_bnd"] == "00000000a80425fb"
assert pre["source_readonly"] and pre["fixture_preexisting"] is False
assert final["controls_requested"] == 4 and final["native_cleanup_complete"]
assert final["root_before"] == final["root_after"] == pre["root"]
assert final["children_before"] == final["children_after"] == []
for name in ("actual_child_wait_complete", "fd_identity_held", "source_identity_held",
             "protected_source_identity_held", "fixture_removed", "original_failure_reraised"):
    assert final[name] is True, name
assert final["fd_before"] == final["fd_after"]
assert final["protected_source_identity_before"] == final["protected_source_identity_after"]
assert final["authored_returned"] is False and final["target_or_P0_acceptance"] is False
assert proof["controls"] == 4 and proof["status"] == "ROOT_STATE_RED"
assert proof["fixed_production_paths_or_deployment_proof"] is False
rows = proof["rows"]
assert set(rows) == {"brain", "brain-ssh", "vps", "core"}
assert len({row["pid"] for row in rows.values()}) == 4
for row in rows.values():
    assert row["actual_uid"] == row["state_uid"] == 0 and row["pid"] != pre["root"]["pid"]
    assert row["control_is_real_socket"] and row["no_service_children"]
    assert row["outcome"] == "HELD" and row["code"] == "IMAGE ownership/control integration required"
    assert row["tick_after_ownership"] == []
assert rows["core"]["heartbeat_uid"] == 1001
assert all(rows[name]["heartbeat_uid"] is None for name in ("brain", "brain-ssh", "vps"))
manifest = json.loads((frozen / "manifest.json").read_text(encoding="utf-8"))
assert manifest["head"] == result["head"] == "244c7c41ec97184ce8a8f82efbf2f42ab79e2525"
assert manifest["archive_sha256"] == sha(frozen / "frozen.zip") == "5efabfc8835cbdaa1abdf5469bf7d0cc2f608f6897cb324efad9f174ccb6bcc8"
assert len(manifest["files"]) == 2018 and all(sha(frozen / "source" / name) == pin for name, pin in manifest["files"].items())
assert {str(path): sha(path) for path in original_paths} == original_hashes
receipt = {
    "format": "p6.root-state-causal-external-cleanup-bridge.v1",
    "causal_baseline_proof_qualified": True, "verdict": "RED",
    "native_desired_failures": ["brain", "brain-ssh"], "native_denial_passes": ["vps", "core"],
    "actual_root_controls": 4, "native_replays": 0,
    "original_files_unchanged": original_hashes,
    "original_wrapper_state": "INTERRUPTED_OR_INFRA_PRESERVED/qualifiedFalse/removedFalse kept unchanged",
    "metadata_failure": "Case-sensitive 'No such' missed actual Docker lowercase 'error: no such object: <owned full ID>' after own successful rm exit0.",
    "owned_id": ident, "own_remove_exit": 0,
    "external_absence": {"argv": ["docker", "inspect", ident], "exit": missing.returncode,
                         "stdout": missing.stdout, "stderr": missing.stderr,
                         "exact_ID_filtered_list_exit": listed.returncode, "exact_ID_filtered_list_empty": True},
    "source_all2018_ZIP_image_nativeRoot_caps_FDs_children_fixture_held": True,
    "only_metadata_predicate_replaced": "Exact created/inspected/removed own64hexID independently absent with exact recognized daemon response and successful empty listing. No execution/source/cap/scope/gate predicate relaxed.",
    "production_pass": False, "phase_ready": False, "P0_or_deployment_acceptance": False,
    "next": "Independent same-batch qualification then release narrow exact brain-root state custody predicate repair; retain Core/VPS refusals.",
}
destination = out / "external-cleanup-causal-qualification.json"
assert not destination.exists()
destination.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8", newline="\n")
print(json.dumps({"path": str(destination), "sha256": sha(destination),
                  "causal_baseline_proof_qualified": True, "verdict": "RED", "native_replays": 0}))
