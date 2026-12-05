"""Pure text successor for the reviewed early-audit expectation; no child processes."""

import difflib
import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parent
SOURCE = ROOT.parent / "p13-transport-observer-lateattach-candidate-20261203"
TARGET = ROOT.parent / "p13-transport-observer-lateattach-v2-20261203"
AUTHOR = ROOT.parent / "p13-resume-20261202"
TEST = "tests/contract/transport/test_attempt_observation.py"
manifest_raw = (SOURCE / "manifest.json").read_bytes()
assert hashlib.sha256(manifest_raw).hexdigest() == "8ffedad782ef577fd4b379d35b1bf0f0753781e72061e33fcd359a10423c7a3b"
previous = json.loads(manifest_raw)
assert previous["patch_sha256"] == "d945d957ac633cd2e9cfd06ad13dd6b0805acee535240b13114d0b3fb28f9337"
records = []
patches = []
for item in previous["files"]:
    name = item["path"]
    raw = (SOURCE / "afterimages" / name).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == item["after_sha256"], name
    content = raw.decode("utf-8")
    if name == TEST:
        before = "                        assert not spy.complete\n                        assert spy.audit_requests(WRITE_TABLE).for_origin(SHADOW).non_allowlisted is None\n                        operation = capture.operation(\n"
        after = "                        assert not spy.complete\n                        with pytest.raises(IncompleteTraceError):\n                            spy.audit_requests(WRITE_TABLE)\n                        operation = capture.operation(\n"
        assert content.count(before) == 1
        content = content.replace(before, after, 1)
    compile(content, name, "exec")
    raw = content.encode("utf-8")
    if item["before_git_blob"] is None:
        assert not (AUTHOR / name).exists()
        original = ""
    else:
        original_raw = (AUTHOR / name).read_bytes()
        assert hashlib.sha256(original_raw).hexdigest() == item["before_sha256"], name
        original = original_raw.decode("utf-8")
    target = TARGET / "afterimages" / name
    assert target.resolve().is_relative_to(TARGET)
    if target.exists():
        assert target.read_bytes() == raw, name
    else:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(raw)
    records.append({**item, "after_sha256": hashlib.sha256(raw).hexdigest(), "after_git_blob": hashlib.sha1(b"blob " + str(len(raw)).encode("ascii") + b"\0" + raw).hexdigest()})
    patches.extend(difflib.unified_diff(original.splitlines(keepends=True), content.splitlines(keepends=True), fromfile="a/" + name if item["before_git_blob"] else "/dev/null", tofile="b/" + name))
patch_raw = "".join(patches).encode("utf-8")
(TARGET / "native-observer.patch").write_bytes(patch_raw)
manifest = {**previous, "predecessor_manifest_sha256": hashlib.sha256(manifest_raw).hexdigest(), "predecessor_patch_sha256": previous["patch_sha256"], "patch_sha256": hashlib.sha256(patch_raw).hexdigest(), "files": records, "source_review": "Same integrated reviewer found early audit correctly refuses absent role coverage; test expectation corrected only. Review terminal pending.", "test_repair": "Before any scoped operation, incomplete legacy audit raises IncompleteTraceError. After the actual Shadow operation registers role coverage, its verdict remains UNKNOWN before and after old egress retires."}
(TARGET / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"target": str(TARGET), "patch_sha256": manifest["patch_sha256"], "manifest_sha256": hashlib.sha256((TARGET / "manifest.json").read_bytes()).hexdigest(), "compile": "PASS", "files": records, "tests": "UNRUN"}, indent=2))
