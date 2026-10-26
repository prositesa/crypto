from pathlib import Path
import json,sys,hashlib,zipfile
sys.path.insert(0,"/src")
from scripts.deploy import build_bundle as b
from deploy.router import release_manifest as rm
snapshot=b.snapshot_from_directory(Path("/src"),Path("/evidence/inventory.json"),dirty=False)
try:
 p=b.offline_project_wheel(snapshot,rm.Target("cp314","manylinux_2_41_aarch64"),Path("/scratch/wheel"),1760000000)
 result={"build_qualified":True,"wheel":p.name,"sha256":hashlib.sha256(p.read_bytes()).hexdigest()}
except Exception as exc:
 result={"build_qualified":False,"error_type":type(exc).__name__,"error":str(exc)}
 files=list(Path("/scratch/wheel").glob("*.whl"))
 if len(files)==1:
  p=files[0]
  with zipfile.ZipFile(p) as z:
   actual={n for n in z.namelist() if not n.split('/')[0].endswith('.dist-info')}
  expected={n.removeprefix('src/') for n,_ in snapshot.files if n.startswith('src/') and (n.split('/')[1]=='trader' or n.split('/')[1].startswith('trader_'))}
  result.update(wheel=p.name,sha256=hashlib.sha256(p.read_bytes()).hexdigest(),missing_package_files=sorted(expected-actual),extra_package_files=sorted(actual-expected))
print(json.dumps(result,sort_keys=True),flush=True)
raise SystemExit(0 if result['build_qualified'] else 78)
