from pathlib import Path
import ast,hashlib,json,re,subprocess
Q=Path(__file__).parent
FILES=["src/trader/admin/vault/filevault.py","src/trader/admin/vault/vault_commands.py","tests/unit/vault/test_file_vault_io.py","tests/unit/vault/test_vault_commands.py","tests/unit/vault/test_linux_cli.py","deploy/router/supervisor.py","deploy/router/supervisor_image.py","tests/unit/deploy/test_supervisor.py","tests/unit/deploy/test_image_supervisor.py","tests/unit/deploy/test_brain_clock_daemon_relay.py","tests/unit/deploy/test_sbox_source_preparation_kit.py"]
PY="C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe"
subprocess.run([PY,"-I","-B","-m","ruff","format",*FILES],check=True)
hashkernel=hashlib.sha256(Path("deploy/router/supervisor.py").read_bytes()).hexdigest()
for f,key in [("deploy/router/supervisor_image.py","KERNEL_SHA: Final"),("tests/unit/deploy/test_brain_clock_daemon_relay.py","_KERNEL_SHA")]:
 p=Path(f);s=p.read_bytes().decode().replace("\r\n","\n")
 s,count=re.subn("("+re.escape(key)+" = \")[0-9a-f]{64}(\")",lambda m:m[1]+hashkernel+m[2],s,count=1)
 assert count==1;p.write_bytes(s.encode())
checks=[]
for name,args in [("format",["ruff","format","--check"]),("ruff",["ruff","check"]),("mypy",["mypy"])]:
 r=subprocess.run([PY,"-I","-B","-m",*args,*FILES],stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
 (Q/("final-source-"+name+".log")).write_bytes(r.stdout);checks.append({"check":name,"exit":r.returncode})
 if r.returncode: print(r.stdout.decode());raise SystemExit(r.returncode)
selectors=[];cases=0;oldcount=0;manual=[]
for f in [v for v in FILES if v.startswith("tests/")]:
 t=ast.parse(Path(f).read_text(encoding="utf-8"));p=Q/"originals"/f
 old=ast.parse(p.read_text(encoding="utf-8")) if p.exists() else ast.Module(body=[],type_ignores=[])
 before={n.name:ast.dump(n,include_attributes=False) for n in old.body if isinstance(n,(ast.FunctionDef,ast.ClassDef))}
 after={n.name:ast.dump(n,include_attributes=False) for n in t.body if isinstance(n,(ast.FunctionDef,ast.ClassDef))}
 assert all(after.get(n)==v for n,v in before.items()),f
 oldcount+=len(before)
 for n in t.body:
  if isinstance(n,ast.FunctionDef) and n.name not in before:
   if n.name.startswith("_root_source_"):manual.append(f+"::"+n.name)
   if n.name.startswith("test_"):
    selectors.append(f+"::"+n.name);count=1
    for dec in n.decorator_list:
     if isinstance(dec,ast.Call) and isinstance(dec.func,ast.Attribute) and dec.func.attr=="parametrize":
      names=ast.literal_eval(dec.args[0]);names=names.split(",") if isinstance(names,str) else names
      assert "request" not in [x.strip() for x in names]
      assert isinstance(dec.args[1],(ast.List,ast.Tuple));count*=len(dec.args[1].elts)
    cases+=count
assert cases==48,cases
report={"status":"STATIC_GREEN_REVIEW_CANDIDATE_NOT_ACCEPTED","checks":checks,"old_named_test_nodes_exact":oldcount,"new_ordinary_cases":cases,"manual_Root_helpers":manual,"kernel_sha256":hashkernel,"pins":{f:hashlib.sha256(Path(f).read_bytes()).hexdigest() for f in FILES},"native":"ALL_UNRUN; own queues cancelled before containers","raw_index_gap":"last cancelled wrapper after=[index], cause UNKNOWN, raw unqualified unchanged","read_size":"real SystemClock,512entries near1MiB valid/corrupt-last; UNRUN, no kernel-IO wall claim","production_layout":"INELIGIBLE: observed /data1000:1000 mode750,state absent; no runtime repair","hardening":"H1_H5_EXACT_ANCHOR_INVENTORY.json, AST only, native suite still required","remaining":["first meaningful ordinary48 and affected oldIMAGE9","Root3 fixed-purpose driver review/native proof","current-main dependency and architecture qualification","independent integrated source review","authoritative full gates/deployment/final keyless policy"]}
(Q/"FINAL_SOURCE_STATIC_AST.json").write_bytes((json.dumps(report,indent=2)+"\n").encode())
(Q/"CURRENT_NEW48_SELECTORS.txt").write_bytes(("\n".join(selectors)+"\n").encode())
print(json.dumps({"static":"GREEN","old_nodes":oldcount,"ordinary":cases,"Root_manual":len(manual),"kernel":hashkernel}))
