import pathlib,subprocess,json,hashlib,os
q=pathlib.Path(r"C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/native-execution-prerequisites-20261107/paper-native-issuer-v1/native-active-configuration-v1/clock-integration");q.mkdir(parents=True,exist_ok=True)
for i in (1,2,3):(q/("HANDOFF.stage"+str(i))).write_bytes(subprocess.check_output(["git","show",f":{i}:docs/HANDOFF.md"]))
hf=(q/"HANDOFF.stage2").read_text(encoding="utf-8");hf=hf.replace("## Now\n\n","## Now\n\nUID ordinary DEVELOPMENT clock161a integration retains exact product211 and both incoming source files; only HANDOFF conflicts, all stages archived. UID source review8d607 CLOSED0 is bounded; all16 clock native UNRUN and no market/StageA/factory acceptance. Original f1d/77/backend source remains unchanged; E17 merge156a current5 source statics/import32 PASS. Current native clock dependency/source input checks follow; no source authority inferred from type or source review. TRAIN7 Docker0.\n\n",1);pathlib.Path("docs/HANDOFF.md").write_text(hf,encoding="utf-8",newline="\n")
paths=["src/trader/sys/service/paper_clock.py","tests/unit/service/test_paper_clock.py"]
proof={}
for p in paths:
 raw=pathlib.Path(p).read_bytes();incoming=subprocess.check_output(["git","show","161a5e1ad6843e336bf3bfcadf2855e535dac935:"+p]);assert raw==incoming;proof[p]=hashlib.sha256(raw).hexdigest()
v=pathlib.Path(r"C:/Users/NSDAA/CRYPTO/.venv/Scripts");env=os.environ.copy();env["PYTHONPATH"]=str(pathlib.Path("src").resolve())
checks=[]
for name,cmd in [("ruff",[str(v/"ruff.exe"),"check",*paths]),("format",[str(v/"ruff.exe"),"format","--check",*paths]),("mypy",[str(v/"mypy.exe"),"--strict",*paths]),("imports",[str(v/"lint-imports.exe")])]:
 r=subprocess.run(cmd,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT);(q/(name+".log")).write_bytes(r.stdout);checks.append({"check":name,"exit_code":r.returncode})
 if r.returncode:break
(q/"CURRENT_INPUT_CHECKS.json").write_text(json.dumps({"checks":checks,"exact_source_sha256":proof,"native":False},indent=2)+"\n",encoding="utf-8")
print(json.dumps(checks))
if checks[-1]["exit_code"]:raise SystemExit(1)
subprocess.run(["git","add","docs/HANDOFF.md"],check=True);subprocess.run(["git","diff","--check","--cached"],check=True);subprocess.run(["git","commit","-m","Merge source-reviewed native PAPER clock dependency"],check=True);subprocess.run(["git","push","origin","HEAD"],check=True)

