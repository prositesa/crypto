"""Offline, constant-only AnyIO helper successor; never imports a helper or runs tests."""
from __future__ import annotations

import ast
import difflib
import hashlib
import json
import subprocess
from pathlib import Path

R = Path("C:/Users/NSDAA/CRYPTO")
REL_BASE = ".cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1/http-cleanup-676-v1/anyio-winner-handoff-v1/maintenance-approved-v1/resolver-only-v1"
NR = Path("\\\\?\\" + str(R / REL_BASE))
OLD = NR / "native-transport-v2"
NEW = NR / "native-transport-v3-6c8"
OLD_HEAD = "63c83d8093e5c7b4d6914536bac470983491bd91"
HEAD = "6c8fe9bc8b31f61f87768e94b0069b0bd38a5519"
TREE = "5ca4f7b21a5bbff2bb03505470eb0e504b066d45"
CLAIM = "ecb2415e5457d0586bf9424f238da9b43cba7a1f"
OLD_REL = REL_BASE + "/native-transport-v2"
REL = REL_BASE + "/native-transport-v3-6c8"
OLD_TASK = "anyio-416-63c83d809-20261112"
TASK = "anyio-416-6c8fe9bc8-20261112"


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def git(*args: str) -> bytes:
    return subprocess.run(["git", *args], cwd=R, capture_output=True, check=True).stdout


def checked(path: Path, expected: str) -> bytes:
    raw = path.read_bytes()
    assert sha(raw) == expected, str(path)
    return raw


def document(value: object) -> bytes:
    return (json.dumps(value, indent=2, sort_keys=True) + "\n").encode("utf-8")


def definitions(raw: bytes) -> list[str]:
    return [ast.dump(n, include_attributes=False) for n in ast.parse(raw).body
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))]


def inventory() -> dict[str, str]:
    return {p.relative_to(OLD).as_posix(): sha(p.read_bytes())
            for p in sorted(OLD.rglob("*")) if p.is_file()}


assert not NEW.exists(), "SUCCESSOR_ALREADY_EXISTS; preserve it, do not overwrite"
assert git("rev-parse", HEAD + "^{tree}").decode().strip() == TREE
assert b"CLAIM SAME anyio_maintenance" in git("show", CLAIM + ":docs/HANDOFF.md")
prior_inventory = inventory()
old_freeze = checked(OLD / "FROZEN_SUCCESSOR.json", "41052918cce225338a84791a93ce63ff12116b286383376dd5b99512c4422493")
checked(OLD / "ROOT_SUCCESSOR_SOURCE_REVIEW.json", "7da85b445ecb4afeae31060656e02223e4ffe57598b07fce53a822a65ec8fc98")
old_inverse = json.loads(checked(OLD / "SOURCE_INVERSE.json", "e6c325d86850ea8a227adf32c548d0980f87314c981b87d1b8f16835d1a71042"))
pins = {
    "native_maintenance_DRAFT.py": "463b559058fec4c6dca2444b305cbebb7613928cb461e3d0d99cdab40c1d98de",
    "after_file_DRAFT.py": "56f6b04efdf9cc557408a4cb080a4cceeb88ee18688452e5a1f5691286c4b069",
    "transport_host_DRAFT.py": "65a76b37bc730447c90f9de031eafdb2ca9d677d7054a336a57722ea89004c05",
    "local_asset_check_DRAFT.py": "858fc59c73e21b795664fb4552801253db8bae118e72309f6205d114309c1477",
    "check_anyio_transport_preparation.py": "650f7df65cbae3d6023c51bbb13eea953cb3a88005c4d403c98aa909684a801c",
}
replacements = {
    "native_maintenance_DRAFT.py": [(OLD_HEAD, HEAD), (OLD_TASK, TASK)],
    "after_file_DRAFT.py": [(OLD_HEAD, HEAD), (OLD_TASK, TASK)],
    "transport_host_DRAFT.py": [(OLD_HEAD, HEAD), (OLD_TASK, TASK), (OLD_REL, REL)],
    "local_asset_check_DRAFT.py": [(OLD_REL, REL)],
    "check_anyio_transport_preparation.py": [(OLD_REL, REL)],
}
outputs: dict[str, bytes] = {}
helper_rows = {}
for name, pin in pins.items():
    original = checked(OLD / name, pin)
    current = original.decode("utf-8")
    for before, after in replacements[name]:
        assert current.count(before) == 1, (name, before)
        current = current.replace(before, after)
    restored = current
    for before, after in reversed(replacements[name]):
        assert restored.count(after) == 1
        restored = restored.replace(after, before)
    assert restored.encode("utf-8") == original
    raw = current.encode("utf-8")
    tree = ast.parse(raw)
    compile(tree, name, "exec", dont_inherit=True)
    assert definitions(raw) == definitions(original)
    outputs[name] = raw
    outputs[name + ".diff"] = "".join(difflib.unified_diff(
        original.decode("utf-8").splitlines(keepends=True), current.splitlines(keepends=True),
        fromfile="v2/" + name, tofile="v3-6c8/" + name)).encode("utf-8")
    helper_rows[name] = {"old_sha256": pin, "sha256": sha(raw), "bytes": len(raw),
                         "literal_replacements": replacements[name],
                         "whole_inverse_exact": True, "all_function_class_AST_exact": True}

allowlist = {"scripts/lock.py", "pyproject.toml", "requirements.lock", "requirements-dev.lock",
             *("deps/locks/" + n + ".lock" for n in ("core", "dash", "shim", "harness", "ctl", "lab"))}
assets = old_inverse["ten_inputs"]
assert set(assets) == allowlist
for logical, row in assets.items():
    raw = git("show", HEAD + ":" + logical)
    assert raw == git("show", OLD_HEAD + ":" + logical) == (OLD / "inputs" / logical).read_bytes()
    assert sha(raw) == row["sha256"] and len(raw) == row["bytes"]
    outputs["inputs/" + logical] = raw

capture = NR / "cold-risk-repair-v1/capture-boundary-v1"
facts = [
    ("current_default_pregate", capture / "current-pregate-6c8/RESULT.json", "1dd7b75de9cbb63df22014b4ba99558a2276e68e913b2946400564501870bf8d"),
    ("current_full_11_affected", capture / "PRE-ANYIO-OBSERVER6C8-A/ROOT_ACTUAL_RESULT.json", "8d85d343c914372d80b3c85464e816987835d905aa9f891b9fbbf71f006465d5"),
    ("current_observer_source_review", capture / "ROOT_SOURCE_REVIEW.json", "3dd58f689d129cc16c2b6e688de99086dbcdbd2a883742fe390c513fc0b3893e"),
]
evidence = {}
for name, path, pin in facts:
    raw = checked(path, pin)
    value = json.loads(raw)
    if name != "current_observer_source_review":
        assert value["head"] == HEAD and value["tree"] == TREE and value["exit"] == 0
        assert value["included_RAW_and_all_metadata_before_after_exact"] is True
    else:
        assert value["source"] == HEAD
    evidence[name] = {"relative_path": path.relative_to(NR).as_posix(), "sha256": pin,
                      "exact_status": value.get("status", value.get("verdict")),
                      "scope": value.get("scope", value.get("actual_affected_paths"))}
    outputs["source-evidence/" + name + ".json"] = raw
result = json.loads(outputs["source-evidence/current_full_11_affected.json"])
assert result["identity"] == "PROVEN_CLEAN_AND_UNCHANGED"
assert result["outcomes"] == {"passed": 2394, "skipped": 1} and result["deselected"] == 0
assert result["failures"] == [] and result["machine"] == "x86_64" and result["python"] == "3.14.8"
assert len(result["scope"]["required"]) == 11
assert json.loads(outputs["source-evidence/current_default_pregate.json"])["physical_included_count"] == 2489
deployer = R / ".claude/worktrees/run-p6-lock3a8-affected-a/scripts/sync_state.py"
assert sha(deployer.read_bytes()) == "c44407389db93327916a6e7ccef3b42aa13f8dbc0c624372ee80b35a05d31247"

checker = ast.parse(outputs["check_anyio_transport_preparation.py"])
checks = [n for n in ast.walk(checker) if isinstance(n, ast.FunctionDef) and n.name.startswith("test_")]
assert len(checks) == 20 and len({n.name for n in checks}) == 20
outputs["LITERAL_CONTROL_SELECTORS.json"] = document([n.name for n in checks])
outputs["SOURCE_QUALIFICATION_INPUTS.json"] = document({
    "status": "ROOT_ACCEPTANCE_PENDING; DATA_ONLY_NOT_A_QUALIFYING_RECEIPT",
    "source_head": HEAD, "source_tree": TREE, "current_facts": evidence,
    "current_source_qualification_file_created": False,
    "integrated_review_disposition": "Root must bind the accepted integrated review chain. Current observer review explicitly says diagnostic-only; it is not relabelled here.",
    "controls": "All20 current Linux controls UNRUN. Old Windows model outcomes remain historical and are not qualification.",
})
outputs["SOURCE_INVERSE.json"] = document({
    "format": "anyio.native-transport-successor-source.v3",
    "status": "SOURCE_ONLY_NOT_RUNNABLE_NOT_QUALIFIED", "claim": CLAIM,
    "source_head": HEAD, "source_tree": TREE, "prior_head": OLD_HEAD,
    "prior_frozen_sha256": sha(old_freeze), "prior_source_review_sha256": "7da85b445ecb4afeae31060656e02223e4ffe57598b07fce53a822a65ec8fc98",
    "old_packet_all_files": prior_inventory, "helper_files": helper_rows,
    "ten_original_assets": assets, "all10_old63_current6c8_and_v2_bytes_exact": True,
    "all20_control_AST_exact": True, "task_root": "/data/" + TASK,
    "future_selected_manifest": ".cache/sync-router/" + TASK + ".json",
    "native_resolver_sha256": assets["scripts/lock.py"]["sha256"],
    "original_governed_deployer_sha256": "c44407389db93327916a6e7ccef3b42aa13f8dbc0c624372ee80b35a05d31247",
    "same_guards": old_inverse["preserved_guards"],
    "actual_runtime_or_remote_operations": [], "current_control_runs": 0,
    "actual_identity_claims": "None. Task absence, native directory/runner-lock/image identities and all per-file identities still require actual governed observations.",
    "linux_control_route": "BLOCKED_ON_CARRIER_PATH_ADAPTATION_LEASE; checker has Windows-only root/prefix and reads original c444 worktree path; official snapshots omit ignored cache.",
    "source_product_mutations": [], "operational_receipts_created": [],
})
outputs["FROZEN_SUCCESSOR.json"] = document({
    "status": "SOURCE_ONLY_REBIND_READY_FOR_ROOT_REVIEW_NOT_RUNNABLE",
    "claim": CLAIM, "source_head": HEAD, "source_tree": TREE,
    "prior_frozen_sha256": sha(old_freeze), "task_root": "/data/" + TASK,
    "asset_count": 10, "controls_ast_count": 20,
    "all_original_helper_function_class_AST_held": True,
    "all20_current_controls": "UNRUN_PENDING_LINUX; previous HOST models historical only",
    "files": {name: {"sha256": sha(raw), "bytes": len(raw)} for name, raw in outputs.items()},
    "preparation_script_sha256": sha(Path(__file__).read_bytes()),
    "source_input_facts_are_not_authority": True,
    "no_root_ACK_or_qualification_or_remote_observation_created": True,
})
assert inventory() == prior_inventory
for name, raw in outputs.items():
    path = NEW / name
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as stream:
        stream.write(raw)
    assert path.read_bytes() == raw
assert inventory() == prior_inventory
print(json.dumps({"successor": REL, "frozen_sha256": sha(outputs["FROZEN_SUCCESSOR.json"]),
                  "source_inverse_sha256": sha(outputs["SOURCE_INVERSE.json"]),
                  "helpers": helper_rows, "source_head": HEAD, "tree": TREE,
                  "asset_count": 10, "tests_executed": 0, "remote_effects": 0}, indent=2))
