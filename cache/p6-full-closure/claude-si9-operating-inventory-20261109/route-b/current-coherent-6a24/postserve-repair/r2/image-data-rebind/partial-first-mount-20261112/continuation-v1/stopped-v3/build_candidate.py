"""Finite source-only derivation; never executes RouterOS or changes old evidence."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path


OUT = Path(__file__).resolve().parent
CONTINUATION = OUT.parent
D = CONTINUATION.parent.parent
R = Path("C:/Users/NSDAA/CRYPTO")
ROLES = ("ws", "wsx", "sbox", "probe")
RUN = "nvme1/test/data/si9b-9d92eeda"
CLAIM = "a8f9cbc679b66c68e2c403bec983dff13741ac3a"


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def pinned(path: Path, digest: str) -> bytes:
    raw = path.read_bytes()
    if sha(raw) != digest:
        raise ValueError(f"Original input changed: {path.name}")
    return raw


def write_exact(name: str, raw: bytes) -> None:
    target = OUT / name
    if target.exists():
        if target.read_bytes() != raw:
            raise ValueError(f"Preserve conflicting existing artifact: {name}")
    else:
        with target.open("xb") as stream:
            stream.write(raw)


def json_bytes(value: object) -> bytes:
    return (json.dumps(value, ensure_ascii=True, indent=2, sort_keys=True) + "\n").encode("utf-8")


old03_path = CONTINUATION / "stopped-v2/03-stopped-containers.rsc"
old09_path = D / "root-kit-tagfix-1d1d08a8/09-rollback.rsc"
old01_path = D / "stage1-actual-u0-prepared-9d92eeda/01-setup.rsc"
o0_path = D / "ACTUAL-SI9B-PREPARE1D-ARM-A/ROOT_ACTUAL_O0_RESULT.json"
raw_o0_path = D / "ACTUAL-SI9B-PREPARE1D-ARM-A/archive/router-result.json"
failure_path = CONTINUATION / "stopped-v2/USER_FIRST_ADD_REFUSAL.json"
table_path = D / "source-1d1d08a8/NATIVE_TABLES.json"
native_path = D / "source-1d1d08a8/tests/unit/deploy/test_si9_route_b_controls.py"
control_path = D / "source-1d1d08a8/scripts/linux_si9_root_control.py"
old03 = pinned(old03_path, "81761954422007ca75a6242145671619fef35723d1344c6c55c7fb05eb86a175")
old09 = pinned(old09_path, "ff619a6ac49c59b95763e96040009291270255ee73498d1875c008c937d7376f")
old01 = pinned(old01_path, "c76bc8e6820afe8720a171452be08597c802022cc13bc823aaf0ae64419a00cb")
o0 = pinned(o0_path, "e15aacdf9a32605f968dc3c1af02464c4418e84ad2cba9a58f5b90720a41a25e")
raw_o0 = pinned(raw_o0_path, "3c971aa877e5c6c9898956632af3705be2c3bc937b3dd22a904ce02dd3d3ec3f")
failure = pinned(failure_path, "dca30e31b2967d1a9362cfee8698d0fb7af8625e57b33dc9aa0080fb6446917e")
table_raw = pinned(table_path, "50319d8aa86dafdda44ed8608a8bdddd2b947d4c5f5d71c2acab346c0f79949b")
native = pinned(native_path, "c788d88fc75de6063faf17bfefb5c4235469102e90af7b4389f37647f1d49e7b")
control = pinned(control_path, "704ecd32e8e6448d74562569ef85637acbfdd445392ed04e1a6bd26a9722d114")
inputs = {
    str(path.relative_to(R)): raw
    for path, raw in (
        (old03_path, old03), (old09_path, old09), (old01_path, old01),
        (o0_path, o0), (raw_o0_path, raw_o0), (failure_path, failure),
        (table_path, table_raw), (native_path, native), (control_path, control),
    )
}
tables = json.loads(table_raw)
prepared = {RUN + ("/" + name if name else "") for name in tables["opaque_rows"]}
assert tables["opaque_root"] == "si9b-9d92eeda"
assert prepared == {RUN, *(RUN + "/" + name for name in (*ROLES, "layers"))}
parents = {RUN + "/" + role for role in ROLES}
leaves = {parent + "/rootfs" for parent in parents}
assert parents <= prepared
assert prepared.isdisjoint(leaves)
assert {leaf.rsplit("/", 1)[0] for leaf in leaves} == parents

text03 = old03.decode("utf-8")
assert "\r" not in text03
old_adds = [line for line in text03.splitlines() if line.startswith("  /container/add ")]
assert len(old_adds) == len(ROLES)
changed03 = text03
for role in ROLES:
    token = f"root-dir={RUN}/{role} layer-dir="
    assert changed03.count(token) == 1
    changed03 = changed03.replace(token, f"root-dir={RUN}/{role}/rootfs layer-dir=")
guards = [
    '  :if ([:len [/file/find where (name="' + RUN + '/' + role + '/rootfs" or name="/'
    + RUN + '/' + role + '/rootfs")]] != 0) do={ :error "SI9B_EXTRACTION_LEAF_ALREADY_EXISTS '
    + role + '" }\n'
    for role in ROLES
]
guard_block = "".join(guards)
first_add = changed03.index("  /container/add ")
new03 = (changed03[:first_add] + guard_block + changed03[first_add:]).encode("utf-8")
inverse03 = new03.decode("utf-8").replace(guard_block, "", 1)
for role in ROLES:
    inverse03 = inverse03.replace(f"root-dir={RUN}/{role}/rootfs layer-dir=", f"root-dir={RUN}/{role} layer-dir=")
assert inverse03.encode("utf-8") == old03
new_adds = [line for line in new03.decode("utf-8").splitlines() if line.startswith("  /container/add ")]
expected_adds = [line.replace(f"root-dir={RUN}/{role} layer-dir=", f"root-dir={RUN}/{role}/rootfs layer-dir=") for role, line in zip(ROLES, old_adds, strict=True)]
assert new_adds == expected_adds
assert set(re.findall(r"root-dir=(\S+) layer-dir=", "\n".join(new_adds))) == leaves
assert all(new03.index(guard.encode("utf-8")) < new03.index(b"  /container/add ") for guard in guards)
assert new03.count(b"SI9B_EXTRACTION_LEAF_ALREADY_EXISTS ") == 4
assert [line for line in new03.splitlines() if b"SI9B_LAYOUT_ABSENT" in line] == [line for line in old03.splitlines() if b"SI9B_LAYOUT_ABSENT" in line]
assert new03.count(b"  /container/add ") == old03.count(b"  /container/add ") == 4
assert new03.count(b"/container/start") == new03.count(b"/container/remove") == 0

text09 = old09.decode("utf-8")
new09_text = text09
old_expressions = [f'("{prefix}{RUN}/" . $n)' for prefix in ("", "/")]
new_expressions = [f'("{prefix}{RUN}/" . $n . "/rootfs")' for prefix in ("", "/")]
for before, after in zip(old_expressions, new_expressions, strict=True):
    assert new09_text.count(before) == 1
    new09_text = new09_text.replace(before, after)
inverse09 = new09_text
for before, after in zip(old_expressions, new_expressions, strict=True):
    assert inverse09.count(after) == 1
    inverse09 = inverse09.replace(after, before)
assert inverse09.encode("utf-8") == old09
new09 = new09_text.encode("utf-8")
assert new09.count(b"SI9B_FOREIGN_ROOT") == old09.count(b"SI9B_FOREIGN_ROOT")
assert new09.count(b"<<VERIFY:") == old09.count(b"<<VERIFY:")

observation = json.loads(raw_o0)["root_control"]["receipt"]["observation"]
owned = observation["census"]["si9b/owned.json"]
assert sha(owned["text"].encode("utf-8")) == owned["sha256"] == "445472ee41841ac50cc2ada4a3d14bb9d84365dc68ef39e6946822d9f48f8462"
owned_record = json.loads(owned["text"])
parent_capsules = {
    path: owned_record["owned"][path.removeprefix("nvme1/test/data/")]
    for path in sorted(prepared)
}
assert all(row[:5] == observation["census"][path.removeprefix("nvme1/test/data/")]["id"][:5] for path, row in parent_capsules.items())
stage1_path = D / "stage1-actual-u0-prepared-9d92eeda/KIT-STAGE1.json"
stage1_raw = stage1_path.read_bytes()
stage1 = json.loads(stage1_raw)
assert stage1["files"] == {"01-setup.rsc": sha(old01)}

write_exact("03-stopped-containers.rsc", new03)
write_exact("09-rollback.rsc", new09)
for path, raw in inputs.items():
    assert (R / path).read_bytes() == raw, path
assert stage1_path.read_bytes() == stage1_raw

proof = {
    "status": "SOURCE_ONLY_CANDIDATE_NOT_RELEASED",
    "claim": CLAIM,
    "original_inputs": {path: {"sha256": sha(raw), "bytes": len(raw)} for path, raw in inputs.items()},
    "outputs": {"03-stopped-containers.rsc": {"sha256": sha(new03), "bytes": len(new03)}, "09-rollback.rsc": {"sha256": sha(new09), "bytes": len(new09)}},
    "whole_inverse03_exact": True,
    "whole_inverse09_exact": True,
    "four_add_lines_only_root_dir_suffix": True,
    "four_explicit_leaf_absence_guards_before_all_adds": True,
    "all_original_guards_and_other_bytes_unchanged": True,
    "prepared_parent_extraction_leaf_sets_disjoint": True,
    "prepared_parent_paths": sorted(prepared),
    "extraction_leaf_paths": sorted(leaves),
    "original_parent_capsules_unchanged": parent_capsules,
    "owned_record": {"sha256": owned["sha256"], "id": owned["id"], "source": "original O0 archive; no current native read or modification"},
    "original_stage1": {"manifest_sha256": sha(stage1_raw), "01_sha256": sha(old01), "unchanged_before_after": True},
    "original_accepted_kits_function_unchanged": True,
    "actual_failure": json.loads(failure),
    "guard_lines": [guard.rstrip("\n") for guard in guards],
    "rollback_exact_expression_delta": list(zip(old_expressions, new_expressions, strict=True)),
    "authoring_script_sha256": sha(Path(__file__).read_bytes()),
    "not_run": ["RouterOS", "SSH", "native", "tests", "deploy", "image build", "prepare", "delete", "operator", "rollback"],
}
write_exact("PROOF.json", json_bytes(proof))
candidate = {
    "status": "SOURCE_ONLY_PENDING_ROOT_REVIEW_AND_ACTUAL_FOUR_LEAF_ABSENCE",
    "claim": CLAIM,
    "proof_sha256": sha(json_bytes(proof)),
    "operator": {"path": str(OUT / "03-stopped-containers.rsc"), "sha256": sha(new03), "bytes": len(new03)},
    "rollback_template": {"path": str(OUT / "09-rollback.rsc"), "sha256": sha(new09), "bytes": len(new09), "contains_verify_placeholders": True, "runnable": False},
    "history": "Actual failed8176 -> separately frozen new continuation. Original01/O0/owned.json/parents/failed operator unchanged; no retroactive success or new identity adoption.",
    "remaining": ["Root independent source review", "Actual user four-leaf absence and current original guard evidence", "Root stopped-only release", "Actual extraction result, CIDs, roots and image", "Original post-extraction ID5/transfer join", "Target HEALTHCHECK disposition before any start"],
    "transport_implications": {
        "current_router_files_changed": False,
        "original01": "Keep original c76bc8e6820afe8720a171452be08597c802022cc13bc823aaf0ae64419a00cb and original stage1 manifest. Do not recopy or replace01; accepted_kits equality remains intact.",
        "continuation03": "Separate Root-bound user terminal continuation, not a replacement for kit file03-ws-first.rsc. It is not added to the native closed14 kit file set or router deploy manifest by this preparation.",
        "final09": "New 09 is a template differing only in two exact root-comparison expressions. Root's final binding must fill actual OWN_ROOT (nested rootfs), original newly-issued CID and all existing VERIFY inputs. Resulting fully-bound bytes need their own hash/size; the template hash is not the later transported hash.",
        "final_manifest": "In the separately reviewed FINAL KIT.json, bind fully rendered09's actual hash and preserve original01 hash plus original stage1_sha256. All other final scripts retain their independently required actual U1 bindings; this patch does not qualify or alter them.",
        "governed_transfer": "When Root releases final transport, only the fully-bound final09 may enter the existing13-file final-stage set through original sync_state.py deploy tests/copy/selfcheck/rollback and original per-file-ID join. No transfer manifest, router file, acceptance document or source protocol was edited here.",
        "cleanup": "No rollback execution authorized. Original09 remains evidence. Final09 still requires all original IDs/stopped checks/fields; final10 whole-component reference checks and original six-parent ownership stay unchanged."
    }
}
write_exact("CANDIDATE.json", json_bytes(candidate))
print(json.dumps({"outputs": proof["outputs"], "PROOF_sha256": sha(json_bytes(proof)), "CANDIDATE_sha256": sha(json_bytes(candidate))}, sort_keys=True))
