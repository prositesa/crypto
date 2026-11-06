from pathlib import Path
import subprocess,json,hashlib,zipfile,io,ast
w=Path.cwd();q=Path(__file__).parent;head=subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip();t=q/("P5-NATIVE-PRIMARY-FENCE3-"+head[:9]);assert not t.exists();t.mkdir();source=t/"source";source.mkdir();blob=subprocess.check_output(["git","archive","--format=zip","HEAD"]);(t/"frozen.zip").write_bytes(blob)
with zipfile.ZipFile(io.BytesIO(blob)) as z:z.extractall(source)
files={}
for n in subprocess.check_output(["git","ls-files","-z"]).decode("utf-8").split("\0"):
 if n:
  files[n]=hashlib.sha256((source/n).read_bytes()).hexdigest()
  assert hashlib.sha256((w/n).read_bytes()).hexdigest()==files[n],n
selectors=(q/"PRIMARY_FENCE_AFFECTED3_SELECTORS.txt").read_text(encoding="utf-8").splitlines()[:7]
for selector in selectors:
 n,f=selector.split("::");tree=ast.parse((source/n).read_text(encoding="utf-8"));assert any(isinstance(x,ast.FunctionDef) and x.name==f for x in tree.body)
 for node in ast.walk(tree):
  if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute) and node.func.attr=="parametrize" and node.args and isinstance(node.args[0],ast.Constant):assert "request" not in str(node.args[0].value).replace(" ","").split(",")
(t/"selectors.txt").write_text("\n".join(selectors)+"\n",encoding="utf-8");m={"head":head,"files":files,"file_count":len(files),"archive_sha256":hashlib.sha256(blob).hexdigest(),"phase_accepted":False,"pure_committed_source":True,"scope":"newPRIMARYnegative1+affectedactualclaim2 only; prior9/Storecohorts notrerun"};(t/"manifest.json").write_text(json.dumps(m,indent=2),encoding="utf-8")
s=(q/"run_first9_x86.py").read_text(encoding="utf-8").replace("P5-NATIVE-ORDER-FIRST-7b196f756",t.name).replace("P5-NATIVE-ORDER-FIRST9-7B196F-X86","P5-NATIVE-PRIMARY-FENCE3-"+head[:9].upper()+"-X86");runner=q/("run_primary_fence3_"+head[:9]+"_x86.py");runner.write_text(s,encoding="utf-8",newline="\n");print(json.dumps({"path":str(t),"head":head,"files":len(files),"zip":m["archive_sha256"],"runner":str(runner)}),flush=True)
