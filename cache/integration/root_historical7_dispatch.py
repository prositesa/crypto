from pathlib import Path
import ast,hashlib,json,subprocess
from datetime import UTC,datetime
R=Path("C:/Users/NSDAA/CRYPTO")
W=R/".claude/worktrees/p5-native-reconciliation-runtime"
Q=R/".cache/p6-full-closure/native-execution-prerequisites-20261107/native-position-absence-preflight-v1/physical-pass-publisher-v1/system-v2-source-consumer-v1"
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def git(*args):return subprocess.check_output(["git","-C",str(W),*args]).decode("utf-8").strip()
assert git("rev-parse","HEAD")=="4404d385b7626f4adbb5afd451e0eca435496a08" and not git("status","--porcelain")
manifest=json.loads((Q/"HISTORICAL_4404_CURRENT.json").read_text(encoding="utf-8"))
assert git("rev-parse","HEAD^{tree}")==manifest["tree"]
for name,value in manifest["files"].items():assert sha(W/name)==value
packet=Q/"HISTORICAL_NEW7_NATIVE_SCOPE.json"
assert sha(packet)=="c40efaa2374c8d1973110f9317f4fdb1be9df6015d5dfdc08b826dd9c3994387"
scope=json.loads(packet.read_text(encoding="utf-8"))
for item in scope["nodes"]:
    tree=ast.parse((W/item["file"]).read_text(encoding="utf-8"))
    node=next(n for n in tree.body if getattr(n,"name",None)==item["node"])
    assert hashlib.sha256(ast.dump(node,include_attributes=False).encode()).hexdigest()==item["ast_sha256"]
    assert "request" not in item["parameter_names"]
selectors=(Q/"HISTORICAL_NEW7_SELECTORS.txt").read_text(encoding="utf-8").splitlines()
assert selectors==scope["selectors_in_order"] and len(selectors)==7
assert manifest["native_first"] not in selectors
assert json.loads((R/".cache/integration/receipts/ROOT-HISTORICAL-4404-ARM.json").read_text(encoding="utf-8"))["exit"]==0
stamp=datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC")
h=R/"docs/HANDOFF.md";old=h.read_text(encoding="utf-8")
line=f"ANSWER {stamp} TO RECON/UID/E11/CLAUDE/ROOT: START ONLY ROOT-HISTORICAL7-4404-ARM new7 expandedliteralcontrols under frozen4404/tree27d, packetc40efaa2/AST+filehashes/currentPGca0bd9 verified. OriginalfailedONE actual1PASS/CLEAN alreadyretained, no replay originalONE/old14. Operating40 terminal19PASS1fixtureFAIL/CLEAN, NEWfixtureonly7f8f60a5f fixed/currentPGnext; allproduct7bb unchanged, SAMEreviewpending. Recon actualB3+hostileplan9444236d received; no sourceedituntil7terminal/release, no fullvolume/default/phaseacceptance."
new=old.replace("## Now (current entries only)\n","## Now (current entries only)\n\n"+line+"\n",1)
lines=new.splitlines()
for i,s in enumerate(lines):
    if s.startswith("| P5 E13/E17 native reconciliation runtime |"):
        lines[i]="| P5 E13/E17 native reconciliation runtime | Recon SAME156 / Root native+review / win-naji | CURRENT originalhistorical4404failedONE nowactual1PASS/CLEAN148.95s; sourcePG159GREEN/CLEAN/ONEreview6496CLOSED0. New7 ROOT-HISTORICAL7-4404-ARM RUNNING onexact frozen4404 packetc40efaa2, no oldONE/14 replay. ActualB3consumer/hostileplan9444236d awaiting7terminal/release; original14bounded reused. Historical-only/crossboot/otherrecord/default/fullgates/merge/deploy/phase OPEN. |"
assert h.read_text(encoding="utf-8")==old
h.write_text("\n".join(lines)+"\n",encoding="utf-8",newline="\n")
subprocess.run(["git","add","docs/HANDOFF.md"],cwd=R,check=True)
subprocess.run(["git","commit","-m","Dispatch only new historical ownership controls"],cwd=R,check=True)
subprocess.run(["git","push","origin","HEAD"],cwd=R,check=True)
subprocess.run(["C:/Python314/python.exe","-I","-B","-X","utf8",str(R/"_wf/claude-85437152/run_with_receipt.py"),str(W),"ROOT-HISTORICAL7-4404-ARM","router-pytest","--leg","A","--label","ROOT-HISTORICAL7-4404-ARM","--","-x",*selectors],cwd=R,check=True)
