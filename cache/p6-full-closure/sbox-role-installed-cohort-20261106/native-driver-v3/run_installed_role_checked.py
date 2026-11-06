"""Closed installed-SafeBox native x86 component proposal. Root review BEFORE use."""
from pathlib import Path
import ast
import hashlib
import importlib.util
import json
import os
import stat
import subprocess
import sys
import time
import zipfile

ROOT=Path("C:/Users/NSDAA/CRYPTO")
HERE=ROOT/".cache/p6-full-closure/sbox-role-installed-cohort-20261106/native-driver-v3"
ARCHIVE=ROOT/".cache/continuation-20261024/linux-archives/P6-SBOX-ROLE-FIXTURE-34F648-20261106"
PACKET=ROOT/".cache/p6-full-closure/sbox-role-installed-cohort-20261106/packet-34f648-reused-v1"
HEAD="34f648edbed67523d403e46158f78e0b23d73297"
ZIP="dce554195dce385e4d567e881862026e93b76de1388c18e68761d5d4105e9b0d"
MANIFEST="27561733f8945292b62b5cc9227f3d3112a75d3cc9380b35c660e45c6c3eeb7c"
PACKET_PIN="0c6ecab5c193b79316ede78f1929c754543b76c0b9051aa9d497083b40292d63"
INNER_PIN="92afd6332736de9463df466f257882de39885150afe3d350b4b4464040f6771e"
IMAGE="trader-linux-test:c4c2f8cdce5c"
IMAGE_ID="sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba"
LABEL="P6-SBOX-INSTALLED-34F648-X86-COMPONENT-V3"
CONTROLS=["fixed-destinations-absent","actual-source-copy-layer","actual-native4-locked-run-layer","native-four-imported","installed-safebox-import","original-root-sbox-role","endpoint-retired"]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def docker(*args):
    return subprocess.check_output(["docker",*args],encoding="utf-8").strip()


def main():
    assert sys.argv[1:]==[], "no command/path/FD/target inputs"
    assert sha(ARCHIVE/"manifest.json")==MANIFEST
    manifest=json.loads((ARCHIVE/"manifest.json").read_text(encoding="utf-8"))
    assert set(manifest)=={"head","files","archive_sha256"}
    assert manifest["head"]==HEAD and manifest["archive_sha256"]==ZIP
    assert len(manifest["files"])==2354
    assert sha(PACKET/"ARTIFACT_PACKET.json")==PACKET_PIN
    packet=json.loads((PACKET/"ARTIFACT_PACKET.json").read_text(encoding="utf-8"))
    assert packet["head"]==HEAD and packet["source_zip_sha256"]==ZIP
    assert packet["source_inventory_sha256"]==MANIFEST
    assert packet["image_or_role_accepted"] is False and packet["product_target_changed"] is False
    assert len(packet["files"])==7
    assert sha(HERE/"installed_role_inner.py")==INNER_PIN
    code=(HERE/"installed_role_inner.py").read_text(encoding="utf-8")
    ast.parse(code)
    source=ARCHIVE/"source"
    # Actual canonical Git, not metadata invented for this prototype.
    entries=subprocess.check_output(["git","ls-tree","-rz",HEAD],cwd=ROOT).split(b"\0")
    blobs={}
    for entry in entries:
        if not entry: continue
        fields,name=entry.split(b"\t",1)
        mode,kind,oid=fields.decode("ascii").split()
        assert kind=="blob" and mode in {"100644","100755"}
        blobs[name.decode("utf-8")]=oid
    assert set(blobs)==set(manifest["files"])
    with zipfile.ZipFile(ARCHIVE/"source.zip") as bundle:
        assert bundle.comment.decode("ascii")==HEAD
        assert {entry.filename for entry in bundle.infolist() if not entry.is_dir()}==set(blobs)
        for name,oid in blobs.items():
            data=bundle.read(name)
            assert hashlib.sha1(b"blob "+str(len(data)).encode()+b"\0"+data).hexdigest()==oid
            assert hashlib.sha256(data).hexdigest()==manifest["files"][name]

    def identities():
        bad=[]
        for name,pin in manifest["files"].items():
            path=source/name
            if not path.is_file() or path.is_symlink() or not stat.S_ISREG(path.lstat().st_mode) or sha(path)!=pin:
                bad.append(name)
        for name,row in packet["files"].items():
            path=PACKET/name
            if not path.is_file() or path.is_symlink() or path.stat().st_size!=row["size"] or sha(path)!=row["sha256"]:
                bad.append("PACKET:"+name)
        for path,pin in ((ARCHIVE/"source.zip",ZIP),(ARCHIVE/"manifest.json",MANIFEST),(PACKET/"ARTIFACT_PACKET.json",PACKET_PIN),(HERE/"installed_role_inner.py",INNER_PIN)):
            if sha(path)!=pin: bad.append(str(path))
        return bad

    before=identities(); assert not before,before
    assert docker("image","inspect",IMAGE,"--format","{{.Id}}") == IMAGE_ID
    own_filter="label=trader.linux-gate.label="+LABEL
    assert not docker("ps","-aq","--filter",own_filter), "never duplicate owned job"
    # Literal existing native manual dispatch; no imports of tests for preflight.
    tree=ast.parse((source/"tests/unit/deploy/test_safebox_role.py").read_text(encoding="utf-8"))
    assert any(isinstance(n,ast.FunctionDef) and n.name=="_root_sbox_role" for n in tree.body)
    assert any(isinstance(n,ast.Constant) and n.value=="--root-sbox-role" for n in ast.walk(tree))
    for node in ast.walk(tree):
        if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute) and node.func.attr=="parametrize":
            names=ast.literal_eval(node.args[0]); names=names.split(",") if isinstance(names,str) else names
            assert "request" not in [n.strip() for n in names]
    out=HERE/LABEL; out.mkdir(); retained=out/"retained";retained.mkdir()
    sys.dont_write_bytecode=True
    spec=importlib.util.spec_from_file_location("installed_role_original_gate",source/"scripts/linux_gate.py")
    assert spec and spec.loader
    gate=importlib.util.module_from_spec(spec);sys.modules[spec.name]=gate;spec.loader.exec_module(gate)
    command=(gate.VENV_PYTHON,"-I","-B","-c",code)
    container=gate.ContainerSpec(image=IMAGE,command=gate.inner_command("run",rest=command),user="0:0",
        mounts=(gate.source_mount(source),gate.Mount(target=gate.SCRATCH),
                gate.Mount(target="/cohort-artifacts",source=str(PACKET),kind="bind",readonly=True),
                gate.Mount(target="/evidence",source=str(retained),kind="bind")),
        labels=((gate.LABEL_KEY,"1"),(gate.LABEL_KEY+".label",LABEL),(gate.LABEL_KEY+".step","root-installed-sbox")))
    result={"state":"RUNNING_COMPONENT_ONLY","head":HEAD,"source_files":2354,"source_zip_sha256":ZIP,
            "artifact_packet_sha256":PACKET_PIN,"before":before,"image_before":IMAGE_ID,
            "runner_sha256":sha(Path(__file__)),"inner_sha256":INNER_PIN,
            "no_product_target_override":True,"image_or_role_accepted":False,"arm_accepted":False}
    result_path=out/"result.json";result_path.write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8")
    print(json.dumps({"state":result["state"],"label":LABEL}),flush=True)
    completed=None; failure=None;start=time.perf_counter()
    try:
        completed=gate.run_container(container,out/"raw.log",180)
    except BaseException as error:
        failure=type(error).__name__
    finally:
        after=identities()
        image_after=docker("image","inspect",IMAGE,"--format","{{.Id}}")
        containers_after=docker("ps","-aq","--filter",own_filter)
    text=(out/"raw.log").read_text(encoding="utf-8") if (out/"raw.log").exists() else ""
    reports=[]
    for line in text.splitlines():
        if line.startswith("{"):
            try: value=json.loads(line)
            except ValueError: continue
            if isinstance(value,dict) and value.get("status") in {"ROOT_SBOX_BOOTSTRAP_ONLY_PASS","INSTALLED_SBOX_COHORT_COMPONENT_ONLY_PASS"}:
                reports.append(value)
    native=completed.result or {} if completed is not None else {}
    qualified=(completed is not None and type(completed.exit_code) is int and completed.exit_code==0 and not completed.timed_out
        and failure is None and not before and not after and image_after==IMAGE_ID and not containers_after
        and set(native)=={"started_utc","machine","python","max_rss_kib","steps"}
        and native["machine"]=="x86_64" and native["python"]=="3.14.8"
        and set(native["steps"])=={"snapshot","install","run"}
        and all(type(step.get("exit")) is int and step["exit"]==0 for step in native["steps"].values())
        and native["steps"]["snapshot"].get("files")==2354
        and native["steps"]["snapshot"].get("skipped")==0
        and len(reports)==2
        and reports[0].get("slot_or_initialization_accepted") is False
        and all(reports[1].get(field) is False for field in (
            "slot_or_initialization_accepted","image_or_release_accepted","arm_target_accepted"))
        and reports==[{"status":"ROOT_SBOX_BOOTSTRAP_ONLY_PASS","slot_or_initialization_accepted":False},
                      {"status":"INSTALLED_SBOX_COHORT_COMPONENT_ONLY_PASS","controls":CONTROLS,
                       "source_head":HEAD,"slot_or_initialization_accepted":False,
                       "image_or_release_accepted":False,"arm_target_accepted":False}])
    result.update(state="QUALIFIED_INSTALLED_X86_COMPONENT_ONLY" if qualified else "RED_OR_UNQUALIFIED",
        exit=completed.exit_code if completed is not None else None,
        timed_out=completed.timed_out if completed is not None else None,
        exception_class=failure,seconds=time.perf_counter()-start,after=after,image_after=image_after,
        owned_containers_after=containers_after,native=native,reports=reports,qualified=qualified,
        raw_sha256=sha(out/"raw.log") if (out/"raw.log").exists() else None,
        retained={path.name:sha(path) for path in retained.iterdir() if path.is_file()})
    result_path.write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(result),flush=True)
    return 0 if qualified else 1


if __name__=="__main__":
    raise SystemExit(main())
