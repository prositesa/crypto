from pathlib import Path
import sys,json,hashlib,platform
sys.path.insert(0,"/src")
from scripts.deploy import build_bundle as b
from deploy.router import release_manifest as rm
s=b.snapshot_from_directory(Path("/src"),Path("/evidence/inventory.json"),dirty=False)
p=b.offline_project_wheel(s,rm.Target("cp314","manylinux_2_41_aarch64"),Path("/scratch/wheel"),1760000000)
print(json.dumps({"wheel":p.name,"sha256":hashlib.sha256(p.read_bytes()).hexdigest(),"bytes":p.stat().st_size,"machine":platform.machine()}),flush=True)
