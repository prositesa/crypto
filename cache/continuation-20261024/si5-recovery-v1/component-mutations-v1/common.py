"""Finite SI5 source identity and strict named CALL qualification; no product imports."""
from pathlib import Path, PurePosixPath
import ast,base64,hashlib,io,json,os,re,stat,zipfile
sha=lambda b:hashlib.sha256(b).hexdigest()
def require(ok,message):
 if not ok:raise ValueError(message)
def load(path):return json.loads(path.read_text(encoding="utf-8"))
def write(path,value):path.write_text(json.dumps(value,indent=2)+"\n",encoding="utf-8")
def regular(path):require(stat.S_ISREG(path.lstat().st_mode)and not path.is_symlink(),"regular non-symlink file required:"+str(path))
def directory(path):require(stat.S_ISDIR(path.lstat().st_mode)and not path.is_symlink(),"regular non-symlink root/directory required:"+str(path))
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
 data=target(source,item["source_path"],item["source_sha256"]);text=data.decode("utf-8");nodes=ast.parse(text).body
 for part in item["function"].split("."):
  node=next(n for n in nodes if isinstance(n,(ast.FunctionDef,ast.ClassDef))and n.name==part);nodes=node.body
 require(sha(ast.dump(node,include_attributes=False).encode())==item["function_AST_sha256"],"target function AST differs")
 segment=ast.get_source_segment(text,node)
 for edit in item["edits"]:
  require(segment.count(edit["before"])==1 and edit["before"]!=edit["after"],"mutation anchor absent/ambiguous");segment=segment.replace(edit["before"],edit["after"],1)
 lines=text.splitlines(keepends=True);start=sum(map(len,lines[:node.lineno-1]))+node.col_offset;end=sum(map(len,lines[:node.end_lineno-1]))+node.end_col_offset
 mutated=(text[:start]+segment+text[end:]).encode();ast.parse(mutated.decode());require(sha(mutated)==item["mutant_source_sha256"]and mutated!=data,"exact mutant bytes differ");return mutated

def normalize(report,observation,expected):
 require(observation["pytest_root"]=="."and observation["pytest_config"]=={"path":"pyproject.toml","sha256":expected["pyproject.toml"]},"actual root/config differs")
 collected=observation["collected"];origins=observation["node_origins"];require(len(collected)==len(set(collected))and set(origins)==set(collected),"node origin bijection differs")
 for raw in collected:
  origin=origins[raw];path,sep,suffix=raw.partition("::");require(sep and suffix and origin=={"path":path,"sha256":expected.get(path)}and path.startswith("tests/")and PurePosixPath(path).as_posix()==path and ".."not in PurePosixPath(path).parts,"actual node file/root identity differs")
 require(set(c["id"]for c in observation["phases"])==set(collected),"phase identity differs")
 for f in report["failures"]:require(f["id"]in origins,"official failure without actual collected source")
 return report,observation

def qualify(report,obs,code,expected,item=None):
 require(obs["exit_status"]==report["exit_status"]==code== (1 if item else 0),"pytest/official/observation exit parity differs")
 require(obs["collected"]==expected and len(expected)==len(set(expected)),"exact collected IDs differ")
 require(not report["deselected"]and not report["skips"]and set(report["outcomes"])<= {"passed","failed"},"collection/fixture/error/skip/xfail/deselection is UNQUALIFIED")
 phases=obs["phases"]
 for node in expected:
  rows=[p for p in phases if p["id"]==node];require(len(rows)==3 and [p["phase"]for p in rows]==["setup","call","teardown"],"exact three-phase coverage required")
  require(rows[0]["outcome"]==rows[2]["outcome"]=="passed","fixture/setup/teardown failure never kill credit")
 calls=[p for p in phases if p["phase"]=="call"];failed=[p for p in calls if p["outcome"]=="failed"]
 require(all(p["outcome"]in {"passed","failed"}for p in calls)and report["outcomes"].get("passed",0)==sum(p["outcome"]=="passed"for p in calls)and report["outcomes"].get("failed",0)==len(failed),"CALL/official outcome parity differs")
 require(len(report["failures"])==len(failed)and {f["id"]for f in report["failures"]}=={p["id"]for p in failed}and all(f["kind"]=="failed"for f in report["failures"]),"official failure parity differs")
 if not item:require(not failed and len(calls)==len(expected),"pristine/restored union not fully green");return
 require(len(expected)==1 and len(failed)==1 and failed[0]["id"]==item["selector"]and failed[0]["predicate"]==item["failure_predicate"]and item["failure_predicate"]in {"AssertionError","Failed: DID NOT RAISE"},"exact intended assertion/DIDNOTRAISE CALL required")
 w=item["witness"];frames=failed[0]["project_frames"];require(any(f["path"]==w["path"]and f["function"]==w["function"]and w["line_start"]<=f["line"]<=w["line_end"] for f in frames),"named original witness frame missing")
 require(obs["WORK_expected_before_and_after_tests"]and obs["WORK_final_pristine_restored"]and obs["source_ZIP_controls_release_exact"],"actual WORK/source/control restore identity missing")
