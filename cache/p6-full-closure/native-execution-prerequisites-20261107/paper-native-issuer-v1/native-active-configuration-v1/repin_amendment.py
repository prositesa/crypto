import pathlib,hashlib,json,subprocess
q=pathlib.Path(r"C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/native-execution-prerequisites-20261107/paper-native-issuer-v1/native-active-configuration-v1")
canonical=pathlib.Path(r"C:/Users/NSDAA/CRYPTO")
paths=[".cache/p5-design/PLAN.md","docs/spec/RULES-PRECEDENCE.md","docs/spec/readme-answers.md"]
pins={p:hashlib.sha256((canonical/p).read_bytes()).hexdigest() for p in paths}
(q/"AMENDMENT_BEFORE_OWNER_CONTINUATION.diff").write_bytes(subprocess.check_output(["git","diff","--binary"]))
(q/"AMENDMENT_BEFORE_OWNER_CONTINUATION.paper_configuration.py").write_bytes(pathlib.Path("src/trader/sys/service/paper_configuration.py").read_bytes())
data={"decision":"EXTERNAL-COMPONENTS-20261107","current_canonical_source_sha256":pins,"historical_plan_sha256":"a370c67987028d9a8b2e08a17c580e2bc5d9d95d45710ef2bfa88b895616f85d","owner":"UID native PAPER ACTIVE configuration/fees existing c75b ten-source/four-test scope","scope_effect":"Additive whole5/6 acceptance references. Existing E17 native configuration/fees original algorithms unchanged; CCXT under adapter/MV owners, OpenMausBot P6-8 official CLI/task/network references, Cryptofeed MV/KR/FV. No package/source acquisition or integration in this owner continuation without measured gap/precise claim.","native":"UNRUN_TRAIN7_DOCKER0","wip_preserved":True}
(q/"CURRENT_AMENDED_SCOPE_PREFLIGHT.json").write_text(json.dumps(data,indent=2)+"\n",encoding="utf-8")
p=pathlib.Path("docs/HANDOFF.md");hf=p.read_text(encoding="utf-8")
line=f"UID CURRENT effective scope repinned BEFORE further configuration-owner source: EXTERNAL-COMPONENTS-20261107, current canonical P5 PLAN SHA{pins[paths[0]]}. Originala370 is historical. Read canonical RULES89/readme decision and PLAN additive amendment: CCXT P5 adapter capability/precision/error comparison, OpenMausBot P6-8 CLI/quota/network/task references, Cryptofeed existing MV/KR/FV ownership; no package install, private signer substitution, new authority or unchanged-gate replay. Same c75b native PAPER configuration/fees ten-source/four-test goal/math/owner remains; WIP Runtime/loader/source preserved before this claim update. Source actual Store-open+original compiler in SAME worker is authored/UNRUN, not ACTIVE/default completion. Evidence native-active-configuration-v1/CURRENT_AMENDED_SCOPE_PREFLIGHT.json; TRAIN7 Docker0.\n\n"
hf=hf.replace("## Now\n\n","## Now\n\n"+line,1)
old=next(x for x in hf.splitlines() if x.startswith("| P5 native PAPER V3 issuer |"));hf=hf.replace(old,old.replace("RUNNING configuration/fees","RUNNING EXTERNAL-COMPONENTS amendment/current-plan repinned; configuration/fees"),1)
summary=next(x for x in hf.splitlines() if x.startswith("UID PAPER149 current:"));hf=hf.replace(summary,summary+" Effective P5 SHA"+pins[paths[0]]+" and EXTERNAL-COMPONENTS-20261107 now current; a370 historical, same config/fees owner/scope.",1)
p.write_text(hf,encoding="utf-8",newline="\n")
claim=json.loads((q/"BRANCH_PRECLAIM.json").read_text(encoding="utf-8"));claim["current_amendment"]=data;claim["overlap_release"]="ROOT_EXPLICIT_c75b62835063c9d67c78720f5e9018815be75720";(q/"BRANCH_PRECLAIM.json").write_text(json.dumps(claim,indent=2)+"\n",encoding="utf-8")
subprocess.run(["git","diff","--check"],check=True);subprocess.run(["git","add","docs/HANDOFF.md"],check=True);subprocess.run(["git","commit","-m","Repin effective external-component amendment for PAPER continuation"],check=True);subprocess.run(["git","push","origin","HEAD"],check=True)
print(json.dumps(pins))

