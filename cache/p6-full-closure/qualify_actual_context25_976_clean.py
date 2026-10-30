from pathlib import Path
import hashlib
import json
import subprocess
import sys
import zipfile

root=Path("C:/Users/NSDAA/CRYPTO")
base=root/".cache/p6-full-closure"
frozen=base/"account-custody-v1/production-core-tests/fixture-sync-repair/native-976"
manifest=json.loads((frozen/"manifest.json").read_text(encoding="utf-8"))
assert manifest["head"]=="976a3479011285dbffa1e935f53a3074105c38bd"
report=base/"account-custody-v1/image-context-v2/actual-25-976-clean"
report.mkdir()
source=report/"input"
source.mkdir()
with zipfile.ZipFile(frozen/"frozen.zip") as archive:
    assert archive.comment.decode("ascii")==manifest["head"]
    assert {i.filename for i in archive.infolist() if not i.is_dir()}==set(manifest["files"])
    archive.extractall(source)
assert {p.relative_to(source).as_posix() for p in source.rglob("*") if p.is_file()}==set(manifest["files"])
wheelroot=base/"offline-wheels/aarch64"
wheelhouse=wheelroot/"wheels"
wheels=json.loads((wheelroot/"result.json").read_text(encoding="utf-8"))
def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
def identity():
    assert {p.relative_to(source).as_posix() for p in source.rglob("*") if p.is_file()}==set(manifest["files"])
    assert sha(frozen/"frozen.zip")==manifest["archive_sha256"]
    for name,pin in manifest["files"].items():
        assert sha(source/name)==pin,name
    expected={row["name"]:row["sha256"] for row in wheels["inventory"]}
    assert len(expected)==4 and {p.name for p in wheelhouse.iterdir()}==set(expected)
    for name,pin in expected.items():
        assert sha(wheelhouse/name)==pin,name
identity()
inventory=report/"input-inventory.json"
inventory.write_text(json.dumps({k:manifest[k] for k in ("head","files","archive_sha256")},sort_keys=True,separators=(",",":"))+"\n",encoding="utf-8",newline="\n")
result={"state":"RUNNING","qualified":False,"source":manifest["head"],"zip":manifest["archive_sha256"],"source_count":manifest["file_count"],
        "scope":"Firstactual25closedcontextDATA with4existinghashlockedARMwheels; nativeWindows build-context only, noARMexecution/imagebuild/install/router/wholephase.",
        "previous_failure":"actual-25-976/result.json remains RED: native run left ignored cache log files under reused frozen source; strict inventory correctlyrefused, no source/bounds changes", "runs":[]}
try:
    for label in ("context-a","context-b"):
        command=[sys.executable,"-I","-B",str(source/"scripts/deploy/build_image_context.py"),"--source",str(source),"--inventory",str(inventory),
                 "--wheelhouse",str(wheelhouse),"--output",str(report/label),"--platform","manylinux_2_41_aarch64"]
        done=subprocess.run(command,cwd=report,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        result["runs"].append({"argv":command,"exit":done.returncode,"stdout":done.stdout.decode("utf-8","replace"),"stderr":done.stderr.decode("utf-8","replace")})
        assert done.returncode==0,label
    def files(folder):
        return {p.relative_to(folder).as_posix():sha(p) for p in folder.rglob("*") if p.is_file()}
    a,b=files(report/"context-a"),files(report/"context-b")
    assert a==b and len(a)==25
    document=json.loads((report/"context-a/context-manifest.json").read_text(encoding="utf-8"))
    assert document["target"]=={"python":"cp314","platform":"manylinux_2_41_aarch64"}
    assert document["source"]["head"]==manifest["head"] and document["source"]["files"]==manifest["file_count"]
    assert {name:row["sha256"] for name,row in document["files"].items()}=={name:pin for name,pin in a.items() if name!="context-manifest.json"}
    docker=(report/"context-a/Dockerfile").read_text(encoding="utf-8")
    assert "COPY --chown=0:0 --chmod=0555 brain_account_homes.py brain_clock_probe.py /usr/local/lib/trader-vps/" in docker
    assert a["brain_account_homes.py"]=="55fcccbc4c4ee6122328d29d0d5586543663525d89654feab32946c8599e9c08"
    assert a["brain_clock_probe.py"]=="91416e3f40ec71daf9faeb84fa2408c7b8a6026a0452a8e0770a1229373c2428"
    assert a["brain_startup_coordinator.py"]=="2449c4a20aadbaf06b96606118129074c56cf5d073bd9a912e390a8330b77111"
    identity()
    result.update(state="QUALIFIED_CONTEXT_DATA_ONLY",qualified=True,output_count=25,reproducible2=True,files_sha256=a,context_manifest=document,
                  source_zip_wheels_before_after_held=True,home_probe_install_modes="root0:0/0555; coordinator0644, DockerDATA only, no actualinstalledmode claim")
except BaseException as error:
    result.update(state="RED_OR_UNQUALIFIED_CONTEXT_DATA",error_type=type(error).__name__,error=str(error))
    raise
finally:
    (report/"result.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8",newline="\n")
print(json.dumps({k:v for k,v in result.items() if k not in ("runs","files_sha256","context_manifest")}),flush=True)
