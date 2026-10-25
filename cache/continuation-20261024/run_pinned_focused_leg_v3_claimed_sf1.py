from pathlib import Path
import hashlib,json,subprocess,sys
root=Path("C:/Users/NSDAA/CRYPTO");a=Path(sys.argv[1]).resolve();label,leg,tree=sys.argv[2:5];tree=Path(tree).resolve();nodes=sys.argv[5:]
assert a.is_relative_to(root/".cache/continuation-20261024") and (tree.is_relative_to(root) or tree==Path("C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO").resolve() or tree==Path("C:/Users/NSDAA/.codex/worktrees/p6-sf1-read/CRYPTO").resolve())
assert label.replace("-","").isalnum() and leg in ("A","B") and nodes
m=json.loads((a/"manifest.json").read_text());source=a/"source";pins=m["files"]
if tree==Path("C:/Users/NSDAA/.codex/worktrees/p6-sf1-read/CRYPTO").resolve():
 claimp=root/".cache/continuation-20261024/p6-sf1-read-source-claim/claim.json"
 release=json.loads((claimp.parent/"source-release.json").read_text(encoding="utf-8"))
 digest=hashlib.sha256(claimp.read_bytes()).hexdigest()
 assert digest==release["claim_sha256"]=="a96c8639d9f3d0f8ad5c306b656ec7461a6fa5bafd59917805f10b4d9fe55c65"
 assert m["source_claim_sha256"]==digest
 assert subprocess.check_output(["git","branch","--show-current"],cwd=tree,text=True).strip()=="codex/p6-sf1-read"

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def intact():return all((source/n).is_file() and sha(source/n)==d for n,d in pins.items())
assert intact();assert all((tree/n).is_file() and sha(tree/n)==d for n,d in pins.items()),"archive differs from actualworktree"
assert subprocess.check_output(["git","-c","core.fsmonitor=false","rev-parse","HEAD"],cwd=tree,text=True).strip()==m["head"]
assert not subprocess.check_output(["git","-c","core.fsmonitor=false","status","--porcelain"],cwd=tree,text=True).strip()
assert all((source/n.split("::",1)[0]).is_file() and not n.startswith("-") for n in nodes)
out=a/label;assert not out.exists();out.mkdir()
cmd=[sys.executable,"-I",str(source/"scripts/linux_gate.py"),"pytest","--leg",leg,"--label",label,"--",*nodes]
(out/"selection.json").write_text(json.dumps({"source":m["head"],"pins":len(pins),"actualWTbyteexact":True,"leg":leg,"nodes":nodes,"argv":cmd,"autoretry":False},indent=2)+"\n",encoding="utf-8")
log=out/"run.log"
print(json.dumps({"source":m["head"],"allpins":len(pins),"leg":leg,"selectors":len(nodes)}),flush=True)
with log.open("w",encoding="utf-8") as h:done=subprocess.run(cmd,cwd=source,stdout=h,stderr=subprocess.STDOUT)
r={"source":m["head"],"exit":done.returncode,"source_unchanged":intact(),"actualWT_atstart_byteexact":True,"pins":len(pins),"leg":leg,"log_sha256":sha(log),"autoretry":False}
(out/"result.json").write_text(json.dumps(r,indent=2)+"\n",encoding="utf-8");print(json.dumps(r),flush=True);print(log.read_text()[-12000:],flush=True);raise SystemExit(done.returncode)