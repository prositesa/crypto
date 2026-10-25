from pathlib import Path
import hashlib,json,subprocess
root=Path("C:/Users/NSDAA/CRYPTO");linux=Path("C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO");p5=root/".claude/worktrees/codex-p5-e1-vocabulary"
base=root/".cache/continuation-20261024";out=base/"linux-runtime-reconciliation/l6-recovery-gate-terminal-checkpoint";assert not out.exists();out.mkdir()
def git(t,*a):return subprocess.check_output(["git","-c","core.fsmonitor=false",*a],cwd=t,text=True,encoding="utf-8").strip()
r=json.loads((base/"linux-archives/L6-RECOVERY-FINAL-SOURCE/gate-L6-RECOVERY-FINAL-result.json").read_text());assert r["exit"]==1 and r["source_unchanged"] and r["log_sha256"]=="fc7740bea8dddd9d3a259a68464db6d9e946dfb5bdb5ebcdc220aa31f058cde2"
s=json.loads((base/"linux-archives/L6-RECOVERY-FINAL-SOURCE/source/.cache/linux-gate/L6-RECOVERY-FINAL/run-0001/summary.json").read_text());assert len(s["findings"])==12
for leg in ("pytest-A","pytest-B"):assert s["counts"][leg]=={"failed":7,"passed":35035,"skipped":115}
p5ready=base/"phase5-continuation/E1-user-events-implementation/scope-and-events-candidate/proof/source-ready.json";assert hashlib.sha256(p5ready.read_bytes()).hexdigest()=="49d4479b15e9d12d3d487c1b11ac3ef0eb52e3563c1ac097906746d60e3849ab"
updates=[]
for i,t in enumerate((linux,root,p5)):
 assert not git(t,"status","--porcelain");p=t/"docs/HANDOFF.md";raw=p.read_bytes();text=raw.decode();(out/(str(i)+".before.md")).write_bytes(raw)
 text=text.replace("البوابة الكاملة للمصدر السابق ما زالت جارية؛ لا دمج قبل قبول المصدر النهائي.","انتهت بوابة المصدر السابق RED بالستة نفسها، دون فشل جديد في الاستعادة؛ التالي بوابة قبول المصدر المصحح، بلا دمج قبل نجاحها.")
 a=text.index("## Now (");z=text.index("## Work board (",a);now=text[a:z]
 now=now.replace("**Final repaired-source authoritative checks RUNNING:**","**Recovery-source authoritative checks TERMINAL RED; six fixes proved separately:**")
 now=now.replace("  Newf713gate is stillrunning and contains these unchanged six deterministic forms; no\n  restart/stop, and its verdict cannot be presumedGREEN.","""  f713 gate TERMINAL RED/all1301pins: A35035PASS7FAIL/B35035PASS7FAIL,115knownskips each.
  Rawfc7740bea8dddd9d3a259a68464db6d9e946dfb5bdb5ebcdc220aa31f058cde2.
  Exactly12newlegfindings are those same six deterministic nodes, now repaired/proved below.
  No new recovery failure; original PAPER anomaly did not recur, which is NOT a cause proof.
  Session14717 consumed. PreserveRED/allpasses; no ledgerwaiver or imaginaryGREEN.
  Required correct-source whole gate L6-REPAIRED-ACCEPTANCE NEXT on existingb29 pinnedarchive
  L6-NOTE-LITERAL-SOURCE/all1301pins/ZIP2c901cef: all executable fixes sourcepeerclosed,
  changed-causes bounded7+1 proved and actual51GREEN. This required gate is justified by those
  repaired failures, with unchanged official profiles/limits. Do not duplicate after launch.""")
 now=now.replace("Candidate authored/statics in progress; not tracked-applied.","Candidate49d4479b FROZEN/Ruffformat2+shadowmypy2PASS; independenthandoffpeer BLOCKED one\n  oldKraken-only STREAM oracle must admit exactpinnedP5rows without widening. KR4V2 repairing\n  in cache; preserveV1/oldoracles, no trackedapply/native or UserEvent133replay.")
 now=now.replace("retain repaired publicSAFE09 PASS and collect running f713 full-gate disposition,","run required corrected-source gate once on immutableb29, retain originalf713RED,")
 now=now.replace("and review P5 scope2 candidate when frozen.","and finish P5scopeV2 independentpeer after exactoldSTREAMoracle repair.")
 text=text[:a]+now+text[z:]
 lines=text.splitlines()
 states={
 "Linux-only runtime reconciliation (Windows remnants)":" ACTIVE PR18: recovery70PASS/type51GREEN59e/ARM1321PASSf713. f713fullgateTERMINALRED12samelegfindings/A+B35035P7F115skip/rawfc7740be/all1301pins; no newrecoveryfail/PAPERnonrepnotcauseproof. Sixcauses repairedqualified7+1. NEXT requiredwholegateL6-REPAIRED-ACCEPTANCE onb29immutablearchive; L7cacheclosed/routerDEFERRED. ",
 "P5 UserEvent STREAM schema scope":" V1FROZEN49d4479b/Ruffformat2+shadowmypy2PASS; independenthandoffpeer BLOCKED unchangedKraken-onlySTREAMtableoracle necessarilyfails3newrows. KR4V2exactidentityrepairin cache; oldrows/scanner/oraclespreserved, handoffpeerthenROOTapply. Claimreleasedf7576e00; no133replay/runtimecredentialcapability/VenueEvents/fullE1claim. "
 }
 for task,state in states.items():
  inds=[j for j,x in enumerate(lines) if x.startswith("| "+task+" |")];assert len(inds)==1
  parts=lines[inds[0]].split("|");parts[3]=state;lines[inds[0]]="|".join(parts)
 text="\n".join(lines)+"\n";assert p.read_bytes()==raw;p.write_text(text,encoding="utf-8",newline="\n")
 for args in [("diff","--check","--","docs/HANDOFF.md"),("add","--","docs/HANDOFF.md"),("commit","-m","docs: record terminal recovery gate and repaired-source acceptance scope")]:subprocess.run(["git","-c","core.fsmonitor=false",*args],cwd=t,check=True)
 branch=git(t,"branch","--show-current");updates.append({"branch":branch,"head":git(t,"rev-parse","HEAD")})
 (out/"receipt.json").write_text(json.dumps({"updates":updates,"f713_gate":r,"counts":s["counts"],"findings":s["findings"],"nextgate":{"source":"b29c9524d3b033c7f9d89d9656b10f8a2b034eee","archive":"L6-NOTE-LITERAL-SOURCE","label":"L6-REPAIRED-ACCEPTANCE","reason":"Six actualfailedcausesreviewedandboundedproved; requiredwholegateonchangedsource","status":"NOT_STARTED"}},indent=2)+"\n",encoding="utf-8")
 subprocess.run(["git","-c","core.fsmonitor=false","push","origin",branch],cwd=t,check=True)
print(json.dumps({"updates":updates,"gate":"f713 terminalRED12; correctedb29 requiredgateNEXT","native14717":"consumed"}),flush=True)