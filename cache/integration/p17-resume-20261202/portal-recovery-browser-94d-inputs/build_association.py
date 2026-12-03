"""Build cache metadata from scoped frozen public Git bytes; no runtime imports."""

from __future__ import annotations

import ast
import base64
import copy
import difflib
import hashlib
import json
from pathlib import Path
import re
import subprocess

OUT = Path(__file__).resolve().parent
ROOT = OUT.parent
REPO = Path("C:/Users/NSDAA/.codex/worktrees/phase17-closure/CRYPTO")
PARENT = ROOT / "portal-84d-inputs"
FRAMEWORK = ROOT / "portal-workflow-composed-20261203"
HEAD = "94d11986e160d80205e8debfd334b650ace461bb"
PRIOR = "19de1b36fb847fc8b4d82aac73cb64cc44e62356"
PARENT_SHA = "f4c4552b7316c66de7843b8361ae87d58cfdc5772f670ff4024d3841a930e157"
FRAMEWORK_SHA = "8d979b556bf118a8f53568321fb30c36a8f146e848f1782c98cb5de309d2237b"
PROFILE_SHA = "f8f861c5273c5628a60d7ccdffa0e6a053321717c3b87e488f2bef2d764f5b2b"
BROWSER = "tests/browser/portal_v2.py"
FIXTURE = "tests/unit/dash/test_http_accounts.py"
INTEGRATION = "tests/integration/test_portal_recovery_restart.py"
RUFF = Path("C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe")


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def data(path: Path) -> dict:
    return json.loads(path.read_bytes())


def encode(value: object) -> bytes:
    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode()


def write(name: str, raw: bytes) -> None:
    path = OUT / name
    assert path.resolve().is_relative_to(OUT)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(raw)


def record(path: Path) -> dict:
    raw = path.read_bytes()
    return {"bytes": len(raw), "sha256": digest(raw)}


def verify_packet(directory: Path, expected: str) -> int:
    manifest = directory / "packet.manifest.json"
    assert digest(manifest.read_bytes()) == expected
    files = data(manifest)["files"]
    for name, pin in files.items():
        assert record(directory / name) == pin, name
    return len(files)


def git(*args: str) -> bytes:
    return subprocess.run(["git", *args], cwd=REPO, capture_output=True, check=True).stdout


def apply_data_ops(original: dict, ops: list[dict]) -> dict:
    """Static check of these exact owner metadata JSON-pointer operations."""
    value = copy.deepcopy(original)
    for op in ops:
        keys = [k.replace("~1", "/").replace("~0", "~") for k in op["path"].strip("/").split("/")]
        cursor = value
        for key in keys[:-1]:
            cursor = cursor[key]
        if op["op"] == "test":
            assert cursor[keys[-1]] == op["value"]
        else:
            assert op["op"] == "replace" and keys[-1] in cursor
            cursor[keys[-1]] = op["value"]
    return value


def frozen_files(head: str, paths: list[str]) -> dict:
    """Read exact named public paths, never recursive packs or private inputs."""
    listing = git("ls-tree", "-z", head, "--", *paths)
    named = {}
    for entry in listing.split(b"\0"):
        if not entry:
            continue
        prefix, path = entry.split(b"\t", 1)
        mode, kind, oid = prefix.decode().split()
        assert kind == "blob" and mode == "100644"
        named[path.decode()] = (mode, oid)
    assert set(named) == set(paths)
    request = "".join(oid + "\n" for _, oid in named.values()).encode()
    raw = subprocess.run(
        ["git", "cat-file", "--batch"],
        input=request,
        cwd=REPO,
        capture_output=True,
        check=True,
    ).stdout
    offset = 0
    result = {}
    for path, (mode, expected_oid) in named.items():
        end = raw.index(b"\n", offset)
        oid, kind, length = raw[offset:end].decode().split()
        assert oid == expected_oid and kind == "blob"
        size = int(length)
        body = raw[end + 1 : end + 1 + size]
        offset = end + 2 + size
        assert raw[offset - 1 : offset] == b"\n"
        result[path] = {"mode": mode, "git_blob": oid, "bytes": size, "sha256": digest(body)}
    assert offset == len(raw)
    return result


def main() -> None:
    before_packets = {
        "portal-84d-inputs": verify_packet(PARENT, PARENT_SHA),
        "portal-workflow-composed-20261203": verify_packet(FRAMEWORK, FRAMEWORK_SHA),
    }
    assert git("rev-parse", HEAD).decode().strip() == HEAD
    tree = git("rev-parse", HEAD + "^{tree}").decode().strip()
    assert tree == "c54cad483c50a06b964cd43a9797af0cf2d9d422"
    assert git("rev-parse", HEAD + "^").decode().strip() == (
        "91e96c43a11f7ae864f687acd05b3959025c555a"
    )
    assert not git("diff", "--name-only", PRIOR, HEAD, "--", "frontend", "src")
    old = data(PARENT / "inputs.manifest.json")
    receiver = data(PARENT / "receiver-provenance.json")
    staged = data(ROOT / "frontend-84d-staged-readback.json")
    paths = sorted(
        set(old["files"]) | set(receiver["files"]) | set(staged["files"]) | {INTEGRATION}
    )
    current = frozen_files(HEAD, paths)
    previous = frozen_files(PRIOR, sorted(set(paths) - {INTEGRATION}))
    for path, pin in old["files"].items():
        assert previous[path] == pin
    for path, pin in staged["files"].items():
        assert {k: current[path][k] for k in pin} == pin
    changed = {
        path: {"before": old["files"][path], "after": current[path]}
        for path in old["files"]
        if current[path] != old["files"][path]
    }
    assert set(changed) == {BROWSER}
    assert (
        current[BROWSER]["sha256"]
        == "27c752ee9bb6bf05f9ee4df68a903eff20b41599106ae3716b102a5a60f75b69"
    )
    assert (
        current[FIXTURE]["sha256"]
        == "206d29d2aba25b171a1122201eab3266762824d82c3867883036803d1b0b23b8"
    )
    capture = copy.deepcopy(old["capture"])
    capture.update(capture_commit=HEAD, capture_tree=tree)
    inputs = copy.deepcopy(old)
    inputs.update(schema="p17.portal-recovery-browser-94d-input-association.v1", capture=capture)
    inputs["files"] = {path: current[path] for path in old["files"]}
    write("inputs.manifest.json", encode(inputs))
    group_delta = {}
    for group, members in old["groups"].items():
        delta = [path for path in members if current[path] != old["files"][path]]
        group_delta[group] = {"count": len(members), "changed_paths": delta}
    assert group_delta["node_product_inputs"] == {"count": 87, "changed_paths": []}
    assert group_delta["browser_portal_v2_inputs"] == {"count": 85, "changed_paths": [BROWSER]}
    assert group_delta["browser_record_union_inputs"] == {"count": 90, "changed_paths": [BROWSER]}
    write(
        "component-input-delta.json",
        encode(
            {
                "status": "EXACT_FROZEN_GIT_METADATA_ONLY_NO_ADOPTION",
                "capture": capture,
                "parent_inputs_sha256": digest((PARENT / "inputs.manifest.json").read_bytes()),
                "groups": group_delta,
                "changed_component_files": changed,
                "scope_membership_unchanged": True,
                "product_frontend_and_backend_identical_to_commit": PRIOR,
                "all_81_product_git_blobs_match_existing_staged_and_committed_proof": True,
            }
        ),
    )
    profile_path = PARENT / "source/deps/profiles/portal-v2-node-amd64.json"
    assert digest(profile_path.read_bytes()) == PROFILE_SHA
    profile = data(profile_path)
    node_map = {p: current[p]["sha256"] for p in old["groups"]["node_product_inputs"]}
    assert node_map == profile["source_inputs_sha256"]
    assert profile["source_head"] == PRIOR
    write(
        "node-input-equivalence.json",
        encode(
            {
                "status": "RETAIN_EXACT_EXISTING_PROFILE_NO_NODE_PROFILE_PATCH_OR_HEAD_REFRESH",
                "capture": capture,
                "retained_profile_path": str(profile_path),
                "retained_profile_sha256": PROFILE_SHA,
                "retained_profile_bytes": len(profile_path.read_bytes()),
                "retained_profile_source_head": PRIOR,
                "source_head_role": "INFORMATIONAL_INPUT_CAPTURE_PROVENANCE_ONLY",
                "node_product_count": 87,
                "all_node_product_git_entries_identical": True,
                "source_inputs_sha256": node_map,
                "runtime": "UNRUN",
            }
        ),
    )
    prior_record = (PARENT / "immutable-inputs.json").read_bytes()
    immutable = json.loads(prior_record)
    immutable["head"] = HEAD
    immutable["source_inputs_sha256"][BROWSER] = current[BROWSER]["sha256"]
    raw_record = encode(immutable)
    write("immutable-inputs.json", raw_record)
    write(
        "browser-receipt-input-delta.json",
        encode(
            {
                "schema": "p17.browser-recovery-receipt-input-child.v1",
                "status": "DATA_ONLY_NO_RUNTIME_CASE_OR_SCOPE_CHANGE",
                "capture": capture,
                "parent_immutable_record_sha256": digest(prior_record),
                "replacement_immutable_record_sha256": digest(raw_record),
                "browser_input_count": 85,
                "fixture_record_count": 90,
                "exact_changed_source_entries": changed,
                "replace_immutable_record_fields": {
                    "head": HEAD,
                    "source_inputs_sha256": immutable["source_inputs_sha256"],
                },
                "production_manifest_sha256_unchanged": immutable["manifest_sha256"],
                "http_fixture_is_separate_provenance_not_added_component_input": FIXTURE,
            }
        ),
    )
    receiver_delta = {}
    for path in receiver["files"]:
        receiver_delta[path] = {
            "before": previous[path],
            "after": current[path],
            "change": "UNCHANGED" if previous[path] == current[path] else "CHANGED",
            "component_membership": {g: path in ps for g, ps in old["groups"].items()},
        }
    assert {p for p, v in receiver_delta.items() if v["change"] == "CHANGED"} == {BROWSER, FIXTURE}
    write(
        "receiver-fixture-provenance.json",
        encode(
            {
                "status": "FROZEN_GIT_SOURCE_ONLY_NO_BEHAVIOR",
                "capture": capture,
                "prior_capture_commit": PRIOR,
                "groups": receiver["groups"],
                "unchanged_count": 25,
                "changed_count": 2,
                "files": receiver_delta,
                "recovery_api_unchanged": receiver["api"],
                "separate_p19_source_only": {
                    "path": INTEGRATION,
                    "pin": current[INTEGRATION],
                    "in_node_browser_fixture_input_groups": False,
                    "role": "P19_SOURCE_ONLY_CHILD_PID_UPGRADE_OWNER_NOT_BROWSER_OR_NODE_ACCEPTANCE",
                },
                "new_browser_assertions": "Genuine Recovery DOM, actual retained publication source cut and offline state; behavior UNRUN",
            }
        ),
    )
    parent_control = PARENT / "controller-overlay/controllers/browser_flow_controls.py"
    control_before = parent_control.read_text(encoding="utf-8")
    control_after = control_before.replace(digest(prior_record), digest(raw_record)).replace(
        PRIOR, HEAD
    )
    before_ast, after_ast = ast.parse(control_before), ast.parse(control_after)
    functions = lambda t: [
        ast.dump(n, include_attributes=False)
        for n in t.body
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
    ]
    assert functions(before_ast) == functions(after_ast)
    before_assign = {
        n.targets[0].id: ast.literal_eval(n.value)
        for n in before_ast.body
        if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name)
    }
    after_assign = {
        n.targets[0].id: ast.literal_eval(n.value)
        for n in after_ast.body
        if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name)
    }
    assert {k for k in before_assign if before_assign[k] != after_assign[k]} == {
        "SOURCE_HEAD",
        "INPUT_RECORD_SHA256",
    }
    compile(control_after, "browser_flow_controls_data_overlay", "exec")
    patch = "".join(
        difflib.unified_diff(
            control_before.splitlines(keepends=True),
            control_after.splitlines(keepends=True),
            fromfile="portal-84d-inputs/controller-overlay/controllers/browser_flow_controls.py",
            tofile="portal-recovery-browser-94d-inputs/ASSEMBLY_ONLY/controllers/browser_flow_controls.py",
        )
    )
    write("controller-data-pins.patch", patch.encode())
    lines = patch.splitlines(keepends=True)
    hunk = re.fullmatch(r"@@ -(\d+),(\d+) \+(\d+),(\d+) @@\n", lines[2])
    assert hunk is not None
    old_start, old_count, new_start, new_count = map(int, hunk.groups())
    assert old_start == new_start
    source = control_before.splitlines(keepends=True)
    cursor = old_start - 1
    rebuilt = source[:cursor]
    removed = added = 0
    for line in lines[3:]:
        assert line[0] in " +-"
        if line[0] != "+":
            assert source[cursor] == line[1:]
            cursor += 1
            removed += 1
        if line[0] != "-":
            rebuilt.append(line[1:])
            added += 1
    assert (removed, added) == (old_count, new_count)
    assert "".join(rebuilt + source[cursor:]) == control_after
    metadata_before = data(PARENT / "receipt-metadata-child.json")
    constants = {
        "INPUT_RECORD_SHA256": digest(raw_record),
        "SOURCE_HEAD": HEAD,
        "MANIFEST_SHA256": immutable["manifest_sha256"],
    }
    ops = []
    for pointer, value in [
        ("/capture/capture_commit", HEAD),
        ("/capture/capture_tree", tree),
        ("/controller_fixture_constants_only/INPUT_RECORD_SHA256", digest(raw_record)),
        ("/controller_fixture_constants_only/SOURCE_HEAD", HEAD),
    ]:
        prior_value = metadata_before
        for key in pointer.strip("/").split("/"):
            prior_value = prior_value[key]
        ops.extend(
            [
                {"op": "test", "path": pointer, "value": prior_value},
                {"op": "replace", "path": pointer, "value": value},
            ]
        )
    write("receipt-child-data-pins.json.patch", encode(ops))
    metadata_after = apply_data_ops(metadata_before, ops)
    assert metadata_after["capture"] == capture
    assert metadata_after["controller_fixture_constants_only"] == constants
    original_proposal = data(FRAMEWORK / "proposal.json")
    effective_parent_proposal = apply_data_ops(
        original_proposal, metadata_before["proposal_data_json_patch"]
    )
    assert effective_parent_proposal["inputs"]["capture_head"] == PRIOR
    proposal_ops = [
        {"op": "test", "path": "/inputs/capture_head", "value": PRIOR},
        {"op": "replace", "path": "/inputs/capture_head", "value": HEAD},
    ]
    effective_child_proposal = apply_data_ops(effective_parent_proposal, proposal_ops)
    assert effective_child_proposal["source_pins"] == effective_parent_proposal["source_pins"]
    assert (
        effective_child_proposal["source_pins"]["deps/profiles/portal-v2-node-amd64.json"][
            "candidate_text_sha256"
        ]
        == PROFILE_SHA
    )
    write("proposal-capture-data-pins.json.patch", encode(proposal_ops))
    write(
        "receipt-metadata-child.json",
        encode(
            {
                "schema": "p17.portal-recovery-browser-94d-metadata-child.v1",
                "capture": capture,
                "status": "METADATA_OVERLAY_ONLY_NO_GRANT_OR_ADOPTION",
                "parent_input_packet_manifest_sha256": PARENT_SHA,
                "parent_framework_manifest_sha256": FRAMEWORK_SHA,
                "parent_metadata_sha256": digest(
                    (PARENT / "receipt-metadata-child.json").read_bytes()
                ),
                "parent_metadata_json_patch": ops,
                "controller_fixture_constants_only": constants,
                "effective_parent_proposal_sha256": digest(encode(effective_parent_proposal)),
                "effective_child_proposal_sha256": digest(encode(effective_child_proposal)),
                "proposal_capture_json_patch": proposal_ops,
                "controller_before_sha256": digest(parent_control.read_bytes()),
                "controller_after_sha256": digest(control_after.encode()),
                "retained_node_profile_sha256": PROFILE_SHA,
                "retained_node_profile_source_head": PRIOR,
                "no_node_profile_or_workflow_code_patch": True,
                "assembly": "Apply parent84d data overlays once to sealed8d in a NEW owner assembly; then apply this child record and two controller constant replacements. Export exact named frozen Git inputs at94d. Preserve sealed parents.",
                "proposal_capture_only": {
                    "parent_effective_capture_head": PRIOR,
                    "replacement_capture_head": HEAD,
                    "all_counts_unchanged": True,
                    "all_workflow_source_pins_unchanged": True,
                },
                "future_receipt_head": "Actual fresh frozen qualifier/receipt before HEAD and unchanged after identity; capture94d is not a permanent equality gate",
                "behavior": "ALL_NEW_RECOVERY_BROWSER_BEHAVIOR_UNRUN_NO_OLD_PASS_INHERITANCE",
            }
        ),
    )
    proof_names = {
        "browser-recovery-sourceproof.json": "fd3bf1352183900fa2a95cf6fcbb6bb5e02cb017b4308ad50d3d22c8d6714d9e",
        "browser-recovery-source.patch": "135ffd218531aa4dc3d9fc588d0fc407288bf8a7e9e3af3dad7c53f54828e752",
        "frontend-84d-staged-readback.json": "23845d9ce81cb8648cb9a3e1d67e501a014cee98089365904395db676676ac7c",
        "frontend-84d-committed-readback.json": "a4be18c7d0fad7d71c349e7df25c950d18ee6de8189dd3637f374d11d4c3e043",
        "recovery-ui-build-84d74f11.proof.json": "178cf39a49d04df7c3fb04d19c8454c7841d34b559114d6f33946fef4b45ca64",
    }
    refs = {}
    for name, sha in proof_names.items():
        pin = record(ROOT / name)
        assert pin["sha256"] == sha
        refs[name] = {**pin, "runtime_credit_from_child": False}
    source_proof = data(ROOT / "browser-recovery-sourceproof.json")
    for path in (BROWSER, FIXTURE):
        assert source_proof["files"][path]["after_sha256"] == current[path]["sha256"]
    public = data(PARENT / "public-input-provenance.json")
    for archive in public["archives"]:
        file = ROOT.parent.parent / archive["cache_relative"]
        raw = file.read_bytes()
        assert digest(raw) == archive["sha256"] and len(raw) == archive["bytes"]
        if "integrity" in archive:
            assert (
                archive["integrity"]
                == "sha512-" + base64.b64encode(hashlib.sha512(raw).digest()).decode()
            )
    for licence in public["standalone_public_licences_verified"]:
        assert record(ROOT.parent.parent / licence["cache_relative"]) == {
            k: licence[k] for k in ("bytes", "sha256")
        }
    write(
        "source-proof-references.json",
        encode(
            {
                "status": "EXACT_EXISTING_SOURCE_STATIC_PROOFS_NOT_RUNTIME",
                "proofs": refs,
                "product_manifest_unchanged_sha256": immutable["manifest_sha256"],
                "product_catalog_unchanged_sha256": old["catalog"]["sha256"],
                "new_test_source_review_reported_by_parent": source_proof["source_review"],
                "new_test_static_reported_by_parent": source_proof["static"],
                "new_test_behavior": "UNRUN",
                "public_archives_identical": len(public["archives"]),
                "npm_sri_verified": public["npm_sri_verified"],
                "public_licences_identical": len(public["standalone_public_licences_verified"]),
                "pinned_image_declarations_unchanged": public["pinned_images"],
                "images_runtime_observed": False,
            }
        ),
    )
    compile(Path(__file__).read_bytes(), str(__file__), "exec")
    check = subprocess.run(
        [str(RUFF), "check", "--no-cache", "--select", "E9,F", str(__file__)],
        capture_output=True,
        text=True,
        check=True,
    )
    control_check = subprocess.run(
        [
            str(RUFF),
            "check",
            "--no-cache",
            "--select",
            "E9,F",
            "--stdin-filename",
            "browser_flow_controls.py",
            "-",
        ],
        input=control_after,
        capture_output=True,
        text=True,
        check=True,
    )
    for name in OUT.glob("*.json*"):
        json.loads(name.read_bytes())
    after_packets = {
        "portal-84d-inputs": verify_packet(PARENT, PARENT_SHA),
        "portal-workflow-composed-20261203": verify_packet(FRAMEWORK, FRAMEWORK_SHA),
    }
    assert (
        before_packets
        == after_packets
        == {"portal-84d-inputs": 17, "portal-workflow-composed-20261203": 113}
    )
    write(
        "sourceproof.json",
        encode(
            {
                "status": "METADATA_STATIC_READY_NO_BEHAVIOR_CREDIT",
                "capture": capture,
                "git_product_paths_identical_to19de": True,
                "all_81_product_proof_paths_identical": True,
                "all_87_node_inputs_identical_profile_retained": True,
                "component_scope_memberships_and_counts_unchanged": True,
                "only_browser_component_input_changed": BROWSER,
                "only_receiver_fixture_provenance_changes": [BROWSER, FIXTURE],
                "separate_p19_integration_source_only_sha256": current[INTEGRATION]["sha256"],
                "control_changed_top_constants": ["INPUT_RECORD_SHA256", "SOURCE_HEAD"],
                "all_controller_function_class_asts_identical": True,
                "controller_single_hunk_patch_roundtrip_exact_bytes": True,
                "metadata_and_effective_proposal_json_patch_roundtrip": True,
                "compile_builder_and_data_overlay": "PASS_NO_IMPORT_OR_EXECUTION",
                "ruff_E9_F_builder": check.stdout.strip(),
                "ruff_E9_F_data_overlay": control_check.stdout.strip(),
                "sealed_parents_reverified_members": after_packets,
                "c0_needs": [
                    "Review this exact input/provenance and two-constant child; prior113 framework C0 is preserved, not forked or inherited as new behavior.",
                    "Associate parent SAME C0/static2+JS15 source-only proof fd3bf135/135ffd21 to exact94d browser+HTTP fixture Git bytes.",
                    "Owner assembly/admission must bind actual fresh frozen HEAD/full pre-gate/receipt before-after identity; no permanent capture94d equality gate.",
                    "New Recovery DOM/retained sourcecut/offline behavior and all updated browser qualification remain UNRUN; old browser pass proves none of them.",
                    "P19 integration child PID upgrade remains a separate source-only component and owner work.",
                ],
                "workflow_code_changes": False,
                "node_profile_changes": False,
                "canonical_or_tracked_writes": False,
                "runtime": "UNRUN",
            }
        ),
    )


if __name__ == "__main__":
    main()
