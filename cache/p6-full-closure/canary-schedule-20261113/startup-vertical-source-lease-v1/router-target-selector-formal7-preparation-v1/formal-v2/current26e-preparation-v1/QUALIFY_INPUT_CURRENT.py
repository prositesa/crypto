"""Join actual input evidence. Does not run a pre-gate or a project test."""
from pathlib import Path
import hashlib
import json
import os
import subprocess

P = Path(__file__).parent.parent
D = Path(__file__).parent
R = Path("C:/Users/NSDAA/CRYPTO")

def read(path):
    return json.loads(path.read_text(encoding="utf-8"))

def pin(path):
    return {"path": str(path), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}

def save(path, value):
    assert not path.exists()
    path.write_bytes((json.dumps(value, indent=2) + "\n").encode("utf-8"))

frozen = read(D / "FROZEN.json")
source = frozen["source"]
work = Path(frozen["worktree"])
captured = read(D / "INPUT_BEFORE26E_RESULT.json")
assert captured["status"] == "CAPTURE_COMPLETE_REQUIRES_SOURCE_REVIEW" and captured["exit"] == 0
assert captured["source"] == source and captured["helper_unchanged"] is True
assert captured["helper_sha256"] == "6f377657426ce8e1e18f8af5522b2de60eb1e384a5e7d51be46f54b08989116d"
actual_path = D / "INPUT_BEFORE26E.json"
assert captured["output_sha256"] == hashlib.sha256(actual_path.read_bytes()).hexdigest()
actual = read(actual_path)
assert actual["status"] == "FINITE_DELEGATION_INPUTS_CAPTURED_NOT_STANDALONE_READER_C0"
assert not any(actual["environment_nonempty"].values()) and actual["optional_orjson"] == "ABSENT"
assert actual["python"].startswith("3.14.")
hashes = read(D / "BEFORE.hashes.json")
assert actual["src"] == {name: digest for name, digest in hashes.items() if name.startswith("src/")}
assert actual["configuration"]["sha256"] == hashes["pyproject.toml"]
assert len(actual["packages"]) == 61
namespace = actual["bytecode_namespaces"]
assert len(namespace["all_static_distributions"]) == 61
assert namespace["completed_journal_sha256"] == "ec1b658ecc1019bf191a519a3f00027b00b175269db3a76b093f8ea0e22ba460"
assert namespace["tail_contract_sha256"] == pin(D / "TAIL_CONTRACT.json")["sha256"]
assert namespace["current_cache_sha_matches"] + len(namespace["reauthenticated_current_caches"]) == 1160
assert captured["driver_sha256"] == "c50ce6f2a0d8f14bcf34d35c936177ec710f02ae2a55d2e3ee5e46abe7119f69"
metadata_path = D / "reader-preflight-v1/results/CURRENT206_41A7/RESULT.json"
metadata = read(metadata_path)
assert metadata["status"] == "METADATA_ELIGIBLE_ONLY_NOT_C0_OR_PG"
assert metadata["primary_error"] is None and not metadata["finalization_errors"]
assert metadata["count"] == source["count"]
assert all(metadata["source"][key] == source[key] for key in ("head", "tree"))
assert metadata["source"]["origin_main"] == metadata["source"]["merge_base"] == "26e25763635393fbf231bfbbd94b194acb3bc5be"
git_context = read(D / "GIT_DELEGATION.json")
assert git_context["status"] == "BOUNDED_GIT_DELEGATION_CONTEXT_QUALIFIED" and git_context["worktree"] == str(work)
assert not any(git_context["environment_nonempty"].values()) and not git_context["external_key_names"]
lease = read(D / "STATIC_INPUT_LEASE.json")
assert lease["status"] == "ATTESTED_NONBYTECODE_INPUT_LEASE" and lease["source"] == source
assert lease["bytecode_immutable"] is False and lease["no_intervening_execution_claim"] is False
tools = {"run_with_receipt.py": "845695485b40e79b69cfa258260bb698f6058bab58610603cee364f03132d3db",
         "pregate.py": "42f09de2ed39fcfc74b8e9bc51a6e4c424839bcb1abd65dec5f89db8a07d2ae9",
         "self_oracle_guard.py": "d01b18e0ecee4e6acccbe1c4fc9aa1d50455c3a6d84be1bb0b880a33160acc58"}
assert all(pin(P / name)["sha256"] == digest for name, digest in tools.items())
for args, expected in ((["rev-parse", "HEAD"], source["head"]), (["rev-parse", "HEAD^{tree}"], source["tree"]),
                       (["rev-parse", "origin/main"], metadata["source"]["origin_main"])):
    value = subprocess.check_output(["git", "-c", "core.fsmonitor=false", "-C", str(work), *args],
                                    env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"}).decode().strip()
    assert value == expected
qualified_path = D / "CURRENT_INPUT_QUALIFICATION.json"
save(qualified_path, {"status": "QUALIFIED_CURRENT_DELEGATION_BEFORE", "source": source, "exit": 0,
                     "invocation": pin(D / "INPUT_BEFORE26E_RESULT.json"), "capture": pin(actual_path),
                     "lease": pin(D / "STATIC_INPUT_LEASE.json"), "source_review": pin(P / "delegated-inputs-orphan-rsrc-v1/root-independent-review-v1/RESULT.json"),
                     "binding_review": pin(D / "ROOT_BINDING_REVIEW.json"),
                     "qualification": "Current records and source identity checked; static facts reused under body lease; every reused bytecode SHA rechecked and changed bytecode authenticated; only tagged flags0 stale timestamp caches classified inactive through pinned current CPython SourceLoader.",
                     "after_pg_input_qualification_required": True})
admission_path = D / "READER_ADMISSION.json"
save(admission_path, {"status": "CLOSED_C0", "source": source, "original_tools": tools,
                     "origin_main": metadata["source"]["origin_main"], "default_merge_base": metadata["source"]["merge_base"],
                     "metadata": pin(metadata_path), "physical_before": pin(D / "BEFORE.metadata.json"),
                     "physical_hashes": pin(D / "BEFORE.hashes.json"), "git_delegation": pin(D / "GIT_DELEGATION.json"),
                     "windows_delegation": pin(qualified_path),
                     "reader_families": ["42-01", "42-02", "42-03", "42-04", "42-05", "42-06", "42-07", "42-08", "42-09", "42-10", "42-11", "D01-01", "D01-02", "TOOLS-01", "TOOLS-02", "845-01"],
                     "fixed_method": f"Original reader inventory5c3f6aed; current/base/all{len(metadata['tree_closure'])}history-parent trees, literal OIDs, actual raw/default Git scope, all physical files, actual external static/runtime/cache/config inputs are joined.",
                     "future_gates_not_accepted": True})
release_path = D / "PG_RELEASE.json"
save(release_path, {"status": "CLOSED_C0_FOR_ORIGINAL_DEFAULT_PG", "source": source,
                   "required_evidence": {"metadata": pin(metadata_path), "git_delegation": pin(D / "GIT_DELEGATION.json"),
                                         "frozen": pin(D / "FROZEN.json"), "windows_input": pin(qualified_path),
                                         "reader_admission": pin(admission_path)}})
print(json.dumps({"status": "CLOSED_C0_BEFORE_DEFAULT_PG", "source": source,
                  "admission": pin(admission_path), "release": pin(release_path)}))
