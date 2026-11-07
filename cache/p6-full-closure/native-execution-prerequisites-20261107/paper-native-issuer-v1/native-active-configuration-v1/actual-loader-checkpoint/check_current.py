import pathlib,subprocess,os,json
q=pathlib.Path(r"C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/native-execution-prerequisites-20261107/paper-native-issuer-v1/native-active-configuration-v1/actual-loader-checkpoint");q.mkdir(parents=True,exist_ok=True)
v=pathlib.Path(r"C:/Users/NSDAA/CRYPTO/.venv/Scripts")
paths=["src/trader_domain/paper_config.py","src/trader/sys/service/paper_configuration.py","src/trader/sys/service/paper_runtime.py","tests/unit/service/test_paper_configuration.py","tests/unit/service/test_paper_runtime.py","src/trader/sys/service/paper_clock.py"]
env=os.environ.copy();env["PYTHONPATH"]=str(pathlib.Path("src").resolve())
out=[]
for name,cmd in [("ruff",[str(v/"ruff.exe"),"check",*paths]),("format",[str(v/"ruff.exe"),"format","--check",*paths]),("mypy",[str(v/"mypy.exe"),"--strict",*paths]),("imports",[str(v/"lint-imports.exe")])]:
 r=subprocess.run(cmd,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT);(q/(name+".log")).write_bytes(r.stdout);out.append({"check":name,"exit_code":r.returncode})
 if r.returncode:break
(q/"CURRENT_CHECKS.json").write_text(json.dumps({"checks":out,"native":False},indent=2)+"\n",encoding="utf-8")
print(json.dumps(out))
raise SystemExit(out[-1]["exit_code"])

