import ast,hashlib,json,os,subprocess
from pathlib import Path
R=Path("C:/Users/NSDAA/CRYPTO"); W=R/".claude/worktrees/p5-native-paper-system-settings"
Q=R/".cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/machine-journal-v1/economic-operation-v1/system-leverage-producer-v1"
BASE="b650ea97a2b5da6c5593cfb8179ab895f07a9c6b"
FILES=["src/trader/risk/engine.py","src/trader/sys/service/paper_plans.py","tests/unit/service/test_native_paper_system_settings.py"]
def run(*args,env=None):
    r=subprocess.run(args,cwd=W,env=env,capture_output=True)
    if r.returncode:raise RuntimeError(r.stdout.decode("utf-8","replace")+r.stderr.decode("utf-8","replace"))
    return r.stdout
def nodes(raw):
    source=raw.decode("utf-8");lines=source.splitlines(keepends=True);out={}
    def walk(body,prefix=""):
        for n in body:
            if isinstance(n,(ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef)):
                name=prefix+n.name
                if not isinstance(n,ast.ClassDef):out[name]=(ast.dump(n,include_attributes=False),"".join(lines[n.lineno-1:n.end_lineno]))
                walk(n.body,name+".")
    tree=ast.parse(source);walk(tree.body)
    for n in ast.walk(tree):
        if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=="parametrize":
            names=ast.literal_eval(n.args[0]); assert "request" not in names.replace(" ","").split(",")
    for n in tree.body:
        if isinstance(n,ast.Assign) and n.targets and isinstance(n.targets[0],ast.Name) and n.targets[0].id.endswith("_CONTROL") and isinstance(n.value,ast.Constant) and isinstance(n.value.value,str):
            compile(n.value.value,"literal-child","exec")
    return out
assert run("git","rev-parse","HEAD").decode().strip()==BASE
allowed={"RiskEngine.read_paper_setting_inputs","_read_native_paper_setting_inputs","NativePaperPlans.setting_inputs"}
proof={"grade":"FINITE_OWN_READ_PARENT_COMPLETION_SOURCE_REMEDY_NOT_NATIVE","base":BASE,"native":0,"new12":"ALLUNRUN","total_new34":"ALLUNRUN","modules":[],"statics":[]}
for rel in FILES:
    old=run("git","show",f"{BASE}:{rel}");raw=(W/rel).read_bytes();before,after=nodes(old),nodes(raw)
    changed=[n for n in before if before[n]!=after.get(n)]
    assert set(changed)<=allowed,(rel,changed)
    proof["modules"].append({"path":rel,"sha256":hashlib.sha256(raw).hexdigest(),"changed_old":changed,"old_byte_ast_exact":len(before)-len(changed),"new":sorted(set(after)-set(before))})
env=dict(os.environ,MYPYPATH=str(W/"src"))
for label,args in [("ruff",[str(R/".venv/Scripts/ruff.exe"),"check",*FILES]),("format",[str(R/".venv/Scripts/ruff.exe"),"format","--check",*FILES]),("mypy",[str(R/".venv/Scripts/mypy.exe"),*FILES,"--follow-imports=silent"])]:
    raw=run(*args,env=env);p=Q/f"READ_PARENT_{label}.log";p.write_bytes(raw);proof["statics"].append({"argv":args,"exit":0,"path":str(p),"sha256":hashlib.sha256(raw).hexdigest()})
host=Q/"READ_PARENT_COMPLETION_HOST_METADATA.json"
proof["host_metadata"]={"path":str(host),"sha256":hashlib.sha256(host.read_bytes()).hexdigest(),"native":0,"boundary":"exact factory AST only; no actual risk/runtime/financial proof"}
p=W/"docs/HANDOFF.md";text=p.read_text(encoding="utf-8")
line=next(x for x in text.splitlines() if x.startswith("E11 NATIVE PAPER SYSTEM SOURCE WIP:"))
text=text.replace(line,line+" FINITE OWN ROLE FOLLOWUP: b650 normalflow preserved; own new Risk read +Plans parent getter/rawrole now protected by opaque issued defining completions before callback, reauthenticated after await; alloriginalnonleasedfunctions unchanged. HOST exactfactory metadata donor0/restoration only; nativeNEW12/total34 ALLUNRUN. Ruff/format/mypy3GREEN source-only. UID authorized original Store recovery-origin cofactor under existingWriter/prefix/machine; E11 sends exactsync signature, actor recoverypurpose/RESTART_NO_TX2 only next; no reconstructed P4/SEND grant. Genuine controlled P4 positive being authored byUID. No ready/currentPG/native/default/fulltrain claim.",1)
row=next(x for x in text.splitlines() if x.startswith("| P5 native PAPER SYSTEM setting producer |"))
text=text.replace(row,"| P5 native PAPER SYSTEM setting producer | E11 coordinator/actor/Source/Risk; UID Store2+realP4ledger tests; Rootreview/native | Normal sourceflowb650 authored/static6GREEN; additional read/parent issuedcompletion +new12/total34UNRUN static3GREEN/HOST metadata only. Recovery typed origin cofactor UIDreleased; actualpurpose/O2 and genuinepositive+hostile/currentPG/review/native/default OPEN. No Ready FOR FINAL TRAIN. |",1)
p.write_text(text,encoding="utf-8",newline="\n")
ag=W/"AGENTS.md";ag.write_text(ag.read_text(encoding="utf-8")+"\nThe same defining-origin rule also covers newly added DATA-read and parent\nhelpers: authenticate the actual issued completion before executing a mutable\ngetter/role pair, and reauthenticate after its await. Source-only HOST metadata\ncounterfeit controls do not qualify a genuine native SYSTEM/financial result.\n",encoding="utf-8",newline="\n")
run("git","add",*FILES,"docs/HANDOFF.md","AGENTS.md");run("git","diff","--cached","--check")
run("git","commit","-m","Fence native setting read and parent completions before callbacks")
proof["head"]=run("git","rev-parse","HEAD").decode().strip();run("git","push","origin","codex/p5-native-paper-system-settings")
raw=(json.dumps(proof,indent=2)+"\n").encode();(Q/"READ_PARENT_COMPLETION_SOURCE_PROOF.json").write_bytes(raw)
assert not run("git","status","--porcelain")
print(json.dumps({"head":proof["head"],"proof_sha256":hashlib.sha256(raw).hexdigest()}))

