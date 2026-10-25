from pathlib import Path
import hashlib,json,subprocess,sys
root=Path("C:/Users/NSDAA/CRYPTO");a=Path(sys.argv[1]).resolve();label=sys.argv[2];tree=Path(sys.argv[3]).resolve();node=sys.argv[4]
assert a.is_relative_to(root/".cache/continuation-20261024") and tree.is_relative_to(root);assert label.replace("-","").isalnum()
m=json.loads((a/"manifest.json").read_text());source=a/"source"
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def intact():return all(sha(source/n)==d for n,d in m["files"].items())
assert intact() and all(sha(tree/n)==d for n,d in m["files"].items())
assert subprocess.check_output(["git","-c","core.fsmonitor=false","rev-parse","HEAD"],cwd=tree,text=True).strip()==m["head"]
assert (source/node.split("::",1)[0]).is_file() and not node.startswith("-")
out=a/label;assert not out.exists();out.mkdir();log=out/"run.log"
cmd=[sys.executable,"-I",str(source/"scripts/linux_gate.py"),"pytest","--leg","B","--label",label,"--",node,"--hypothesis-show-statistics"]
(out/"selection.json").write_text(json.dumps({"source":m["head"],"pins":len(m["files"]),"argv":cmd,"registered_profile_only":True,"customsettings":False,"autoretry":False},indent=2)+"\n",encoding="utf-8")
with log.open("w",encoding="utf-8") as h:done=subprocess.run(cmd,cwd=source,stdout=h,stderr=subprocess.STDOUT)
r={"source":m["head"],"exit":done.returncode,"source_unchanged":intact(),"pins":len(m["files"]),"log_sha256":sha(log),"registered_profile_only":True,"autoretry":False}
(out/"result.json").write_text(json.dumps(r,indent=2)+"\n",encoding="utf-8");print(json.dumps(r),flush=True);print(log.read_text()[-12000:],flush=True);raise SystemExit(done.returncode)