from pathlib import Path
import hashlib,importlib.util,json,os,subprocess,sys
sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent
def sha(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def read(path): return json.loads(Path(path).read_text(encoding="utf-8"))
def write(path,value): Path(path).write_text(json.dumps(value,indent=2)+"\n",encoding="utf-8",newline="\n")
CONTROL=read(HERE/"controls.json")
SOURCE=Path(CONTROL["source_directory"])
def source_held():
 archive=SOURCE.parent
 assert sha(archive/"manifest.json")==CONTROL["manifest_sha256"],"MANIFEST_IDENTITY_CHANGED"
 assert sha(archive/"source.zip")==CONTROL["archive_sha256"],"ZIP_IDENTITY_CHANGED"
 manifest=read(archive/"manifest.json")
 assert manifest["head"]==CONTROL["source"] and len(manifest["files"])==CONTROL["files"]
 assert all((SOURCE/name).is_file() and sha(SOURCE/name)==digest for name,digest in manifest["files"].items()),"SOURCE_BYTES_CHANGED"
 observed=set()
 for parent,dirs,files in os.walk(SOURCE):
  dirs[:]=[name for name in dirs if name not in CONTROL["pruned_directories"]]
  observed.update((Path(parent)/name).relative_to(SOURCE).as_posix()for name in files)
 assert observed==set(manifest["files"]),"SOURCE_INVENTORY_CHANGED"
 for path,digest in CONTROL["effective_inputs"].items():
  assert sha(path)==digest,"EFFECTIVE_INPUT_CHANGED:"+path
 return manifest
def check_bundle():
 bundle=read(HERE/"bundle.json")
 assert all(sha(HERE/name)==digest for name,digest in bundle["files"].items()),"PREPARED_BUNDLE_CHANGED"
 return bundle
def inspect_image(arch):
 expected=CONTROL["images"][arch]
 done=subprocess.run(["docker","image","inspect",expected["tag"],"--format","{{json .}}"],check=True,text=True,encoding="utf-8",capture_output=True)
 actual=json.loads(done.stdout)
 assert actual["Id"]==expected["id"] and actual["Architecture"]==arch and actual["Os"]=="linux","IMAGE_IDENTITY_CHANGED"
 return actual["Id"]
def load_gate():
 path=SOURCE/"scripts/linux_gate.py"
 assert sha(path)==CONTROL["judge_sha256"]
 spec=importlib.util.spec_from_file_location("si4_frozen_official_judge",path)
 assert spec and spec.loader
 gate=importlib.util.module_from_spec(spec)
 sys.modules[spec.name]=gate
 spec.loader.exec_module(gate)
 assert gate.ROOT==SOURCE and gate.PASSED_FLOOR==15800 and not gate.ALLOWED_NONWINDOWS_SKIPS
 assert tuple(gate.ARM64_SPOT_TESTS)==tuple(CONTROL["arm64_tests"])
 return gate
def tools_result(gate):
 tools=CONTROL["retained_tools"]
 assert tools["qualified"] is True and tools["source"]==CONTROL["source"]
 for name in ("outer_result","raw_log","summary","qualification"):
  assert sha(tools[name]["path"])==tools[name]["sha256"],"TOOLS_EVIDENCE_CHANGED:"+name
 outer=read(tools["outer_result"]["path"])
 job=next(item for item in outer["jobs"]if item["job"]=="tools")
 assert outer["source"]==CONTROL["source"] and outer["archive_sha256"]==CONTROL["archive_sha256"]
 assert job["exit"]==0 and job["strict_qualified"] and job["source_unchanged"] and job["image_unchanged"]
 assert outer["image_before"]==CONTROL["images"]["amd64"]["id"]==job["image_after"]
 raw=gate.find_result(Path(tools["raw_log"]["path"]).read_text(encoding="utf-8"))
 summary=read(tools["summary"]["path"])
 assert job["summary"]==summary and all(summary.get(k)==v for k,v in raw.items())
 assert set(raw["steps"])=={"snapshot","install",*gate.TOOL_STEPS}
 assert all(step["exit"]==0 for step in raw["steps"].values())
 assert raw["python"]=="3.14.8" and raw["machine"]=="x86_64"
 assert raw["steps"]["snapshot"]["files"]==CONTROL["files"] and raw["steps"]["snapshot"]["skipped"]==0
 assert not gate.single_findings(raw["steps"])
 return raw
def release(kind):
 check_bundle()
 path=HERE/"root-native-release.json"
 assert path.is_file(),"ROOT_NATIVE_RELEASE_PENDING"
 data=read(path)
 assert data["authority"]=="ROOT" and data["source"]==CONTROL["source"]
 assert data["bundle_sha256"]==sha(HERE/"bundle.json") and kind in data["allowed_runs"]
 assert CONTROL["closure_omissions"]==[] and CONTROL["retained_tools"]["qualified"] is True
 return data
def result_identity(result,arch):
 assert result.get("python")=="3.14.8" and result.get("machine")=={"amd64":"x86_64","arm64":"aarch64"}[arch]
 snapshot=result.get("steps",{}).get("snapshot",{})
 assert snapshot.get("exit")==0 and snapshot.get("files")==CONTROL["files"] and snapshot.get("skipped")==0
