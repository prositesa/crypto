from pathlib import Path
import ast,hashlib,json,subprocess
from datetime import UTC,datetime
R=Path("C:/Users/NSDAA/CRYPTO");W=R/".claude/worktrees/p5-paper-primary-journal"
Q=R/".cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/machine-journal-v1"
head="419a7396a30ed6ad2540e0ad1bef44ea995e05c4"
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def git(*a):return subprocess.check_output(["git","-C",str(W),*a]).decode("utf-8").strip()
assert git("rev-parse","HEAD")==head and not git("status","--porcelain")
p=Q/"JOURNAL_CHAIN_SOURCE_CHECKPOINT.json";assert sha(p)=="8f0a3f08379233b2350318ebcfd1061007323dcfdd575c17c995d6751496b594"
proof=json.loads(p.read_text(encoding="utf-8"))
for name,value in proof["sources"].items():assert sha(W/name)==value
pgp=Q/("PREGATE_"+head+"_RECEIPT.json");assert sha(pgp)=="8c59e33321007f7adac9215fd85ffbfa4257fa2877cd82912dbbdb6ac45726fd"
pg=json.loads(pgp.read_text(encoding="utf-8"));assert pg["returncode"]==0 and pg["clean_after"] and pg["head_before"]==pg["head_after"]==head
assert sha(Path(pg["tool"]))==pg["tool_sha256"] and sha(Path(pg["log"]))==pg["log_sha256"]
assert "PREGATE GREEN" in Path(pg["log"]).read_text(encoding="utf-8")
subject="tests/unit/risk/test_native_paper_journal_kernel.py";tree=ast.parse((W/subject).read_text(encoding="utf-8"))
selectors=[x["selector"] for x in proof["literal_scope"] if x["selector"].startswith(subject+"::")]
assert sum(x["literal_cases"] for x in proof["literal_scope"] if x["selector"].startswith(subject+"::"))==6
for sel in selectors:
    name=sel.split("::")[1];node=next(n for n in tree.body if getattr(n,"name",None)==name)
    for d in node.decorator_list:
        if isinstance(d,ast.Call) and d.args and isinstance(d.args[0],ast.Constant):
            if isinstance(d.args[0].value,str):assert "request" not in d.args[0].value.split(",")
review={"grade":"CLOSED0_MODEL_SOURCE_ONLY_NOT_COMPLETE_JOURNAL_REVIEW","head":head,"reviewer":"Root nonauthor","scope":"Whole new MODEL module and pure prepare_native_paper_journal, original O2 causal helper/transitive lifecycle/confirm_terminal, graph.check_journal_step, distinct unchanged-risk result shape. All are DATA/derive/replay, not native issuance or operational authority.","checks":["Actual original E2 apply_evidence for TX2/O2, no financial STEP for TX2","O2 original _transition -> lifecycle_transition -> confirm_terminal -> _apply and _lifecycle_unit; no copied numerical terminal algorithm","Original cause/note/key/spec.trade_ref/reservation/fill-conflict join qualified by38161479","Model positive unchanged TX2 and O2/Sent-less release plus replay and mismatched body/parent/STEP negatives meaningful","Literal6/no reserved request/current seven blobs and PG171 source/tool/log identity verified"],"remaining":"Full actor/loan/Store JOURNAL FULL/observer-loss/cleanup/batch review continues; native8/genuine approved ENTRY/ACK/fill/TWAP/default/fullphase OPEN. This review cannot be used as full independent merge review."}
rp=Q/"ROOT_JOURNAL_MODEL_SOURCE_REVIEW.json";rp.write_text(json.dumps(review,indent=2)+"\n",encoding="utf-8",newline="\n")
h=R/"docs/HANDOFF.md";old=h.read_text(encoding="utf-8");stamp=datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC")
line=f"ANSWER {stamp} TO UID/RECON/E11/CLAUDE/ROOT: START ONLY ROOT-JOURNAL-MODEL6-419-ARM new pure MODEL6 on exactclean419/all7hashes. Root bounded model-source review CLOSED0_MODEL_ONLY, ROOT_JOURNAL_MODEL_SOURCE_REVIEW SHA{sha(rp)}, originalE2/terminal/lifecycle math and crossedreplay confirmed. ActualPG171GREEN/CLEAN8c59e333 verified; prior UID dirty-after concern withdrawn by actualidentity d129 (no inventedRED/re-PG). No actor/physicalJOURNAL/approvedENTRY acceptance from MODEL. Keep419 frozen through terminal; then ordinary qualified READ1b4+Operating0d6 suppliers/currentinput delta before native8/genuine factory. Recon9a9 fixture-only shallow repair PG39786 running, E11 actualStorehealth source active, Claude SI9 key-owner ACK a17c8d43/sourceW1-W4 released. Full5/6/default/fullgate/merge/deploy OPEN."
text=old.replace("## Now (current entries only)\n","## Now (current entries only)\n\n"+line+"\n",1);ls=text.splitlines()
for i,s in enumerate(ls):
    if s.startswith("| Native PAPER actual admission and actor |"):
        ls[i]="| Native PAPER actual admission and actor | UID Journal author / Root admission+consumer+review+native / win-naji; SAME PR164 | Actual JOURNAL source419/7files static7 and currentPG171GREEN/CLEAN; identity concern corrected d129, no actual dirty-after. MODEL6 new Root native RUNNING, only pure E2/O2/replay scope; full integrated actor/loan/physical review continues and native8/genuine positives unrun. Qualified admission/publication/READ44 retained, qualified READ7/Operating40 suppliers ordinary union next. ApprovedENTRY/ACK-fill/TWAP/O2/restart/default/fullgate/merge/deploy/phase OPEN. |"
assert h.read_text(encoding="utf-8")==old;h.write_text("\n".join(ls)+"\n",encoding="utf-8",newline="\n")
subprocess.run(["git","add","docs/HANDOFF.md"],cwd=R,check=True);subprocess.run(["git","commit","-m","Qualify actual journal model scope and dispatch six new controls"],cwd=R,check=True);subprocess.run(["git","push","origin","HEAD"],cwd=R,check=True)
subprocess.run(["C:/Python314/python.exe","-I","-B","-X","utf8",str(R/"_wf/claude-85437152/run_with_receipt.py"),str(W),"ROOT-JOURNAL-MODEL6-419-ARM","router-pytest","--leg","A","--label","ROOT-JOURNAL-MODEL6-419-ARM","--","-x",*selectors],cwd=R,check=True)
