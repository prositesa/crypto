"""Compile/copy exact reviewed-input controls and assemble cache patch; no child or imports."""

import difflib
import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parent
AUTHOR = ROOT.parent / "p13-resume-20261202"
source_manifest_raw = (ROOT / "source-manifest.json").read_bytes()
assert hashlib.sha256(source_manifest_raw).hexdigest() == "d1f7a64e222d1a06dda105a25fbbc383baefb974ef257f8f0c45e388979398cd"
manifest = json.loads(source_manifest_raw)
controls = {
    "tests/unit/service/test_phase13_native_parent_full_path.py": ("positive_native.py", "8e017043171833c2932e58116354055ee1acb4624ed585a12b41037c37201331"),
    "tests/unit/service/test_phase13_native_parent_lifetimes.py": ("lifetime_controls.py", "91aa549c012e0042a76a6b42eab47ec65f805f4bca5253af0cafa5c933ef3bb5"),
}
records = list(manifest["files"])
for name, (input_name, expected) in controls.items():
    assert not (AUTHOR / name).exists(), name
    raw = (ROOT / "control-inputs" / input_name).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == expected, name
    compile(raw.decode("utf-8"), name, "exec")
    target = ROOT / "afterimages" / name
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        assert target.read_bytes() == raw, name
    else:
        target.write_bytes(raw)
    records.append({"path": name, "before_git_blob": None, "before_sha256": None, "after_git_blob": hashlib.sha1(b"blob " + str(len(raw)).encode("ascii") + b"\0" + raw).hexdigest(), "after_sha256": expected})
patches = []
for item in records:
    name = item["path"]
    raw = (ROOT / "afterimages" / name).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == item["after_sha256"], name
    content = raw.decode("utf-8")
    compile(content, name, "exec")
    if item["before_git_blob"] is None:
        original = ""
    else:
        old_raw = (AUTHOR / name).read_bytes()
        assert hashlib.sha256(old_raw).hexdigest() == item["before_sha256"], name
        original = old_raw.decode("utf-8")
    patches.extend(difflib.unified_diff(original.splitlines(keepends=True), content.splitlines(keepends=True), fromfile="a/" + name if item["before_git_blob"] else "/dev/null", tofile="b/" + name))
patch_raw = "".join(patches).encode("utf-8")
(ROOT / "native-parent-with-controls.patch").write_bytes(patch_raw)
combined = {**manifest, "files": records, "source_manifest_sha256": hashlib.sha256(source_manifest_raw).hexdigest(), "source_patch_sha256": manifest["patch_sha256"], "patch_sha256": hashlib.sha256(patch_raw).hexdigest(), "compile": "PASS4", "controls": "One original default bootstrap/IOC/FULL/same-file reopen plus nine lifetime/context cases. Existing exact component cancellation and two late-attach controls remain required unaffected reuse; no extra campaign here.", "clock_contract": "Positive control uses the actual rig.clock is store.clock; the delegated original runtime receives that same clock. One original absolute caller H is passed to parent/prepare/submit/terminal. Original runtime and helper wait policies remain unchanged.", "static_failure_receipt": "source-static-error.json; initial bounded child timeout is tool INFRA and format was not proven at cancellation; Root later exact-shape read found zero matching children, not formatting success", "first_blockers": ["All runtime controls are UNRUN; no positive/phase acceptance is inferred from source", "Root must run the established direct CLI checks on these four frozen paths", "Same integrated independent review is pending actual source/control composition"], "frozen": True}
(ROOT / "manifest.json").write_text(json.dumps(combined, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"target": str(ROOT), "patch_sha256": combined["patch_sha256"], "manifest_sha256": hashlib.sha256((ROOT / "manifest.json").read_bytes()).hexdigest(), "compile": "PASS4", "files": records, "controls": "1 positive + 9 cases; runtime UNRUN"}, indent=2))
