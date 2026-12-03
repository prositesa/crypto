"""Frozen public Git/input association only; no product/controller execution."""

from __future__ import annotations

import ast
import base64
import difflib
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
WORK = Path("C:/Users/NSDAA/.codex/worktrees/phase17-closure/CRYPTO")
CACHE = ROOT / ".cache/integration/p17-resume-20261202"
CHILD = CACHE / "portal-84d-inputs"
PARENT = CACHE / "portal-workflow-composed-20261203"
HEAD = "19de1b36fb847fc8b4d82aac73cb64cc44e62356"
OLD = "496ec8b8147a05e0074b2e9823ab673aaf8c4971"
PROFILE = "source/deps/profiles/portal-v2-node-amd64.json"
PROFILE_SHA = "cc6a2ad6434e3b85ef655fe6c9e3d308439c6595afcb85c47e4cba94aac57e9d"


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def git(*args: str) -> bytes:
    return subprocess.run(["git", *args], cwd=WORK, check=True, stdout=subprocess.PIPE).stdout


def write(relative: str, value: object) -> None:
    path = CHILD / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(value, ensure_ascii=True, indent=2) + "\n", encoding="utf-8", newline="\n"
    )


def sealed(folder: Path, expected: str) -> dict:
    raw = (folder / "packet.manifest.json").read_bytes()
    assert sha(raw) == expected
    manifest = json.loads(raw)
    for relative, pin in manifest["files"].items():
        body = (folder / relative).read_bytes()
        assert len(body) == pin["bytes"] and sha(body) == pin["sha256"], relative
    return manifest


def frozen(relative: str, commit: str = HEAD) -> tuple[bytes, dict]:
    lines = git("ls-tree", "-z", commit, "--", relative).split(b"\0")
    lines = [line for line in lines if line]
    assert len(lines) == 1, (commit, relative)
    meta, name = lines[0].split(b"\t", 1)
    mode, kind, oid = meta.decode("ascii").split()
    assert name.decode("utf-8") == relative and mode == "100644" and kind == "blob"
    raw = git("cat-file", "blob", oid)
    assert hashlib.sha1(b"blob " + str(len(raw)).encode("ascii") + b"\0" + raw).hexdigest() == oid
    return raw, {"mode": mode, "git_blob": oid, "bytes": len(raw), "sha256": sha(raw)}


def changes(before: dict[str, str], after: dict[str, str]) -> dict:
    return {
        "added": {k: after[k] for k in sorted(after.keys() - before.keys())},
        "removed": {k: before[k] for k in sorted(before.keys() - after.keys())},
        "changed": {
            k: {"before": before[k], "after": after[k]}
            for k in sorted(before.keys() & after.keys())
            if before[k] != after[k]
        },
        "unchanged_count": sum(before[k] == after[k] for k in before.keys() & after.keys()),
    }


def proposal_ops(updates: dict[str, object]) -> list[dict]:
    parent = json.loads((PARENT / "proposal.json").read_bytes())
    result = []
    for pointer, value in updates.items():
        keys = [key.replace("~1", "/").replace("~0", "~") for key in pointer.split("/")[1:]]
        node = parent
        for key in keys[:-1]:
            node = node[key]
        result.extend(
            [
                {"op": "test", "path": pointer, "value": node[keys[-1]]},
                {"op": "replace", "path": pointer, "value": value},
            ]
        )
    return result


def main() -> None:
    parent = sealed(PARENT, "8d979b556bf118a8f53568321fb30c36a8f146e848f1782c98cb5de309d2237b")
    sealed(
        CACHE / "portal-c9d8-inputs",
        "6784ddbd0ec12e2f6121547b196df88babc34a13cdf03e728779a947812b761d",
    )
    tree = git("rev-parse", HEAD + "^{tree}").decode("ascii").strip()
    assert tree == "9ade8ddf7c25e2896c62fd0eda2d9771f1e2f4a8"
    manifest_name = "frontend/portal/dist/assets.manifest.json"
    body, manifest_pin = frozen(manifest_name)
    assert (
        sha(body) == "84d74f112a74756b9a06aa56626849186b85d05a7d5dc0311cf917263fa12a65"
        and len(body) == 33026
    )
    manifest = json.loads(body)
    assert len(manifest["sources"]) == 50 and len(manifest["files"]) == 26
    assert sum(row["bytes"] for row in manifest["files"]) == 1975704
    old_manifest = json.loads(
        (CACHE / "portal-c9d8-inputs/portal.assets.manifest.json").read_bytes()
    )
    before_content = {"frontend/portal/" + k for k in old_manifest["sources"]}
    before_content |= {"frontend/portal/dist/" + row["path"] for row in old_manifest["files"]}
    after_content = {"frontend/portal/" + k for k in manifest["sources"]}
    after_content |= {"frontend/portal/dist/" + row["path"] for row in manifest["files"]}
    old_profile_raw = (PARENT / PROFILE).read_bytes()
    assert sha(old_profile_raw) == PROFILE_SHA
    old_profile = json.loads(old_profile_raw)
    old_record_raw = (PARENT / "immutable-inputs.json").read_bytes()
    old_record = json.loads(old_record_raw)
    old_groups = json.loads((CACHE / "portal-c9d8-inputs/inputs.manifest.json").read_bytes())[
        "groups"
    ]
    names = {}
    names["node_product_inputs"] = (
        set(old_profile["source_inputs_sha256"]) - before_content
    ) | after_content
    names["browser_portal_v2_inputs"] = (
        set(old_record["browser_input_paths"]) - before_content
    ) | after_content
    names["legacy_browser_inputs"] = set(old_record["old_input_paths"])
    names["browser_record_union_inputs"] = (
        set(old_record["source_inputs_sha256"]) - before_content
    ) | after_content
    direct_key = next(key for key in old_groups if key.startswith("direct_bundle"))
    names["direct_bundle_pin_proof"] = (
        set(old_groups[direct_key]) - before_content
    ) | after_content
    component_names = set().union(*names.values())
    entries, raws = {}, {}
    for relative in sorted(component_names):
        raws[relative], entries[relative] = frozen(relative)
    for relative, expected in manifest["sources"].items():
        assert sha(raws["frontend/portal/" + relative]) == expected
    for row in manifest["files"]:
        raw = raws["frontend/portal/dist/" + row["path"]]
        assert sha(raw) == row["sha256"] and len(raw) == row["bytes"]
    catalog = entries["src/trader_dash/portal_bundle.py"]
    assert catalog["sha256"] == "b2d3583356d0094490cbec62797be56f1166f0672b3298765509c544a0686ca8"
    assignments = {
        n.target.id: ast.literal_eval(n.value)
        for n in ast.parse(raws["src/trader_dash/portal_bundle.py"]).body
        if isinstance(n, ast.AnnAssign)
        and isinstance(n.target, ast.Name)
        and n.target.id in {"BUNDLE_MANIFEST_SHA256", "BUNDLE_MANIFEST_BYTES"}
    }
    assert assignments == {"BUNDLE_MANIFEST_SHA256": sha(body), "BUNDLE_MANIFEST_BYTES": len(body)}
    capture = {
        "capture_commit": HEAD,
        "capture_tree": tree,
        "capture_commit_role": "INPUT_PROVENANCE_ONLY_NOT_A_FUTURE_HEAD_EQUALITY_GATE",
        "future_frozen_head": "Original future qualifier/receipt ident binds its own before/after HEAD/tree and full pre-gate; unchanged relevant inputs may be reused across later backend-only commits",
    }
    counts = {k: len(v) for k, v in names.items()}
    counts["all_unique_component_git_inputs"] = len(component_names)
    counts["node_browser_fixture_union"] = len(
        names["node_product_inputs"] | names["browser_record_union_inputs"]
    )
    assert counts["node_product_inputs"] == 87 and counts["browser_portal_v2_inputs"] == 85
    assert (
        counts["browser_record_union_inputs"] == 90
        and len(component_names) == 95
        and counts["node_browser_fixture_union"] == 94
    )
    write(
        "inputs.manifest.json",
        {
            "schema": "p17.portal-84d-input-association.v1",
            "status": "IMMUTABLE_INPUT_METADATA_ONLY_ALL_BEHAVIOR_UNRUN",
            "capture": capture,
            "production_manifest": {
                "path": manifest_name,
                **manifest_pin,
                "source_count": 50,
                "payload_count": 26,
                "payload_bytes": 1975704,
            },
            "catalog": catalog,
            "groups": {k: sorted(v) for k, v in names.items()},
            "counts": counts,
            "files": entries,
            "old_output_absent": not git(
                "ls-tree", HEAD, "--", "frontend/portal/dist/assets/portal-DIQKUJBV.js"
            ).strip(),
        },
    )
    (CHILD / "portal.assets.manifest.json").write_bytes(body)
    new_profile = json.loads(old_profile_raw)
    new_profile["source_inputs_sha256"] = {
        k: entries[k]["sha256"] for k in sorted(names["node_product_inputs"])
    }
    new_profile["source_head"] = HEAD
    profile_raw = (json.dumps(new_profile, indent=2) + "\n").encode("utf-8")
    path = CHILD / PROFILE
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(profile_raw)
    assert {k for k in old_profile if old_profile[k] != new_profile[k]} == {
        "source_inputs_sha256",
        "source_head",
    }
    patch = (
        "diff --git a/deps/profiles/portal-v2-node-amd64.json b/deps/profiles/portal-v2-node-amd64.json\n"
        + "".join(
            difflib.unified_diff(
                old_profile_raw.decode("utf-8").splitlines(keepends=True),
                profile_raw.decode("utf-8").splitlines(keepends=True),
                fromfile="a/deps/profiles/portal-v2-node-amd64.json",
                tofile="b/deps/profiles/portal-v2-node-amd64.json",
            )
        )
    )
    (CHILD / "profile-child.patch").write_text(patch, encoding="utf-8", newline="\n")
    write(
        "node-profile-input-delta.json",
        {
            "schema": "p17.node-profile-input-child.v1",
            "status": "DATA_ONLY_REPLACEMENT_PROFILE_NOT_ADOPTED",
            "parent_composed_manifest_sha256": "8d979b556bf118a8f53568321fb30c36a8f146e848f1782c98cb5de309d2237b",
            "parent_profile_sha256": PROFILE_SHA,
            "replacement_profile_sha256": sha(profile_raw),
            "capture": capture,
            "replace_profile_data_fields": {
                k: new_profile[k] for k in ("source_inputs_sha256", "source_head")
            },
            "changed_inputs": changes(
                old_profile["source_inputs_sha256"], new_profile["source_inputs_sha256"]
            ),
            "unchanged_all_other_profile_fields": True,
            "runtime_head_equality_gate_added": False,
            "behavior": "UNRUN",
        },
    )
    record = json.loads(old_record_raw)
    record.update(
        head=HEAD,
        manifest_sha256=sha(body),
        manifest_bytes=len(body),
        manifest_source_count=50,
        manifest_payload_count=26,
        source_inputs_sha256={
            k: entries[k]["sha256"] for k in sorted(names["browser_record_union_inputs"])
        },
        browser_input_paths=sorted(names["browser_portal_v2_inputs"]),
        old_input_paths=sorted(names["legacy_browser_inputs"]),
    )
    record_raw = (json.dumps(record, indent=2) + "\n").encode("utf-8")
    (CHILD / "immutable-inputs.json").write_bytes(record_raw)
    write(
        "browser-receipt-input-delta.json",
        {
            "schema": "p17.browser-receipt-input-child.v1",
            "status": "DATA_ONLY_NO_RUNTIME_CASE_CHANGE",
            "capture": capture,
            "parent_immutable_record_sha256": sha(old_record_raw),
            "replacement_immutable_record_sha256": sha(record_raw),
            "browser_input_count": 85,
            "fixture_record_count": 90,
            "replace_browser_source_inputs_sha256": {
                k: entries[k]["sha256"] for k in sorted(names["browser_portal_v2_inputs"])
            },
            "replace_immutable_record_fields": {
                k: record[k] for k in record if old_record.get(k) != record[k]
            },
        },
    )
    browser_path = "controllers/browser_flow_controls.py"
    browser_old = (PARENT / browser_path).read_text(encoding="utf-8")
    browser_new = (
        browser_old.replace(sha(old_record_raw), sha(record_raw))
        .replace(OLD, HEAD)
        .replace(old_record["manifest_sha256"], sha(body))
    )
    old_functions = {
        n.name: ast.dump(n, include_attributes=False)
        for n in ast.parse(browser_old).body
        if isinstance(n, ast.FunctionDef)
    }
    new_functions = {
        n.name: ast.dump(n, include_attributes=False)
        for n in ast.parse(browser_new).body
        if isinstance(n, ast.FunctionDef)
    }
    assert old_functions == new_functions
    target = CHILD / "controller-overlay" / browser_path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(browser_new, encoding="utf-8", newline="\n")
    (CHILD / "controller-data-pins.patch").write_text(
        "diff --git a/"
        + browser_path
        + " b/"
        + browser_path
        + "\n"
        + "".join(
            difflib.unified_diff(
                browser_old.splitlines(keepends=True),
                browser_new.splitlines(keepends=True),
                fromfile="a/" + browser_path,
                tofile="b/" + browser_path,
            )
        ),
        encoding="utf-8",
        newline="\n",
    )
    operations = proposal_ops(
        {
            "/source_pins/deps~1profiles~1portal-v2-node-amd64.json/candidate_text_sha256": sha(
                profile_raw
            ),
            "/source_pins/deps~1profiles~1portal-v2-node-amd64.json/candidate_bytes": len(
                profile_raw
            ),
            "/inputs/capture_head": HEAD,
            "/inputs/node_product": 87,
            "/inputs/browser": 85,
            "/inputs/fixture_record": 90,
            "/inputs/exported_controller_union": 94,
            "/inputs/unique_capture_git_inputs": 95,
        }
    )
    write("proposal-data-pins.json.patch", operations)
    write(
        "receipt-metadata-child.json",
        {
            "schema": "p17.portal-84d-receipt-metadata-child.v1",
            "status": "PROPOSAL_OVERLAY_ONLY_NO_ADOPTION",
            "capture": capture,
            "parent_composed_manifest_sha256": "8d979b556bf118a8f53568321fb30c36a8f146e848f1782c98cb5de309d2237b",
            "parent_proposal_sha256": sha((PARENT / "proposal.json").read_bytes()),
            "proposal_data_json_patch": operations,
            "patch_semantics": "RFC6902 test+replace; JSON-pointer escaped exact path key; proposal overlay only",
            "controller_fixture_constants_only": {
                "INPUT_RECORD_SHA256": sha(record_raw),
                "SOURCE_HEAD": HEAD,
                "MANIFEST_SHA256": sha(body),
            },
            "workflow_code_change_needed": False,
            "old_framework_c0_qualifies_new_bundle": False,
        },
    )
    roots = ROOT / ".cache"
    provenance = json.loads(
        (CACHE / "portal-c9d8-inputs/public-input-provenance.json").read_bytes()
    )
    verified = []
    for archive in provenance["archives"]:
        raw = (roots / archive["cache_relative"]).read_bytes()
        assert sha(raw) == archive["sha256"] and len(raw) == archive["bytes"]
        if "integrity" in archive:
            algorithm, value = archive["integrity"].split("-", 1)
            assert (
                algorithm == "sha512"
                and base64.b64encode(hashlib.sha512(raw).digest()).decode("ascii") == value
            )
        verified.append(archive)
    assert len(verified) == 13 and sum("integrity" in row for row in verified) == 12
    licences = []
    for row in [old_profile["node_license_artifact"], *old_profile["source_license_inputs"]]:
        raw = (roots / row["cache_relative"]).read_bytes()
        assert sha(raw) == row["sha256"] and len(raw) == row["bytes"]
        licences.append(row)
    write(
        "public-input-provenance.json",
        {
            "schema": "p17.portal-public-node-input-provenance.v2",
            "status": "STATIC_BYTE_READBACK_ONLY_NO_EXECUTION",
            "parent_composed_profile_sha256": PROFILE_SHA,
            "archives": verified,
            "npm_sri_verified": 12,
            "standalone_public_licences_verified": licences,
            "all_other_profile_declarations_unchanged": True,
            "pinned_images": {
                "node_parent": old_profile["parent"],
                "browser_profile_sha256_unchanged": entries[
                    "deps/profiles/portal-browser-amd64.json"
                ]["sha256"],
            },
            "image_runtime_observed": False,
            "member_elf_license_provenance": "Reused only through identical archive bytes and sealed prior public provenance; no extraction/execution/qualification",
            "node_metadata": provenance["node"],
        },
    )
    proof_refs = {}
    for name, expected in [
        (
            "frontend-84d-staged-readback.json",
            "23845d9ce81cb8648cb9a3e1d67e501a014cee98089365904395db676676ac7c",
        ),
        (
            "frontend-84d-committed-readback.json",
            "a4be18c7d0fad7d71c349e7df25c950d18ee6de8189dd3637f374d11d4c3e043",
        ),
        (
            "recovery-ui-build-84d74f11.proof.json",
            "178cf39a49d04df7c3fb04d19c8454c7841d34b559114d6f33946fef4b45ca64",
        ),
    ]:
        raw = (CACHE / name).read_bytes()
        assert sha(raw) == expected
        proof_refs[name] = {
            "sha256": expected,
            "bytes": len(raw),
            "runtime_credit_from_this_child": False,
        }
    staged = json.loads((CACHE / "frontend-84d-staged-readback.json").read_bytes())
    assert len(staged["files"]) == 81
    for relative, row in staged["files"].items():
        _, actual = frozen(relative)
        assert (
            actual["git_blob"] == row["git_blob"]
            and actual["sha256"] == row["sha256"]
            and actual["bytes"] == row["bytes"]
        )
    write(
        "source-proof-references.json",
        {
            "status": "EXACT_EXISTING_PROOF_ASSOCIATION_NO_NEW_RUNTIME",
            "proofs": proof_refs,
            "all_81_committed_git_blobs_match_staged_readback": True,
        },
    )
    print(
        json.dumps(
            {
                "capture": capture,
                "counts": counts,
                "profile_sha256": sha(profile_raw),
                "immutable_record_sha256": sha(record_raw),
                "parent_members_unchanged": len(parent["files"]),
            }
        )
    )


if __name__ == "__main__":
    main()
