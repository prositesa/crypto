"""Prepare unchanged strict driver against the same existing official amd64 image."""
from pathlib import Path
import hashlib
import importlib.util
import json
import subprocess
import sys

sys.dont_write_bytecode = True
ROOT=Path(r"C:/Users/NSDAA/CRYPTO")
HERE=Path(__file__).resolve().parent
ARCHIVE=ROOT/".cache/continuation-20261024/linux-archives/P5-E0-EXACTPAIR"
SOURCE=ARCHIVE/"source"
GATE=SOURCE/"scripts/linux_gate.py"
spec=importlib.util.spec_from_file_location("e0_sealed_gate_prepare",GATE)
module=importlib.util.module_from_spec(spec)
sys.modules[spec.name]=module
spec.loader.exec_module(module)
tag,key=module.runner_tag("amd64")
inspect=subprocess.run(["docker","image","inspect",tag],capture_output=True,text=True,encoding="utf-8",timeout=30,check=False)
assert inspect.returncode==0,inspect.stderr
images=json.loads(inspect.stdout)
assert len(images)==1 and images[0]["Os"]=="linux" and images[0]["Architecture"]=="amd64"
image_id=images[0]["Id"]
with (HERE/"image-inspect.json").open("xb") as stream:
    stream.write((json.dumps({"tag":tag,"key":key,"image":images[0]},indent=2,sort_keys=True)+"\n").encode("ascii"))
driver=ROOT/".cache/continuation-20261024/h4-execution/harness-v2-scratch-only/host.py"
archive_files=list(ARCHIVE.glob("*.zip"))
assert len(archive_files)==1
argv=[sys.executable,"-I",str(driver),"prepare","--source",str(SOURCE),"--manifest",str(ARCHIVE/"manifest.json"),"--archive",str(archive_files[0]),"--catalogue",str(HERE/"catalogue.json"),"--bundle-dir",str(HERE/"bundle"),"--image-id",image_id,"--purpose","h4"]
with (HERE/"prepare-command.json").open("xb") as stream:
    stream.write((json.dumps({"argv":argv,"driver_sha256":hashlib.sha256(driver.read_bytes()).hexdigest(),"E0_original_obligations":5,"H4_own_credit":0},indent=2,sort_keys=True)+"\n").encode("ascii"))
with (HERE/"prepare.log").open("xb") as stream:
    done=subprocess.run(argv,cwd=ROOT,stdout=stream,stderr=subprocess.STDOUT,check=False)
print((HERE/"prepare.log").read_text(encoding="utf-8"))
raise SystemExit(done.returncode)
