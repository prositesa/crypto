
import contextlib, importlib.util, io, json, subprocess, tempfile, zipfile
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch

spec=importlib.util.spec_from_file_location("qualify","/wf/qualify.py")
q=importlib.util.module_from_spec(spec)
spec.loader.exec_module(q)
r=q.receipt
cases=list(r.NATIVE_CASE_QUALIFICATIONS)
n=0
def check(condition):
    global n
    assert condition,n
    n+=1
def refuses(fn, kind=r.ReceiptRefusedError, detail=""):
    try:
        with contextlib.redirect_stderr(io.StringIO()):
            fn()
    except kind as ex:
        check(detail in str(ex))
    else:
        raise AssertionError("expected refusal")
def options(label, case):
    return q.options(["/unused",label,"--leg","B","--target","test2","--native-case",case])

for case in cases:
    check(options("CLOSED",case).native_case==case)
base=["/unused","CLOSED","--leg","B","--target","test2","--native-case",cases[1]]
for bad in (["--leg","A"],["--target","test3"],["--target","x86"],["--"],["--","tests/no.py"],["--diagnostic"],["--router-reason","bad"],["--show-passing-output"],["--native-batch","m.json"],["--join-native-batch"],["--final-delta","d.json"],["--join-final-delta","d.json"],["--focused-proof","P"]):
    refuses(lambda:q.options(base+bad),SystemExit)
refuses(lambda:options("CLOSED","unknown"),SystemExit)
regular=q.options(["/unused","ORDINARY","--leg","A"])
check(q.gate_args(regular,["tests/a.py"])==["pytest","--leg","A","--label","ORDINARY","--","tests/a.py"])
check(q.options(["/unused","BATCH","--leg","B","--target","test3","--native-batch","m.json"]).native_batch==Path("m.json"))
check(q.options(["/unused","DELTA","--leg","A","--target","test3","--final-delta","d.json"]).final_delta==Path("d.json"))
refuses(lambda:r.command_leg(r.native_case_args("CLOSED",cases[1])),detail="ordinary pytest")
before={"head":"a"*40,"tree":"b"*40,"detached":True,"status_porcelain":[],"tracked_index_sha256":"c"*64}
pre=subprocess.CompletedProcess([],0,"PREGATE GREEN synthetic\n","")

with tempfile.TemporaryDirectory() as tmp:
    q.CANON=r.CANON=Path(tmp)
    frozen=q.CANON/"frozen"; frozen.mkdir()
    output=q.CANON/"out"; output.mkdir()
    gitdir=q.CANON/"git"; gitdir.mkdir()
    args=options("CLOSED",cases[1]); argv=r.native_case_args(args.label,args.native_case)
    logs=q.canonical_native_logs(args.label); run_dir=logs/"run-0001"; courier=run_dir/"courier"
    target={"name":"test2","hostname":"trader-test2","host":"root@172.31.0.4"}
    summary={"target":target,"verdict":"GREEN","qualification":r.NATIVE_CASE_QUALIFICATIONS[args.native_case],
        "pytest_leg_accepted":False,"phase_accepted":False,"complete":True,"namespace_removed":True,
        "root_control":{"case":args.native_case,"source_head":before["head"],"source_before_after_held":True},
        "pack":{"role_inputs":{"head":before["head"],"current_producer":{"tree":before["tree"]}}}}
    class Child:
        pid=123
        def wait(self): return 0
    def git(wt,*keys,**kwargs):
        if keys==("rev-parse","--absolute-git-dir"):
            return subprocess.CompletedProcess(keys,0,str(gitdir),"")
        if keys[:2]==("worktree","lock"): (gitdir/"locked").write_text(keys[3])
        elif keys[:2]==("worktree","unlock"): (gitdir/"locked").unlink()
        else: raise AssertionError(keys)
        return subprocess.CompletedProcess(keys,0,"","")
    def launch(given,*,cwd,stdout,stderr):
        check(given[-len(argv):]==argv and cwd==frozen)
        courier.mkdir(parents=True)
        r.write_json(run_dir/"summary.json",summary)
        (run_dir/"root-role.log").write_text("native log")
        for name in q.NATIVE_COURIER_PAYLOADS: (courier/name).write_bytes(b"transport")
        r.write_json(courier/"binding.json",{"public":True})
        (courier/"foreign.keep").write_text("keep")
        stdout.write(f"GREEN CLOSED: {args.native_case} component only; {run_dir}; target test2\n".encode())
        return Child()
    def run(label="CLOSED",command=argv,gate=pre,expect=before):
        return r.run_receipted(frozen,label,command,delta="d"*40,pre=gate,expected=expect,native_case=args.native_case)
    with patch.object(r,"ident",lambda wt:before), patch.object(r,"git",git), patch.object(r.subprocess,"Popen",launch):
        refuses(lambda:run(command=argv+["--"]),detail="exact frozen")
        refuses(lambda:run(gate=None),detail="exact frozen")
        refuses(lambda:run(expect={**before,"tree":"wrong"}),detail="source changed")
        bad_label="CLOSED-RED-PRE"
        refuses(lambda:run(bad_label,r.native_case_args(bad_label,args.native_case),subprocess.CompletedProcess([],1,"RED\n","")),detail="not GREEN")
        result={}
        with contextlib.redirect_stdout(io.StringIO()):
            check(q.native_case(frozen,args,before,pre,"d"*40,output,logs,result)==(0,True))
        check(result["status"]=="NATIVE_CASE_GREEN" and result["native_run"]=="run-0001")
        check(not (gitdir/"locked").exists() and not list((gitdir/"receipt-runs").iterdir()))
        record=json.loads(Path(result["receipt"]).read_bytes())
        check(record["scope"]["qualification"]=="NATIVE_CASE_ONLY")
        check(record["scope"]["phase_accepted"] is record["scope"]["pytest_leg_accepted"] is False)
        refuses(run,detail="LABEL_USED")
    for bad in ({"target":{**target,"host":"wrong"}},{"target":{**target,"hostname":"wrong"}},{"target":{**target,"name":"wrong"}},{"namespace_removed":False},{"phase_accepted":True},{"pytest_leg_accepted":True},{"qualification":"WRONG"},{"complete":False},{"root_control":{**summary["root_control"],"case":cases[2]}},{"root_control":{**summary["root_control"],"source_head":"wrong"}},{"root_control":{**summary["root_control"],"source_before_after_held":False}},{"pack":{"role_inputs":{"head":before["head"],"current_producer":{"tree":"wrong"}}}}):
        r.write_json(run_dir/"summary.json",{**summary,**bad})
        check(q.native_case_terminal(run_dir,args,record)[0].endswith("UNPROVEN"))
    r.write_json(run_dir/"summary.json",{**summary,"verdict":"RED","qualification":"UNQUALIFIED"})
    red={**record,"exit":1,"result_lines":[record["result_lines"][0].replace("GREEN ","RED ",1)]}
    check(q.native_case_terminal(run_dir,args,red)[:2]==("NATIVE_CASE_RED",True))
    r.write_json(run_dir/"summary.json",{"verdict":"INFRA","qualification":"UNQUALIFIED","native_case":args.native_case,"head":before["head"],"target":target,"pytest_leg_accepted":False,"phase_accepted":False})
    check(q.native_case_terminal(run_dir,args,{**record,"exit":3,"result_lines":[]})[:2]==("NATIVE_CASE_INFRA",False))
    refuses(lambda:q.archive_logs(output,frozen,"BAD-SUMMARY",native_logs=run_dir,native_summary_sha256=result["native_summary_sha256"]),RuntimeError,"summary changed")
    r.write_json(run_dir/"summary.json",summary)
    archive,digest=q.archive_logs(output,frozen,"CLOSED",native_logs=run_dir,native_summary_sha256=result["native_summary_sha256"])
    check(sha256(archive.read_bytes()).hexdigest()==digest)
    with zipfile.ZipFile(archive) as zipf:
        names=set(zipf.namelist())
        check({"native-case/run-0001/summary.json","native-case/run-0001/root-role.log","native-case/run-0001/courier/binding.json"}<=names)
        check(not any(name.endswith(".tar.gz") for name in names))
    r.write_json(q.CANON/".cache/integration/receipts/OLD.json",{"foreign":True})
    stale,_=q.archive_logs(output,frozen,"OLD",include_receipts=False)
    with zipfile.ZipFile(stale) as zipf:
        check(not any(name.startswith(("receipts/","native-case/")) for name in zipf.namelist()))
    q.retire_native_courier(run_dir)
    check(not any((courier/name).exists() for name in q.NATIVE_COURIER_PAYLOADS))
    check((courier/"foreign.keep").exists() and (courier/"binding.json").exists())

    def proof(label,leg,*,select="tests/required.py",head=before["head"],status="GREEN"):
        cache=q.CANON/".cache/integration"; saved=cache/"run-logs"/f"{label}.zip"
        with zipfile.ZipFile(saved,"x") as zipf:
            if status=="GREEN": zipf.writestr(f"receipts/{label}.json",json.dumps({"command":["scripts/linux_gate.py","pytest","--leg",leg,"--label",label,"--",select],"before":before,"after":before,"identity":"PROVEN_CLEAN_AND_UNCHANGED","state":"TERMINAL","exit":0,"scope":{}}))
        r.write_json(cache/"qualifications"/label/"result.json",{"label":label,"leg":leg,"target":"x86","head":head,"before":before,"status":status,"identity":"PROVEN_CLEAN_AND_UNCHANGED","exit":0,"archive_sha256":sha256(saved.read_bytes()).hexdigest()})
        return saved
    b=proof("FOCUS-B","B")
    proof("FOCUS-A-EMPTY","A",status="NOT_REQUIRED")
    proof("WRONG-HEAD","B",head="x")
    proof("WRONG-SCOPE","B",select="tests/other.py")
    def admission(*labels): return q.install_focused_proof(frozen,before,pre,list(labels))
    with patch.object(r,"scope_plan",lambda *a,**kw:(["tests/required.py"] if a[2]=="B" else [],{})):
        check(set(admission("FOCUS-B"))=={"B"})
        check(set(admission("FOCUS-A-EMPTY","FOCUS-B"))=={"A","B"})
        refuses(admission,detail="proof for B")
        refuses(lambda:admission("WRONG-HEAD"),detail="same-head")
        refuses(lambda:admission("WRONG-SCOPE"),detail="missing tool-selected")
        refuses(lambda:admission("FOCUS-B","FOCUS-B"),detail="same-head")
        b.write_bytes(b.read_bytes()+b"changes")
        refuses(lambda:admission("FOCUS-B"),detail="archive changed")
    with patch.object(r,"scope_plan",lambda *a,**kw:(["tests/required.py"],{})):
        refuses(lambda:admission("FOCUS-A-EMPTY"),detail="not GREEN")
print(f"PASS {n} closed-case, receipt, terminal, archive, cleanup and admission assertions")

