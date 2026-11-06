import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path("C:/Users/NSDAA/CRYPTO")
WORK = ROOT / ".claude/worktrees/p6-image-input-identity"
FROZEN = ROOT / ".cache/continuation-20261024/linux-archives/P6-IMAGE-V2-9B432-20261106"
OUT = ROOT / ".cache/p6-full-closure/image-input-identity-20261106/v2-context-first"
HEAD = "9b4325a6747f5cbc7864d879230ec82f219fc55d"
sys.path.insert(0, str(WORK))
from scripts import container_checks as checks
from scripts.deploy import build_image_context as producer
from deploy.router import release_manifest as rm

def sha(data):
    return hashlib.sha256(data).hexdigest()
manifest = json.loads((FROZEN / "manifest.json").read_text(encoding="utf-8"))
assert manifest["head"] == HEAD
def verify_source():
    assert subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=WORK, encoding="utf-8").strip() == HEAD
    assert not subprocess.check_output(["git", "status", "--porcelain"], cwd=WORK, encoding="utf-8").strip()
    assert sha((FROZEN / "source.zip").read_bytes()) == manifest["archive_sha256"]
    for name, pin in manifest["files"].items():
        assert sha((WORK / name).read_bytes()) == sha((FROZEN / "source" / name).read_bytes()) == pin
verify_source()
OUT.mkdir(exist_ok=False)
artifacts = OUT / "artifacts"
artifacts.mkdir()
shutil.copyfile(FROZEN / "manifest.json", artifacts / "source-inventory.json")
shutil.copyfile(FROZEN / "source.zip", artifacts / "source.zip")
captured = checks.frozen_context_source(artifacts / "source-inventory.json", artifacts / "source.zip")
wheelhouse = ROOT / ".cache/p6-full-closure/image-context-v1/actual-arm-context-7b556-metadata32/safe-box-wheels"
wheels = {path.name: checks._context_input(path, rm.MAX_MEMBER) for path in wheelhouse.glob("*.whl")}
assert len(wheels) == 4
wheel_pins = {name: sha(data) for name, data in wheels.items()}
files = producer.context_files(captured.files, wheels, rm.Target("cp314", producer.PRODUCT_PLATFORM), source_head=captured.head)
context = artifacts / "context"
context.mkdir()
for name, data in files.items():
    path = context / name
    path.parent.mkdir(exist_ok=True)
    path.write_bytes(data)
def ref(path):
    return {"path": path.relative_to(OUT).as_posix(), "sha256": sha(path.read_bytes())}
value = {
    "v": 2, "image_id": "sha256:" + "3" * 64,
    "files": {name: sha(captured.files[name]) for name in checks.SOURCE_FILES},
    "artifacts": [],
    "context": {
        "manifest": ref(context / producer.MANIFEST),
        "source_inventory": ref(artifacts / "source-inventory.json"),
        "source_archive": ref(artifacts / "source.zip"),
    },
}
path = OUT / "inputs.json"
path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")
before = path.read_bytes()
inputs = checks.qualified_manifest(path, value["image_id"])
assert inputs.context.files == files and len(inputs.context.baked) == 27 and len(files) == 28
checks._report_context(inputs.context.body(), inputs.source_pins)
negatives = []
def refuse(name, expected):
    try:
        checks.qualified_manifest(path, value["image_id"])
    except checks.ControlError as error:
        code = str(error)
        assert code == expected, (name, code, expected)
        negatives.append({"case": name, "closed_refusal": code})
    else:
        raise AssertionError(name + " was accepted")
def reset():
    for name, data in files.items():
        (context / name).write_bytes(data)
    path.write_bytes(before)
def reseal_context_manifest():
    document = json.loads((context / producer.MANIFEST).read_text(encoding="utf-8"))
    for name, row in document["files"].items():
        data = (context / name).read_bytes()
        row.update(sha256=sha(data), size=len(data))
    (context / producer.MANIFEST).write_text(
        json.dumps(document, sort_keys=True, separators=(",", ":")) + "\n", encoding="utf-8")
    forged = json.loads(before)
    forged["context"]["manifest"] = ref(context / producer.MANIFEST)
    path.write_text(json.dumps(forged, indent=2) + "\n", encoding="utf-8")
bootstrap = "sbox-bootstrap/" + producer.WHEEL_NAME
(context / bootstrap).write_bytes(files[bootstrap] + b"public tamper")
reseal_context_manifest()
refuse("bootstrap_bytes_with_forged_matching_context_checksum", "CONTEXT_BYTES")
reset()
census = "sbox-bootstrap/source.json"
(context / census).write_bytes(b'{"approved":true}\n')
reseal_context_manifest()
refuse("bootstrap_source_census_with_forged_matching_context_checksum", "CONTEXT_BYTES")
reset()
first_wheel = sorted(wheels)[0]
wheel_path = context / "safe-box-wheels" / first_wheel
wheel_path.write_bytes(wheels[first_wheel] + b"public tamper")
reseal_context_manifest()
refuse("native_ARM_wheel_with_forged_matching_context_checksum", "CONTEXT_PROVENANCE_REFUSED")
reset()
extra = context / "unmeasured-public.txt"
extra.write_bytes(b"public extra")
refuse("unmeasured_context_file", "CONTEXT_BYTES")
extra.unlink()
reset()
alias = context / "safe-box-wheels" / "public-alias.whl"
alias.hardlink_to(wheel_path)
refuse("actual_hardlinked_wheel", "CONTEXT_TREE_REFUSED")
alias.unlink()
reset()
document = json.loads((context / producer.MANIFEST).read_text(encoding="utf-8"))
document["source"]["head"] = "0" * 40
(context / producer.MANIFEST).write_text(json.dumps(document) + "\n", encoding="utf-8")
forged = json.loads(before)
forged["context"]["manifest"] = ref(context / producer.MANIFEST)
path.write_text(json.dumps(forged, indent=2) + "\n", encoding="utf-8")
refuse("invented_context_source_head_with_matching_manifest_hash", "CONTEXT_BYTES")
reset()
verify_source()
assert checks.qualified_manifest(path, value["image_id"]) == inputs
assert {p.name: sha(checks._context_input(p, rm.MAX_MEMBER)) for p in wheelhouse.glob("*.whl")} == wheel_pins
report = {
    "status": "HOST_ACTUAL_CONTEXT_INPUT_VERIFICATION_ONLY_NOT_NATIVE_IMAGE",
    "source": HEAD, "source_archive_sha256": manifest["archive_sha256"],
    "source_files": len(captured.files), "context_files": len(files),
    "native_COPY_expected_files": len(inputs.context.baked),
    "retained_ARM_wheel_sha256": wheel_pins, "context_binding": inputs.context.body(),
    "negative_cases": negatives, "source_and_wheels_unchanged": True,
    "limits": "Uses actual four retained locked ARM wheels and actual captured source. The pure builder recomputed context and bootstrap bytes for this changed source header. No install, package download, image build, Root/native ARM run, deployment or phase approval.",
}
(OUT / "RESULT.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
print(json.dumps({key: report[key] for key in ("status", "source", "source_files", "context_files", "native_COPY_expected_files", "negative_cases")}), flush=True)
