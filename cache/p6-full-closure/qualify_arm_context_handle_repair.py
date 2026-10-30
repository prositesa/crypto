from pathlib import Path
import hashlib
import json
import subprocess
import sys
import zipfile

root = Path("C:/Users/NSDAA/CRYPTO")
base = root / ".cache/p6-full-closure/image-context-v1"
frozen = root / ".cache/p6-full-closure/dependency-integration-20261030/native-first"
manifest = json.loads((frozen / "manifest.json").read_text(encoding="utf-8"))
report = base / "actual-arm-context-handle-repair"
report.mkdir()
source = report / "clean-source"
source.mkdir()
with zipfile.ZipFile(frozen / "frozen.zip") as archive:
    actual_names = {name for name in archive.namelist() if not name.endswith("/")}
    assert actual_names == set(manifest["files"])
    archive.extractall(source)
assert {p.relative_to(source).as_posix() for p in source.rglob("*") if p.is_file()} == set(manifest["files"])
wheelroot = root / ".cache/p6-full-closure/offline-wheels/aarch64"
wheelhouse = wheelroot / "wheels"
wheel_report = json.loads((wheelroot / "result.json").read_text(encoding="utf-8"))
def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
def verify():
    errors = [p for p,digest in manifest["files"].items() if sha(source/p) != digest]
    if sha(frozen/"frozen.zip") != manifest["archive_sha256"]:
        errors.append("ZIP")
    expected = {row["name"]:row["sha256"] for row in wheel_report["inventory"]}
    if {p.name for p in wheelhouse.iterdir()} != set(expected):
        errors.append("WHEELSET")
    errors += ["WHEEL:"+p for p,digest in expected.items() if sha(wheelhouse/p) != digest]
    return errors
before = verify()
assert not before, before
inventory = report / "input-inventory.json"
inventory.write_text(json.dumps({k:manifest[k] for k in ("head","files","archive_sha256")},sort_keys=True,separators=(",",":"))+"\n",encoding="utf-8",newline="\n")
result = {"source_head":manifest["head"],"archive_sha256":manifest["archive_sha256"],"file_count":manifest["file_count"],"scope":"Actual locked ARM wheel DATA, native Windows context preparation only; no wheel execution/imagebuild/install/router/target acceptance", "before":before,"runs":[],"qualified":False}
try:
    for label in ("context-a","context-b"):
        argv = [sys.executable,"-I","-B",str(source/"scripts/deploy/build_image_context.py"),"--source",str(source),"--inventory",str(inventory),"--wheelhouse",str(wheelhouse),"--output",str(report/label),"--platform","manylinux_2_41_aarch64"]
        done = subprocess.run(argv,cwd=report,text=True,encoding="utf-8",capture_output=True,check=False)
        result["runs"].append({"argv":argv,"exit":done.returncode,"stdout":done.stdout,"stderr":done.stderr})
        if done.returncode:
            raise RuntimeError("context preparation refused")
    def files(folder):
        return {p.relative_to(folder).as_posix():sha(p) for p in folder.rglob("*") if p.is_file()}
    first, second = files(report/"context-a"), files(report/"context-b")
    assert first == second and len(first) == 21
    document = json.loads((report/"context-a/context-manifest.json").read_text(encoding="ascii"))
    assert document["target"] == {"python":"cp314","platform":"manylinux_2_41_aarch64"}
    assert document["source"]["head"] == manifest["head"]
    assert document["source"]["files"] == manifest["file_count"]
    assert {name:value["sha256"] for name,value in document["files"].items()} == {name:digest for name,digest in first.items() if name != "context-manifest.json"}
    docker = (report/"context-a/Dockerfile").read_text(encoding="utf-8")
    assert "COPY --chmod=0444 safe-box-wheels/*.whl /opt/wheels/safebox/" in docker
    assert "COPY --chmod=0444 safe-box-wheels/safebox.lock" not in docker
    result.update(files_sha256=first,output_count=len(first),reproducible=True,context_manifest=document,after=verify())
    assert not result["after"]
    result["qualified"] = True
except BaseException as error:
    result.update(error_type=type(error).__name__,error=str(error),after=verify())
finally:
    (report/"result.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8",newline="\n")
print(json.dumps({k:v for k,v in result.items() if k not in ("context_manifest","files_sha256","runs")}))
raise SystemExit(0 if result["qualified"] else 1)
