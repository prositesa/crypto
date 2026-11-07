import pathlib,subprocess,json,os
q=pathlib.Path(r"C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/native-execution-prerequisites-20261107/paper-native-issuer-v1/native-active-configuration-v1/e17-integration")
p=pathlib.Path("docs/HANDOFF.md"); text=p.read_text(encoding="utf-8"); text=text.replace("all original current Store/Admin functions except intentional compose_admin dependency delta remain exact","Store lifecycle five-method dependency changes match prior b626 bytes; all other current Store/Admin functions except intentional compose_admin dependency delta remain exact");p.write_text(text,encoding="utf-8",newline="\n")
files=["src/trader/store/runtime.py","src/trader/store/connection.py","src/trader/store/writer_thread.py","src/trader/admin/ctl/virtual_account.py","src/trader/sys/service/admin_composition.py"]
venv=pathlib.Path(r"C:/Users/NSDAA/CRYPTO/.venv/Scripts")
env=os.environ.copy();env["PYTHONPATH"]=str(pathlib.Path("src").resolve())
checks=[("ruff",[str(venv/"ruff.exe"),"check",*files]),("format",[str(venv/"ruff.exe"),"format","--check",*files]),("mypy",[str(venv/"mypy.exe"),"--strict",*files]),("imports",[str(venv/"lint-imports.exe")])]
out=[]
for name,cmd in checks:
 r=subprocess.run(cmd,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
 (q/(name+".log")).write_bytes(r.stdout);out.append({"check":name,"exit_code":r.returncode})
 if r.returncode:break
(q/"CURRENT_INPUT_CHECKS.json").write_text(json.dumps({"checks":out,"native":False,"preparation_failures_retained":["initial inverse proof incorrectly expected unchanged five supplier lifecycle methods","incorrect paper_repository AST spelling before exact open_paper_repository correction","host -c quote preparation failed; no product change/no dependent commit"]},indent=2)+"\n",encoding="utf-8")
print(json.dumps(out))
if out[-1]["exit_code"]:raise SystemExit(1)
subprocess.run(["git","add","docs/HANDOFF.md"],check=True)
subprocess.run(["git","diff","--check","--cached"],check=True)
subprocess.run(["git","commit","-m","Merge delivered E17 native startup and configuration producers"],check=True)
subprocess.run(["git","push","origin","HEAD"],check=True)

