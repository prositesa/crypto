from pathlib import Path
import json,sys,hashlib,platform
sys.path.insert(0,"/src")
from scripts.deploy import build_bundle as b
from deploy.router import release_manifest as rm
snapshot=b.snapshot_from_directory(Path("/src"),Path("/evidence/inventory.json"),dirty=False)
rows=[]
try:
 for name in ("build-a","build-b"):
  p=b.offline_project_wheel(snapshot,rm.Target("cp314","manylinux_2_41_aarch64"),Path("/scratch/"+name),1760000000)
  rows.append({"directory":name,"name":p.name,"sha256":hashlib.sha256(p.read_bytes()).hexdigest(),"bytes":p.stat().st_size})
 result={"qualified":True,"rows":rows,"identical":len(rows)==2 and rows[0]['sha256']==rows[1]['sha256'],"machine":platform.machine(),"python":platform.python_version()}
except Exception as e:
 result={"qualified":False,"error_type":type(e).__name__,"error":str(e),"rows":rows,"machine":platform.machine(),"python":platform.python_version()}
print(json.dumps(result,sort_keys=True),flush=True)
raise SystemExit(0 if result.get('qualified') and result.get('identical') else 78)
