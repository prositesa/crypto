"""Static cache association of exact public Git input bytes; no product imports/runtime."""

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
HEAD = "59bc69d966b87423e4309b12adab32f5f13cad97"
TREE = "4b79ab66c3fcd4b4d59c40594c55cc6a8281f011"
PRODUCT = "d718ccdddaa54d61e3f0de4963d10316d1a7b157"
PRIOR = "94d11986e160d80205e8debfd334b650ace461bb"
MAIN = "067f5245615513b376b854df41091fcbed0ad11b"
CASE = "tests/browser/portal_v2.py"
PROFILE = "deps/profiles/portal-v2-node-amd64.json"
PARENTS = {
    "portal-workflow-composed-20261203": "8d979b556bf118a8f53568321fb30c36a8f146e848f1782c98cb5de309d2237b",
    "portal-84d-inputs": "f4c4552b7316c66de7843b8361ae87d58cfdc5772f670ff4024d3841a930e157",
    "portal-recovery-browser-94d-inputs": "6cccae9a66847a7f55ac2fdcc70fced1a82121c11dcbbb256e85a54390a18cff",
}


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def encoded(value: object) -> bytes:
    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode()


def read(directory: str, name: str) -> dict:
    return json.loads((ROOT / directory / name).read_bytes())


def write(name: str, value: object) -> None:
    path = OUT / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(value if isinstance(value, bytes) else encoded(value))


def pin(path: Path) -> dict:
    raw = path.read_bytes()
    return {"bytes": len(raw), "sha256": sha(raw)}


def git(*args: str) -> bytes:
    return subprocess.check_output(["git", *args], cwd=REPO)


def frozen(ref: str, paths: set[str]) -> tuple[dict, dict]:
    entries = {}
    for item in git("ls-tree", "-z", ref, "--", *sorted(paths)).split(b"\0"):
        if item:
            raw, name = item.split(b"\t", 1)
            mode, kind, oid = raw.decode().split()
            assert mode == "100644" and kind == "blob"
            entries[name.decode()] = (mode, oid)
    assert set(entries) == paths
    result = subprocess.run(
        ["git", "cat-file", "--batch"],
        cwd=REPO,
        capture_output=True,
        check=True,
        input="".join(row[1] + "\n" for row in entries.values()).encode(),
    ).stdout
    offset, records, bodies = 0, {}, {}
    for name, (mode, oid) in entries.items():
        end = result.index(b"\n", offset)
        found, kind, length = result[offset:end].decode().split()
        assert found == oid and kind == "blob"
        size = int(length)
        raw = result[end + 1 : end + 1 + size]
        offset = end + size + 2
        assert result[offset - 1 : offset] == b"\n"
        records[name] = {"mode": mode, "git_blob": oid, "bytes": size, "sha256": sha(raw)}
        bodies[name] = raw
    assert offset == len(result)
    return records, bodies


def apply_patch(before: bytes, patch: bytes) -> bytes:
    """Static exact unified DATA patch roundtrip, not a Git or filesystem mutation."""
    source = before.decode().splitlines(keepends=True)
    lines = patch.decode().splitlines(keepends=True)[2:]
    out, cursor, index = [], 0, 0
    while index < len(lines):
        match = re.fullmatch(r"@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@\n", lines[index])
        assert match is not None
        start = int(match[1]) - 1
        assert start >= cursor
        out.extend(source[cursor:start])
        cursor, old, new, index = start, 0, 0, index + 1
        while index < len(lines) and not lines[index].startswith("@@ "):
            line = lines[index]
            assert line[0] in " +-"
            if line[0] != "+":
                assert source[cursor] == line[1:]
                cursor, old = cursor + 1, old + 1
            if line[0] != "-":
                out.append(line[1:])
                new += 1
            index += 1
        assert old == int(match[2] or 1) and new == int(match[4] or 1)
    return "".join([*out, *source[cursor:]]).encode()


def data_patch(before: object, ops: list[dict]) -> object:
    value = copy.deepcopy(before)
    for op in ops:
        parts = [p.replace("~1", "/").replace("~0", "~") for p in op["path"].strip("/").split("/")]
        owner = value
        for part in parts[:-1]:
            owner = owner[part]
        if op["op"] == "test":
            assert owner[parts[-1]] == op["value"]
        else:
            assert op["op"] == "replace" and parts[-1] in owner
            owner[parts[-1]] = op["value"]
    return value


def diff(before: bytes, after: bytes, path: str) -> bytes:
    return "".join(
        difflib.unified_diff(
            before.decode().splitlines(keepends=True),
            after.decode().splitlines(keepends=True),
            fromfile="a/" + path,
            tofile="b/" + path,
        )
    ).encode()


def main() -> None:
    verified = {}
    for directory, expected in PARENTS.items():
        raw = (ROOT / directory / "packet.manifest.json").read_bytes()
        assert sha(raw) == expected
        files = json.loads(raw)["files"]
        for name, expected_pin in files.items():
            assert pin(ROOT / directory / name) == expected_pin
        verified[directory] = {"sha256": expected, "members": len(files)}
    assert git("rev-parse", HEAD + "^{tree}").decode().strip() == TREE
    assert (
        subprocess.run(["git", "merge-base", "--is-ancestor", MAIN, HEAD], cwd=REPO).returncode == 0
    )
    assert not git(
        "diff",
        "--name-only",
        "326af2ec816190a4c92a09b5e56fc5ae876d1b1e",
        HEAD,
        "--",
        "src",
        "frontend",
        "tests",
    )
    old = read("portal-84d-inputs", "inputs.manifest.json")
    prior = "portal-recovery-browser-94d-inputs"
    prior_record = (ROOT / prior / "immutable-inputs.json").read_bytes()
    immutable = json.loads(prior_record)
    prior_meta = read(prior, "receipt-metadata-child.json")
    profile_before = (ROOT / "portal-84d-inputs/source" / PROFILE).read_bytes()
    assert sha(profile_before) == "f8f861c5273c5628a60d7ccdffa0e6a053321717c3b87e488f2bef2d764f5b2b"
    profile = json.loads(profile_before)
    manifest_raw = git("show", HEAD + ":frontend/portal/dist/assets.manifest.json")
    manifest = json.loads(manifest_raw)
    assert sha(manifest_raw) == "b5f8e5dae23fb63dab7e63e636585f6894af8b5f3086fa967999719b44ae62c9"
    assert len(manifest["sources"]) == 53 and len(manifest["files"]) == 26
    prefix, catalog = "frontend/portal/", "src/trader_dash/portal_bundle.py"
    common = (
        {prefix + n for n in manifest["sources"]}
        | {prefix + "dist/" + r["path"] for r in manifest["files"]}
        | {prefix + "dist/assets.manifest.json", catalog}
    )
    old_common = set(old["groups"]["direct_bundle_pin_proof"]) - {
        "tests/unit/dash/test_portal_bundle.py"
    }
    groups = {
        "node_product_inputs": common | set(profile["source_extra_inputs"]),
        "browser_portal_v2_inputs": common
        | (set(old["groups"]["browser_portal_v2_inputs"]) - old_common),
        "legacy_browser_inputs": set(old["groups"]["legacy_browser_inputs"]),
        "direct_bundle_pin_proof": common | {"tests/unit/dash/test_portal_bundle.py"},
    }
    groups["browser_record_union_inputs"] = (
        groups["browser_portal_v2_inputs"]
        | groups["legacy_browser_inputs"]
        | set(immutable["node_extra_input_paths"])
    )
    all_inputs = set().union(*groups.values())
    receiver_old = read(prior, "receiver-fixture-provenance.json")
    receiver_groups = copy.deepcopy(receiver_old["groups"])
    receiver_groups.update(
        {
            "status_receiver_source": [
                "src/trader_dash/app.py",
                "src/trader_dash/core.py",
                "src/trader_dash/portal_status_http.py",
            ],
            "status_direct_control_source": [
                "tests/unit/dash/test_core_status.py",
                "tests/unit/dash/test_http_status.py",
                "tests/unit/dash/test_portal_status_http.py",
            ],
            "timing_neutral_source": [
                "src/trader_domain/brain_records.py",
                "src/trader_domain/clock_service.py",
                "src/trader_domain/brain_portal_view.py",
            ],
            "timing_direct_control_source": [
                "tests/unit/domain/test_private_discussion_timed_data.py"
            ],
            "separate_p19_source_only": ["tests/integration/test_portal_recovery_restart.py"],
        }
    )
    receiver_paths = set().union(*map(set, receiver_groups.values()))
    pins, bodies = frozen(HEAD, all_inputs | receiver_paths)
    product_pins, _ = frozen(
        PRODUCT, groups["node_product_inputs"] | groups["direct_bundle_pin_proof"]
    )
    assert product_pins == {n: pins[n] for n in product_pins}
    assert sha(bodies[CASE]) == "017dec6a8e61e62bec8ff6c1a3ed6b98f96153bd0d9374ed0cf3abd00e003c52"
    assert (
        pins["tests/unit/dash/test_http_accounts.py"]["sha256"]
        == "206d29d2aba25b171a1122201eab3266762824d82c3867883036803d1b0b23b8"
    )
    for name in groups["legacy_browser_inputs"]:
        assert pins[name] == old["files"][name]
    working = {name: sha((REPO / name).read_bytes()) == row["sha256"] for name, row in pins.items()}
    assert all(working.values())
    counts = {name: len(names) for name, names in groups.items()}
    counts.update(
        node_browser_fixture_union=len(
            groups["node_product_inputs"] | groups["browser_record_union_inputs"]
        ),
        all_unique_component_git_inputs=len(all_inputs),
        receiver_fixture_provenance_unique=len(receiver_paths),
    )
    assert counts == {
        "node_product_inputs": 90,
        "browser_portal_v2_inputs": 88,
        "legacy_browser_inputs": 3,
        "direct_bundle_pin_proof": 82,
        "browser_record_union_inputs": 93,
        "node_browser_fixture_union": 97,
        "all_unique_component_git_inputs": 98,
        "receiver_fixture_provenance_unique": 36,
    }
    capture = {
        "capture_commit": HEAD,
        "capture_tree": TREE,
        "current_main_ancestor": MAIN,
        "capture_role": "INPUT_PROVENANCE_ONLY_NOT_PERMANENT_RECEIPT_HEAD_GATE",
    }
    write(
        "inputs.manifest.json",
        {
            "status": "SOURCE_STATIC_READY_ALL_BEHAVIOR_UNRUN",
            "capture": capture,
            "counts": counts,
            "groups": {n: sorted(v) for n, v in groups.items()},
            "files": {n: pins[n] for n in sorted(all_inputs)},
            "manifest_sha256": sha(manifest_raw),
            "manifest_bytes": len(manifest_raw),
            "production_sources": 53,
            "production_payloads": 26,
            "production_payload_bytes": sum(r["bytes"] for r in manifest["files"]),
            "catalog": pins[catalog],
        },
    )
    write("portal.assets.manifest.json", manifest_raw)
    node_map = {n: pins[n]["sha256"] for n in sorted(groups["node_product_inputs"])}
    profile_after = copy.deepcopy(profile)
    profile_after.update(source_head=HEAD, source_inputs_sha256=node_map)
    profile_raw = encoded(profile_after)
    assert {n for n in profile if profile[n] != profile_after[n]} == {
        "source_head",
        "source_inputs_sha256",
    }
    write("source/" + PROFILE, profile_raw)
    profile_delta = diff(profile_before, profile_raw, PROFILE)
    assert apply_patch(profile_before, profile_delta) == profile_raw
    write("profile-child.patch", profile_delta)
    write(
        "node-profile-input-delta.json",
        {
            "capture": capture,
            "status": "DATA_ONLY_NO_CODE_OR_ADOPTION",
            "parent_profile_sha256": sha(profile_before),
            "replacement_profile_sha256": sha(profile_raw),
            "replace_only": {"source_head": HEAD, "source_inputs_sha256": node_map},
            "added": sorted(set(node_map) - set(profile["source_inputs_sha256"])),
            "removed": sorted(set(profile["source_inputs_sha256"]) - set(node_map)),
            "source_extra_inputs9_unchanged": profile["source_extra_inputs"],
            "all_other_profile_fields_unchanged": True,
        },
    )
    immutable.update(
        head=HEAD,
        manifest_sha256=sha(manifest_raw),
        manifest_bytes=len(manifest_raw),
        manifest_source_count=53,
        manifest_payload_count=26,
        source_inputs_sha256={
            n: pins[n]["sha256"] for n in sorted(groups["browser_record_union_inputs"])
        },
        browser_input_paths=sorted(groups["browser_portal_v2_inputs"]),
    )
    record_raw = encoded(immutable)
    write("immutable-inputs.json", record_raw)
    write(
        "browser-receipt-input-delta.json",
        {
            "status": "DATA_ONLY_NO_CASE_OR_SCOPE_CODE_CHANGE",
            "capture": capture,
            "parent_immutable_record_sha256": sha(prior_record),
            "replacement_immutable_record_sha256": sha(record_raw),
            "browser_count": 88,
            "fixture_record_count": 93,
            "replace_immutable_record_fields": {
                k: v for k, v in immutable.items() if v != json.loads(prior_record)[k]
            },
            "actual_case_pin": pins[CASE],
            "actual_fixture_pin": pins["tests/unit/dash/test_http_accounts.py"],
        },
    )
    control_before = apply_patch(
        (
            ROOT / "portal-84d-inputs/controller-overlay/controllers/browser_flow_controls.py"
        ).read_bytes(),
        (ROOT / prior / "controller-data-pins.patch").read_bytes(),
    )
    assert sha(control_before) == prior_meta["controller_after_sha256"]
    constants = {
        "INPUT_RECORD_SHA256": sha(record_raw),
        "SOURCE_HEAD": HEAD,
        "MANIFEST_SHA256": sha(manifest_raw),
    }
    lines = control_before.decode().splitlines(keepends=True)
    for node in ast.parse(control_before).body:
        if (
            isinstance(node, ast.Assign)
            and isinstance(node.targets[0], ast.Name)
            and node.targets[0].id in constants
        ):
            assert node.lineno == node.end_lineno
            lines[node.lineno - 1] = (
                node.targets[0].id + " = " + json.dumps(constants[node.targets[0].id]) + "\n"
            )
    control_after = "".join(lines).encode()
    old_functions = [
        ast.dump(n, include_attributes=False)
        for n in ast.parse(control_before).body
        if isinstance(n, (ast.FunctionDef, ast.ClassDef))
    ]
    assert old_functions == [
        ast.dump(n, include_attributes=False)
        for n in ast.parse(control_after).body
        if isinstance(n, (ast.FunctionDef, ast.ClassDef))
    ]
    compile(control_after, "UNAPPLIED_BROWSER_CONTROLLER_DATA_CONSTANTS", "exec")
    control_delta = diff(control_before, control_after, "controllers/browser_flow_controls.py")
    assert apply_patch(control_before, control_delta) == control_after
    write("controller-data-pins.patch", control_delta)
    proposal = read("portal-workflow-composed-20261203", "proposal.json")
    proposal = data_patch(
        proposal,
        read("portal-84d-inputs", "receipt-metadata-child.json")["proposal_data_json_patch"],
    )
    proposal = data_patch(proposal, prior_meta["proposal_capture_json_patch"])
    assert sha(encoded(proposal)) == prior_meta["effective_child_proposal_sha256"]
    replacements = {
        "/source_pins/deps~1profiles~1portal-v2-node-amd64.json/candidate_text_sha256": sha(
            profile_raw
        ),
        "/source_pins/deps~1profiles~1portal-v2-node-amd64.json/candidate_bytes": len(profile_raw),
        "/inputs/capture_head": HEAD,
        "/inputs/node_product": 90,
        "/inputs/browser": 88,
        "/inputs/fixture_record": 93,
        "/inputs/exported_controller_union": 97,
        "/inputs/unique_capture_git_inputs": 98,
    }
    ops = []
    for path, value in replacements.items():
        old_value = proposal
        for part in path.strip("/").split("/"):
            old_value = old_value[part.replace("~1", "/").replace("~0", "~")]
        ops.extend(
            [
                {"op": "test", "path": path, "value": old_value},
                {"op": "replace", "path": path, "value": value},
            ]
        )
    proposal_after = data_patch(proposal, ops)
    write("proposal-data-pins.json.patch", ops)
    write(
        "receipt-metadata-child.json",
        {
            "status": "SOURCE_STATIC_READY_ALL_BEHAVIOR_UNRUN",
            "capture": capture,
            "parents": verified,
            "parent_effective_proposal_sha256": sha(encoded(proposal)),
            "replacement_effective_proposal_sha256": sha(encoded(proposal_after)),
            "proposal_data_json_patch": ops,
            "controller_before_sha256": sha(control_before),
            "controller_after_sha256": sha(control_after),
            "controller_fixture_constants_only": constants,
            "new_node_profile_sha256": sha(profile_raw),
            "workflow_function_code_changes": False,
            "source_head_role": "Informational; fresh actual qualifier/receipt binds its own before.head/after identity",
            "assembly": "NEW assembly of sealed8d code, parent84d data then94d capture delta then this child; do not modify/reseal parents or apply code blindly to live canonical files.",
        },
    )
    receiver_files = {}
    for name in sorted(receiver_paths):
        old_pin = receiver_old["files"].get(name, {}).get("after")
        receiver_files[name] = {
            "before_94d": old_pin,
            "after": pins[name],
            "change": "NEW_TO_PROVENANCE"
            if old_pin is None
            else ("UNCHANGED" if old_pin == pins[name] else "CHANGED"),
            "component_membership": {g: name in ns for g, ns in groups.items()},
        }
    write(
        "receiver-fixture-provenance.json",
        {
            "status": "FROZEN_SOURCE_ONLY_NO_BEHAVIOR_OR_SCOPE_EXTENSION",
            "capture": capture,
            "prior_capture": PRIOR,
            "groups": receiver_groups,
            "files": receiver_files,
            "python_status_helper_is_not_Node_input": True,
            "P19_integration_is_source_only": True,
            "missing_status_producer_control_is_not_positive_status_flow": True,
        },
    )
    proof_specs = {
        "browser-system-status-sourceproof.json": "d3f8fee2fa6c6fcdfa49845704baf537be406bea839cffca2eb02e5fc7ef004d",
        "browser-system-status-source.patch": "b3ba5972560eabc68a0bfc21121f0d2609bbfd7f2d06b9ad0789a801f2fc9daf",
        "system-status-ui-b5-committed-readback.json": "b2fec71904b11508a6b5369e877ec0bccbb048f093bc660fa8b645cc5a431470",
        "system-status-ui-b5-staged-readback.json": "ac9916777c739f116b9b227eb2d305a086aec42e4feb72eff509e25527d83768",
        "system-status-ui-build-b5f8e5da.proof.json": "e63ff558e14af3f313369e211a6d1cfec474783382e56f462df7cb08657d6c10",
    }
    refs = {}
    for name, expected in proof_specs.items():
        refs[name] = pin(ROOT / name)
        assert refs[name]["sha256"] == expected
    committed = json.loads((ROOT / "system-status-ui-b5-committed-readback.json").read_bytes())
    assert committed["head"] == PRODUCT and len(committed["paths"]) == 84
    for name, expected in committed["paths"].items():
        assert expected == {
            "blob": pins[name]["git_blob"],
            "bytes": pins[name]["bytes"],
            "sha256": pins[name]["sha256"],
        }
    browser_proof = json.loads((ROOT / "browser-system-status-sourceproof.json").read_bytes())
    for name, expected in browser_proof["source_pins"].items():
        assert expected == {"bytes": pins[name]["bytes"], "sha256": pins[name]["sha256"]}
    assert browser_proof["file"]["after_sha256"] == pins[CASE]["sha256"]
    write(
        "source-proof-references.json",
        {
            "status": "EXACT_EXISTING_SOURCE_STATIC_ASSOCIATION_NOT_NEW_RUNTIME",
            "proofs": refs,
            "committed84_Git_bytes_match_at59bc": True,
            "old23_browser_nodes_preserved_as_original_proof_reports": True,
            "source_corpus": "original200/198DOM+2nativeNUL refusals unchanged",
            "browser_proof_limit": browser_proof["limits"],
            "embedded_JS_syntax_reported": browser_proof["embedded_javascript"]["total_compiled"],
            "runtime_credit": False,
        },
    )
    public = read("portal-84d-inputs", "public-input-provenance.json")
    for row in public["archives"]:
        raw = (ROOT.parent.parent / row["cache_relative"]).read_bytes()
        assert len(raw) == row["bytes"] and sha(raw) == row["sha256"]
        if "integrity" in row:
            assert (
                row["integrity"]
                == "sha512-" + base64.b64encode(hashlib.sha512(raw).digest()).decode()
            )
    for row in public["standalone_public_licences_verified"]:
        assert pin(ROOT.parent.parent / row["cache_relative"]) == {
            k: row[k] for k in ("bytes", "sha256")
        }
    write(
        "public-input-provenance.json",
        {
            "status": "EXACT_PUBLIC_BYTES_REUSED_NO_INSTALL_OR_RUNTIME",
            "parent_public_provenance_sha256": sha(
                (ROOT / "portal-84d-inputs/public-input-provenance.json").read_bytes()
            ),
            "archives": public["archives"],
            "npm_SRI_verified": public["npm_sri_verified"],
            "standalone_public_licences": public["standalone_public_licences_verified"],
            "pinned_images": public["pinned_images"],
            "runtime_images_observed": False,
            "all_non_input_profile_fields_unchanged": True,
        },
    )
    helper = (
        ROOT / "portal-workflow-composed-20261203/source/scripts/linux_portal_node_control.py"
    ).read_bytes()
    tree = ast.parse(helper)
    extras = next(
        ast.literal_eval(n.value)
        for n in tree.body
        if isinstance(n, ast.AnnAssign)
        and isinstance(n.target, ast.Name)
        and n.target.id == "SOURCE_EXTRAS"
    )
    names = [
        prefix + "src/SystemStatusPanel.tsx",
        prefix + "src/discussion_timing.ts",
        prefix + "src/system_status.ts",
    ]
    assert all(
        re.fullmatch(r"(?:src|public)/(?:[A-Za-z0-9_-]+/)*[A-Za-z0-9_.-]+", n.removeprefix(prefix))
        for n in names
    )
    assert (
        "src/trader_dash/portal_status_http.py" not in extras
        and "src/trader_dash/portal_status_http.py" not in node_map
    )
    controller_check = subprocess.run(
        [
            "C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe",
            "check",
            "--no-cache",
            "--select",
            "E9,F",
            "--stdin-filename",
            "controllers/browser_flow_controls.py",
            "-",
        ],
        input=control_after,
        capture_output=True,
        check=True,
    )
    compile(Path(__file__).read_bytes(), str(__file__), "exec")
    for path in OUT.rglob("*.json*"):
        json.loads(path.read_bytes())
    observed_head = git("rev-parse", "HEAD").decode().strip()
    observed_clean = not git("status", "--porcelain")
    write(
        "sourceproof.json",
        {
            "status": "SOURCE_STATIC_READY_ALL_BEHAVIOR_UNRUN",
            "capture": capture,
            "parents_reverified_once": verified,
            "counts": counts,
            "observed_worktree_head": observed_head,
            "observed_worktree_clean": observed_clean,
            "all_named_working_bytes_match_frozen_Git": True,
            "Node_product_bytes_unchanged_from_d718": True,
            "profile_only_two_data_fields_changed": True,
            "controller_only_three_data_constants_changed": constants,
            "controller_function_class_ASTs_unchanged": True,
            "profile_and_controller_patch_roundtrips": True,
            "exact_effective_proposal_RFC6902_roundtrip": True,
            "compile_builder_and_controller_in_memory": "PASS_NO_IMPORTS",
            "Ruff_controller_E9_F": controller_check.stdout.decode().strip(),
            "all_JSON_parse": "PASS",
            "new_three_frontend_names_fit_existing_closed_rules": names,
            "Node_source_extra_allowlist_change": False,
            "workflow_function_code_change": False,
            "official_Node_adoption_remaining": "At59bc profile/helper/Dockerfile and portal-node-contracts Gate registration remain absent; original8d owner adoption is separate, no new input-name defect.",
            "browser_behavior_limit": "Actual native503 missing-producer + recovery selector control UNRUN; positive status/native factory/runtime and old/new browser qualification not inferred.",
            "future_source_association": "Pending P6/Lab/P16 edits need their actual affected-source association; no permanent capture-head equality rule.",
            "Node_browser_SQL_build_install_SSH_sync_Git_source_effects": "NONE",
            "source_accepted": False,
            "phase_accepted": False,
        },
    )


if __name__ == "__main__":
    main()
