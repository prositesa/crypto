import ast,hashlib,json,os,subprocess
from pathlib import Path
R=Path("C:/Users/NSDAA/CRYPTO");W=R/".claude/worktrees/p5-native-paper-system-settings"
Q=R/".cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/machine-journal-v1/economic-operation-v1/system-leverage-producer-v1"
BASE="126c0e60afbddc9a623cf4ce74e5eef64cbe4eaf"
FILES=["src/trader/risk/engine.py","src/trader/risk/native_paper.py","src/trader/sys/service/paper_financial_source.py","src/trader/sys/service/paper_order_records.py","tests/unit/service/test_native_paper_system_settings.py"]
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
            assert "request" not in ast.literal_eval(n.args[0]).replace(" ","").split(",")
    return out
allowed={"RiskEngine.read_paper_setting_inputs","_read_native_paper_setting_inputs","_complete_native_paper_journal_issuer","NativePaperFinancialSource.submit_economic",
"NativePaperOrderRecords.begin_settings","NativePaperOrderRecords.enter_system","NativePaperOrderRecords.reserve_async","NativePaperOrderRecords.never_sent_async","NativePaperOrderRecords.leave","NativePaperOrderRecords.claim_sent_async","_system_capture_current","_finish_system_capture"}
assert run("git","rev-parse","HEAD").decode().strip()==BASE
proof={"grade":"NON_SEND_RECOVERY_SOURCE_WIP_PENDING_UID_ORIGIN_SUPPLIER_NOT_READY","base":BASE,"native":0,"modules":[],"statics":[],"open":["ordinary integrate UID7bf verified-origin helper then append fixed existing issuer economic role","genuine normal P4 setting/outcome+CREATED/SENT/OUTCOME/repeated recovery+purpose tamper native controls","currentPG/integratedreview/default/finaltrain"],"own35_native":"ALLUNRUN"}
for rel in FILES:
    old=run("git","show",f"{BASE}:{rel}");raw=(W/rel).read_bytes();b,a=nodes(old),nodes(raw)
    changed=[n for n in b if b[n]!=a.get(n)]
    assert set(changed)<=allowed,(rel,changed)
    proof["modules"].append({"path":rel,"sha256":hashlib.sha256(raw).hexdigest(),"changed_old":changed,"unchanged_old_byte_ast":len(b)-len(changed),"new":sorted(set(a)-set(b))})
assert not run("git","diff","--name-only",BASE,"--","src/trader/store","src/trader_domain")
env=dict(os.environ,MYPYPATH=str(W/"src"))
for label,args in [("ruff",[str(R/".venv/Scripts/ruff.exe"),"check",*FILES]),("format",[str(R/".venv/Scripts/ruff.exe"),"format","--check",*FILES]),("mypy",[str(R/".venv/Scripts/mypy.exe"),*FILES,"--follow-imports=silent"])]:
    raw=run(*args,env=env);p=Q/f"RECOVERY_{label}.log";p.write_bytes(raw);proof["statics"].append({"argv":args,"exit":0,"path":str(p),"sha256":hashlib.sha256(raw).hexdigest()})
p=W/"docs/HANDOFF.md";text=p.read_text(encoding="utf-8")
line=next(x for x in text.splitlines() if x.startswith("E11 NATIVE PAPER SYSTEM SOURCE WIP:"))
new="E11 NATIVE PAPER SYSTEM SOURCE WIP: /root/e11_takeover / Root01a187fc / win-naji; actual normalflowb650 +finite issuedcompletion126c retained (own35 nativeALLUNRUN inclnewrealport donorzero). Non-SEND recovery authored: fresh original actor/ledger/Engine registration plus private actual recovery-lease witness; boolean changes cannot permit reserve/claim; existing original ExecEngine unchanged. Only actual stored verified setting origin read via existing Paper Writer under ONE report horizon can form RESTART_NO_TX2 O2; Source/currentmachine/root/Task checks before/after read, physical capture/finish independent observer expiry. SENT/OUTCOME cannot resend; unresolved CREATED/SENT setting blocks fresh setting/PRIMARY economic handoff. Public Risk read refusal type preserved at exact defining guard (not Source errors). Ruff/format/mypy5GREEN; actual Domain/UIDStore untouched. NEXT ordinary UID7bf origin supplier+genuineMANUALtest integration preservingallstages, append fixedhelper to existing issuer.economic only after itexists, then genuine approval/OUTCOME/recovery/hostile/currentPG/ONEreview/native/default/fullfinaltrain. StillSOURCE_WIP/notready; no actualpositive claimed. Q RECOVERY_SOURCE_WIP.json."
text=text.replace(line,new,1)
row=next(x for x in text.splitlines() if x.startswith("| P5 native PAPER SYSTEM setting producer |"))
text=text.replace(row,"| P5 native PAPER SYSTEM setting producer | E11 coordinator/actor/Source/Risk; UIDStore2+genuineMANUAL tests; Rootreview/native | Normalflowb650/role126c retained; genuine non-SEND recovery purpose+offloop stored-origin O2 authored static5GREEN, fixed UID7bf helper incoming. Own35controls ALLUNRUN. Genuinepositive/recovery/hostile/currentPG/review/native/default OPEN, no Ready FOR FINAL TRAIN. |",1)
line=next(x for x in text.splitlines() if x.startswith("- E11:"))
text=text.replace(line,"- E11: مسار إعداد الرافعة ونتيجته الدائمة مكتوب، وأُضيفت الاستعادة من السجل الأصلي دون إعادة إرسال SENT. فحوص المصدر المحدودة ناجحة؛ يجري دمج قارئ السجل واختبار P4 الحقيقي من UID، ثم الفحص والمراجعة. لا جاهزية أو قبول تشغيلي نهائي بعد.",1)
p.write_text(text,encoding="utf-8",newline="\n")
ag=W/"AGENTS.md";ag.write_text(ag.read_text(encoding="utf-8")+"\nA recovery boolean never creates an actor role: keep original issued recovery\nTask/lease provenance separate from send custody and refuse reserve/claim even\nif flags are tampered. Read actual stored origin on the original Writer under\none captured deadline; only RESTART_NO_TX2 can consume it, never reconstructed P4.\n",encoding="utf-8",newline="\n")
run("git","add",*FILES,"docs/HANDOFF.md","AGENTS.md");run("git","diff","--cached","--check")
run("git","commit","-m","WIP bind non-send SYSTEM recovery to original actor and stored origin")
proof["head"]=run("git","rev-parse","HEAD").decode().strip();run("git","push","origin","codex/p5-native-paper-system-settings")
raw=(json.dumps(proof,indent=2)+"\n").encode();(Q/"RECOVERY_SOURCE_WIP.json").write_bytes(raw)
assert not run("git","status","--porcelain")
print(json.dumps({"head":proof["head"],"proof_sha256":hashlib.sha256(raw).hexdigest()}))

