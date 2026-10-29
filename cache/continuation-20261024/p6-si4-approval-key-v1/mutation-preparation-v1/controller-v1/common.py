"""Finite approval-key source identity and strict named CALL qualification; no product imports."""
from pathlib import Path, PurePosixPath
import ast,base64,hashlib,io,json,os,re,stat,zipfile
sha=lambda b:hashlib.sha256(b).hexdigest()
def require(ok,message):
 if not ok:raise ValueError(message)
def load(path):return json.loads(path.read_text(encoding="utf-8"))
def write(path,value):path.write_text(json.dumps(value,indent=2)+"\n",encoding="utf-8")
def regular(path):require(stat.S_ISREG(path.lstat().st_mode)and not path.is_symlink()and not path.is_junction(),"regular non-symlink non-junction file required:"+str(path))
def directory(path):require(stat.S_ISDIR(path.lstat().st_mode)and not path.is_symlink()and not path.is_junction(),"regular non-symlink non-junction root/directory required:"+str(path))
def target(root,name,digest):
 directory(root);pure=PurePosixPath(name);require(not pure.is_absolute()and ".."not in pure.parts and pure.as_posix()==name,"unsafe source target")
 current=root
 for part in pure.parts[:-1]:current=current/part;directory(current)
 path=root/name;regular(path);data=path.read_bytes();require(sha(data)==digest,"source target pin differs:"+name);return data
def inventory(root,pruned):
 directory(root);files={};dirs=["."]
 for current,children,names in os.walk(root,followlinks=False):
  children[:]=sorted(set(children)-set(pruned))
  for name in children:
   p=Path(current)/name;directory(p);dirs.append(p.relative_to(root).as_posix())
  for name in sorted(names):
   p=Path(current)/name;regular(p);files[p.relative_to(root).as_posix()]=sha(p.read_bytes())
 return files,sorted(dirs)
def controls(root,pins):
 directory(root)
 require(set(pins)=={"controller.py","common.py","observer.py","catalog.json","policy.json","baseline.json"},"exact finite control inventory required")
 for name,digest in pins.items():target(root,name,digest)
def archive_identity(root,policy):
 directory(root);regular(root/"manifest.json");regular(root/"source.zip");mb=(root/"manifest.json").read_bytes();zb=(root/"source.zip").read_bytes()
 require(sha(mb)==policy["source_manifest_sha256"]and sha(zb)==policy["source_zip_sha256"],"captured ZIP/manifest differs")
 m=json.loads(mb.decode("utf-8"));require(m["head"]==policy["source_head"]and len(m["files"])==policy["source_files"]and m["archive_sha256"]==policy["source_zip_sha256"],"source header differs")
 files={};dirs={"."};seen=set()
 with zipfile.ZipFile(io.BytesIO(zb))as z:
  for item in z.infolist():
   name=item.filename.rstrip("/");pure=PurePosixPath(name);mode=(item.external_attr>>16)&0o170000
   require(name and not pure.is_absolute()and ".."not in pure.parts and pure.as_posix()==name and name not in seen,"unsafe/duplicate ZIP member");seen.add(name)
   require(mode in({0,stat.S_IFDIR}if item.is_dir()else{0,stat.S_IFREG}),"ZIP member type differs")
   if item.is_dir():dirs.add(name)
   else:files[name]=sha(z.read(item))
 expected={"."}
 for name in files:expected.update(p.as_posix()for p in PurePosixPath(name).parents if p.as_posix()!=".")
 require(files==m["files"]and dirs==expected,"all ZIP member/file/directory identities differ")
 return m,sorted(dirs)
def node_matches(node,selector):return node==selector or node.startswith(selector+"[")
def selector_ast(source,selector):
 path,sep,name=selector.partition("::");require(sep and "::"not in name,"function selector required");tree=ast.parse((source/path).read_text(encoding="utf-8"))
 for node in ast.walk(tree):
  if isinstance(node,ast.Call)and isinstance(node.func,ast.Attribute)and node.func.attr=="parametrize":
   names=ast.literal_eval(node.args[0]);values=names.split(",")if isinstance(names,str)else names;require("request"not in[x.strip()for x in values],"reserved pytest argname")
 function=next(n for n in tree.body if isinstance(n,ast.FunctionDef)and n.name==name.split("[",1)[0]);return function

def mutant(source,item):
 data=target(source,item["path"],item["base_sha256"]);tree=ast.parse(data.decode("utf-8"));node=tree
 if item["method"]!="<module>":
  owner=next(n for n in tree.body if isinstance(n,ast.ClassDef)and n.name=="ApprovalKeyProducer");node=next(n for n in owner.body if isinstance(n,ast.FunctionDef)and n.name==item["method"])
 require(sha(ast.dump(node,include_attributes=False).encode())==item["source_AST_sha256"],"target function/module AST differs")
 payload=base64.b64decode(item["data_base64"],validate=True);ast.parse(payload.decode("utf-8"))
 require(payload!=data and sha(payload)==item["payload_sha256"],"exact original catalog mutant bytes differ");return payload

def normalize(report,observation,expected):
 require(observation["pytest_root"]=="."and observation["pytest_config"]=={"path":"pyproject.toml","sha256":expected["pyproject.toml"]},"actual root/config differs")
 collected=observation["collected"];origins=observation["node_origins"];require(len(collected)==len(set(collected))and set(origins)==set(collected),"node origin bijection differs")
 for raw in collected:
  origin=origins[raw];path,sep,suffix=raw.partition("::");require(sep and suffix and origin=={"path":path,"sha256":expected.get(path)}and path.startswith("tests/")and PurePosixPath(path).as_posix()==path and ".."not in PurePosixPath(path).parts,"actual node file/root identity differs")
 require(set(c["id"]for c in observation["phases"])==set(collected),"phase identity differs")
 for phase in observation["phases"]:
  for frame in phase["project_frames"]:
   p=frame["path"];require(PurePosixPath(p).as_posix()==p and ".."not in PurePosixPath(p).parts and p in expected and frame["sha256"]==expected[p],"actual frame file/source identity differs")
 for f in report["failures"]:require(f["id"]in origins,"official failure without actual collected source")
 return report,observation

def qualify(report,obs,code,expected,item=None):
 require(obs["exit_status"]==report["exit_status"]==code==(1 if item else 0),"pytest/official/observation exit parity differs")
 require(obs["collected"]==expected and len(expected)==len(set(expected)),"exact collected IDs differ")
 require(obs["actual_worker_uid_gid_groups"]=={"uid":[1000,1000,1000],"gid":[1000,1000,1000],"groups":[]},"actual permanent UID/GID/groups differ")
 require(not report["deselected"]and not report["skips"]and set(report["outcomes"])<={"passed","failed"},"collection/fixture/error/skip/xfail/deselection is UNQUALIFIED")
 phases=obs["phases"]
 for node in expected:
  rows=[p for p in phases if p["id"]==node];require(len(rows)==3 and [p["phase"]for p in rows]==["setup","call","teardown"],"exact three-phase coverage required")
  require(rows[0]["outcome"]==rows[2]["outcome"]=="passed","fixture/setup/teardown failure never kill credit")
 calls=[p for p in phases if p["phase"]=="call"];failed=[p for p in calls if p["outcome"]=="failed"]
 require(all(p["outcome"]in {"passed","failed"}for p in calls)and report["outcomes"].get("passed",0)==sum(p["outcome"]=="passed"for p in calls)and report["outcomes"].get("failed",0)==len(failed),"CALL/official outcome parity differs")
 require(len(report["failures"])==len(failed)and {f["id"]for f in report["failures"]}=={p["id"]for p in failed}and all(f["kind"]=="failed"for f in report["failures"]),"official failure parity differs")
 if item:
  require(expected==item["tests"]and failed and any(p["id"]in item["primary_nodes"]for p in failed),"declared primary named witness did not fail")
  def frame_matches(frame,w):return frame["path"]==w["path"]and frame["sha256"]==w["sha256"]and frame["function"]==w["function"]and w["line_start"]<=frame["line"]<=w["line_end"]
  for p in failed:
   require((p["predicate"],p["exception_fqcn"])in {("AssertionError","builtins.AssertionError"),("Failed: DID NOT RAISE","builtins.Failed")},"only exact AssertionError or locked true DIDNOTRAISE is eligible")
   frames=p["project_frames"];outer=item["test_origins"][p["id"]];require(any(frame_matches(f,outer)for f in frames),"named outer original test frame missing")
   allowed=item["terminal_assertion_origins"][p["id"]];require(frames and any(frame_matches(frames[-1],w)for w in allowed),"terminal assertion is not the exact named test or pinned test-only helper")
 else:require(not failed and len(calls)==len(expected),"pristine/restored union not fully green")
 require(obs["WORK_expected_before_and_after_tests"]and obs["WORK_final_pristine_restored"]and obs["source_ZIP_controls_release_exact"],"actual WORK/source/control restore identity missing")
