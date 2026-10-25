from pathlib import Path
import hashlib,json,subprocess,ast,re
root=Path("C:/Users/NSDAA/CRYPTO");linux=Path("C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO");p5=root/".claude/worktrees/codex-p5-e1-vocabulary"
base=root/".cache/continuation-20261024";b=base/"linux-runtime-reconciliation";out=b/"l6-note-literal-source-checkpoint";assert not out.exists();out.mkdir()
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def git(t,*args):return subprocess.check_output(["git","-c","core.fsmonitor=false",*args],cwd=t,text=True,encoding="utf-8").strip()
def pin(p,s):assert sha(p)==s,str(p);return json.loads(p.read_text())
ready=pin(b/"l6-924-copy-note-v2/source-ready.json","4c5063a8f17a40aecf2364a333ec30c20bb0dfca3b90f34121b4cdc1d651f4b7")
pin(b/"l6-924-copy-note-v2/mv14-independent-review.json","0e299e7f62d6e11006760a05471fe7380323d5a31c3494a45cacb20b2c33ec88")
n=ready["path"];src=Path(ready["candidate"]);assert sha(src)==ready["sha256"];assert sha(linux/n)==ready["before_sha256"]
assert git(linux,"rev-parse","HEAD")=="59e0dfe0ae1bb0bc02d0f6a7feab10701839d8ef"
for t in (linux,root,p5):assert not git(t,"status","--porcelain"),str(t)
static=json.loads((base/"linux-archives/L6-924-FOLLOWUP-SOURCE/L6-924-STATIC8/result.json").read_text());assert static["exit"]==1 and static["source_unchanged"]
paper=json.loads((base/"linux-archives/L6-924-FOLLOWUP-SOURCE/L6-PAPER-DIAGNOSTIC-A/result.json").read_text());assert paper["exit"]==0 and paper["source_unchanged"]
types=json.loads((b/"l6-924-followups-source-checkpoint/actual-worktree-mypy.json").read_text());assert types["exit"]==0 and types["source51_unchanged"]
prepared=[]
for i,t in enumerate((linux,root,p5)):
 p=t/"docs/HANDOFF.md";raw=p.read_bytes();text=raw.decode();(out/(str(i)+".HANDOFF.before.md")).write_bytes(raw)
 a=text.index("## Now (");z=text.index("## Work board (",a);now=text[a:z]
 now=now.replace("fresh actualWT49 NEXT.","actualWT49 f713 is GREEN below;")
 now=now.replace("  Old924A/B gate continues naturally; ARM1278on924 is valid pre-repair proof, not acceptance","  Old924A/B gate is terminal RED below; ARM1278on924 is valid pre-repair proof, not acceptance")
 now=now.replace("  NativeA/B still RUNNING; ARM finished1278PASS as above. Tools alone is not full acceptance.","  NativeA/B finished RED below; ARM1278PASS is historical pre-recovery. Tools alone is not full acceptance.")
 now=now.replace("  encryptedRSA integration proof. Native gate/ARM execution NEXT, no acceptance yet.","  encryptedRSA integration proof. ARM1321 on recovery source PASS below; fullL6 gate remains open.")
 now=now.replace("  c46eb815/a574dfb6 frozen/static/peer,133expected/native0; STREAM78c4b21f/VenueEvents97534bb0","  c46eb815/a574dfb6 committed971245/native133PASS below; STREAM78c4b21f/VenueEvents97534bb0")
 now=now.replace("  Next6failed+directlyaffectednote/GLreverse controls only; originalSIMULATIONA diagnostic once.","""  Actual59e STATIC8 finished7PASS/1FAIL/all1301pins, raw39ee96985080786ea311b2468c39002e816de2719ca704ac6d9285773875f25f.
  Only publicSAFE09 note lacks literal-----BEGIN. NOTEvalue-onlyV2 ready4c5063a8/peer0e299e7f
  now SOURCE-APPLIED5009a9e7: spell -----BEGIN/-----END; wholemoduleAST exceptvalue exact.
  Native NEXT only that failed public-note node; seven passes retained, no test weakening.
  ActualWT51 on59e GREEN/all51pins/raw918734ea957dd4753b8d4ca0aba97793773f2fcb1fa479a6e2953922f26612f8.
  Retain51/ARM1321 with explicit NOTEdata-only delta qualification; no repeat or newbyte credit.
  OriginalSIMULATION/A diagnostic once PASS/all1301pins/raw178825fca580cef9033cd7775c64f11dfc17fac89acf2b66fc84db2dbd2111dd:
  NONREPRODUCTION ONLY, no causal product fix or oldfailure erasure. Failure-only diagnostic remains.""")
 now=now.replace("  SAFE09 safeguard removal. Native next only failed/directlyaffected scope, no oldpasses replay.","  SAFE09 safeguard removal. Only failed public-note node remains in this deterministic scope.")
 now=re.sub(r"- \*\*NEXT:\*\*.*?(?=\n\n|\Z)","""- **NEXT:** run only repaired publicSAFE09 node, collect running f713 full-gate disposition,
  and review P5 scope2 candidate when frozen. L7legacy21+guardV2+docsV3/strict3 peers CLOSED
  in cache; no reauthoring. Preserve70/51/ARM1321/UserEvent133 and all earlier valid passes.
  No productL7 apply/merge before required acceptance, no fake SCOPE waiver/router deploy.""",now,flags=re.S)
 text=text[:a]+now+text[z:]
 lines=text.splitlines()
 summary=next(i for i,x in enumerate(lines) if x.startswith("- تصحيح المعلومات مدموج PR17."))
 lines[summary]="- PR17 مدموج. في PR18 أُصلحت الاستعادة وإعادة التهيئة:70حالة ناجحة، وفحص الأنواع51ملفًا بلا أخطاء، وARM1321بلا تخطٍ. البوابة القديمة RED؛ فحص إصلاحاتها7نجاح وحالة نصية واحدة صُححت بعد المراجعة وتنتظر التحقق. حالة PAPER لم تُعد الظهور في التشخيص، وسببها القديم غير مثبت. البوابة الكاملة للمصدر السابق ما زالت جارية؛ لا دمج قبل قبول المصدر النهائي."
 states={
 "Linux L6 924 deterministic integration failures":" ACTUAL59e STATIC8 7PASS1FAIL/raw39ee/all1301pins. Only publicSAFE09 missing-----BEGIN; NOTEvalueV2ready4c5063a8/independentpeer0e299e7f SOURCE-APPLIED5009a9e7, allfunctions/tests exact. Next ONLY failedpublicnode; seven passes/type51 retainedwithdata-onlyqualification. No fullgateGREEN. ",
 "Linux L6 paper SIMULATION diagnostic":" ACTUAL originalSIMULATION/A1PASS59e/all1301pins/raw178825fc NONREPRODUCTIONONLY. Failure-onlydiagnostic1a050bd1d retained/readya66d/ROOTpeere761; originalCALC_FAILURE causeUNKNOWN. No product/clock/risklimitchange or autoretry. ",
 "Linux L6 restore human confirmation":" BOUNDED70PASSd7/rawfac04f7f +actual49GREENf713/b1fdd841 +current51GREEN59e/918734ea +ARM1321PASSf713/610a50c0. CLIbd38/peera1d7 exactRESTORE/REPLACE,70oldasserts retained. Fullgate14717 stillrunning onf713; no merge beforecorrectsourceacceptance. ",
 "Linux L6 lost-key replacement archive":" BOUNDED owner43within70PASSd7/fac04f7f incl6SIGKILL; typeV23886/a32c peerb521 applied; actual51GREEN59e/918734ea +ARM1321PASSf713/610a50c0. Old32kernels/create exact. Fullgate14717pending; no70/ARMreplay. ",
 "Linux-only runtime reconciliation (Windows remnants)":" ACTIVE PR18: recovery70PASS/type51GREEN59e/ARM1321PASSf713. Old924RED13newlegfindings retained; followupSTATIC8 7PASS1FAIL, reviewedNOTE5009 applied/failedpublic1NEXT. PAPER A1PASS NONREPRODUCTIONONLY, originalcauseUNKNOWN. Fullf713gate14717 running; L7sourcepeersCLOSEDcacheonly/routerDEFERRED. "
 }
 for task,state in states.items():
  inds=[j for j,x in enumerate(lines) if x.startswith("| "+task+" |")];assert len(inds)==1,task
  parts=lines[inds[0]].split("|");parts[3]=state;lines[inds[0]]="|".join(parts)
 text="\n".join(lines)+"\n";assert sum(x.startswith("## Now (") for x in lines)==1
 prepared.append((t,p,raw,text))
for t,p,raw,text in prepared:assert p.read_bytes()==raw
(out/"commands.before.py").write_bytes((linux/n).read_bytes());(linux/n).write_bytes(src.read_bytes())
updates=[]
for t,p,raw,text in prepared:
 assert p.read_bytes()==raw;p.write_text(text,encoding="utf-8",newline="\n")
 paths=["docs/HANDOFF.md",n] if t==linux else ["docs/HANDOFF.md"]
 for args in [("diff","--check","--",*paths),("add","--",*paths),("commit","-m","fix: retain exact PEM delimiters in public key copy guidance")]:
  subprocess.run(["git","-c","core.fsmonitor=false",*args],cwd=t,check=True)
 branch=git(t,"branch","--show-current");updates.append({"branch":branch,"head":git(t,"rev-parse","HEAD")})
 receipt={"updates":updates,"file":n,"before":ready["before_sha256"],"after":ready["sha256"],"independentpeer":"0e299e7f62d6e11006760a05471fe7380323d5a31c3494a45cacb20b2c33ec88","STATIC8":static,"PAPER_A1":paper,"type51":types,"new_native":"PENDING originalfailedpublicnodeONLY"}
 (out/"receipt.json").write_text(json.dumps(receipt,indent=2)+"\n",encoding="utf-8")
 subprocess.run(["git","-c","core.fsmonitor=false","push","origin",branch],cwd=t,check=True)
print(json.dumps(receipt),flush=True)