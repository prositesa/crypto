from pathlib import Path
import hashlib,json,subprocess
root=Path("C:/Users/NSDAA/CRYPTO");linux=Path("C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO");p5=root/".claude/worktrees/codex-p5-e1-vocabulary";e0=root/".claude/worktrees/codex-p5-e0-guardrails"
base=root/".cache/continuation-20261024";out=base/"phase5-continuation/venue-events-and-r12-v4-source-checkpoint";assert not out.exists();out.mkdir()
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def git(t,*a):return subprocess.check_output(["git","-c","core.fsmonitor=false",*a],cwd=t,text=True,encoding="utf-8").strip()
v=base/"phase5-continuation/E1-user-events-implementation/venue-events-candidate";q=base/"phase5-continuation/E0/r12-diagnostic-proposal/v4"
assert sha(v/"proof/source-ready.json")=="5a4e7e4428bf6c994e85735bcb03691d30274e0720e6cd626452d4fd1ca2193b";vr=json.loads((v/"proof/source-ready.json").read_text())
assert sha(q/"source-ready.json")=="65a13772239d9fddc603abb470cbe4e7e1a555a602b7de8e6181113e127ac220";rr=json.loads((q/"source-ready.json").read_text())
sources={p5:{r["path"]:(Path(r["candidate"]["path"]),r["before"]["sha256"],r["candidate"]["sha256"]) for r in vr["files"]},e0:{rr["path"]:(Path(rr["cache_source"]),rr["before_sha256"],rr["candidate_sha256"])}}
for t,files in sources.items():
 for n,(p,b,d) in files.items():assert sha(t/n)==b and sha(p)==d,n
for t in (p5,e0,root,linux):assert not git(t,"status","--porcelain"),str(t)
roots=[root,linux,p5,e0,root/".claude/worktrees/kimi-p6-chatgpt",root/".claude/worktrees/codex-kr6-public-foundation"]
assert all(sha(t/"AGENTS.md")=="1ae676d25cb839674c973aaa5a670a678f692e0f6eb07026800ab6928538a983" for t in roots)
claim={"status":"CLAIMED_COORDINATION_DOCUMENTATION_AFTER_SYNC","owner":"win-naji/Codex01a16a93 ROOT","path":"AGENTS.md","preimage":"1ae676d25cb839674c973aaa5a670a678f692e0f6eb07026800ab6928538a983","existing6roots":[str(t) for t in roots],"authority":"readme-answers.md893-907 existing USERdecision cancelsper-slicereviewblocking, ONE integratedbatchreviewbeforemerge stillrequired","scope":"Addexactpolicyclarification toexistingprogrammingrules only; no newuserdecision/productpolicy/approval/gatewaiver. ROOTapplyafterclaimsync; preserveallotherbytes."}
(out/"review-policy-agents-claim.json").write_text(json.dumps(claim,indent=2)+"\n",encoding="utf-8")
canonical=(root/"docs/HANDOFF.md").read_text();board=canonical.index("## Work board (");tab=canonical.index("| Task |",board);end=tab
for line in canonical[tab:].splitlines(keepends=True):
 if not line.startswith("|"):break
 end+=len(line)
prefix=canonical[:board]
a=prefix.index("- **VenueEvents exact2 CLAIMED");z=prefix.index("- **",a+4)
prefix=prefix[:a]+"""- **VenueEvents exact2 SOURCE-APPLIED on SAME PR15:** originalproposal97534/patch014625/
  ROOTindependentproposalpeer5657; claim5f954c53 released byteexactsync-stated551e8f1.
  MVready5a4e7e44 appliedproducerdfa4bcae/testd8ba78df. CRLFtransportoriginal retained;
  formatterASTexact and type-only new namespaceidentity usesvars(ports), no extraexport/cast/
  ignore. Ruffformat+coherentactualPR15shadow2PASS/326contextpins unchanged, initialRED59764
  retained. Old7realporttests/Read18/Write7/token/deadlines/capabilityoracles exact.
  Ordinarydef scopedAsyncIterator[originalUserEvent], no private-lifecycle/backend/reconcile/
  credentialIO. ActualNEXT onlynewABI1+directimportfence1, no133/56/SCOPE1replay. FinalONE
  integratedreviewdebt andE1mutations/fullgate remainOPEN; no micro-peer blocking.
""" +prefix[z:]
prefix=prefix.replace("  PreservebothoriginalREDs and newdiagnosticRED; no automaticretry/productfix/wholetypesGREEN.","""  V4ready65a13772/3fbbcc76 now SOURCE-APPLIED after ROOTread/staticproof: failure-only
  ASCIIJSON<=32KiB/validfixedoverflowmarker, heldmark/fee scalars, 359asserts/messages exact.
  No successIO or observer/clock/limits change. MVdelta review parallel, ONE finalbatch
  reviewdebt carried per user893-907; no per-slice blocking. NativeNEXT originalfailed2once
  onchangeddiagnostic source to expose operands, no automaticretry/productfix/wholetypesGREEN.""")
extra="""- **Review workflow clarification (existing USERdecision, readme-answers893-907):**
  per-slice independent-review BLOCKING is cancelled. Routine claimed-source fixes advance
  with their meaningful checks; carry independent-review debt into ONE integratedbatch
  before merge. Requiredgates/phaseacceptance/sourceidentity are unchanged. Existing small
  peer receipts remain valid evidence; no newly invented peer wait for every formatting fix.
  AGENTS.md exact1 coordinationclarification CLAIMED onexisting6branches, preimage1ae676d2,
  review-policy-agents-claim.json; source AFTERclaimsynchronization. No newuserdecision.
"""
prefix=prefix.replace("- **NEXT:**",extra+"- **NEXT:**",1)
prefix=prefix.replace("and advance claimedVenueEvents2 +failure-onlyR12V4 diagnostic; no successfulcohort replay.","and run appliedVenueEvents2 +failedR12diagnostic2 once; no successfulcohort replay.")
ls=prefix.splitlines()
for i,x in enumerate(ls):
 if x.startswith("- UserEvent ") or x.startswith("- نجحت ضوابط "):ls[i]="- \u0631\u0628\u0637 VenueEvents \u0648\u062a\u0634\u062e\u064a\u0635 R12 \u0627\u0644\u0645\u0643\u062a\u0645\u0644 \u0627\u0644\u0642\u064a\u0645 \u0637\u064f\u0628\u0642\u0627 \u0639\u0644\u0649 \u0641\u0631\u0639\u064a\u0647\u0645\u0627\u061b \u0627\u062e\u062a\u0628\u0627\u0631\u0627\u062a \u0627\u0644\u062c\u062f\u064a\u062f \u0648\u0627\u0644\u0645\u062a\u0623\u062b\u0631 \u0641\u0642\u0637 \u0647\u064a \u0627\u0644\u062a\u0627\u0644\u064a\u0629. \u0646\u062c\u0627\u062d\u0627\u062a UserEvent133 \u0648\u0636\u0648\u0627\u0628\u0637\u064756 \u0648\u0645\u0627\u0633\u062d \u0627\u0644\u0646\u0637\u0627\u0642 \u0645\u062d\u0641\u0648\u0638\u0629. \u0627\u0644\u0645\u0631\u0627\u062c\u0639\u0629 \u0627\u0644\u0646\u0647\u0627\u0626\u064a\u0629 \u0627\u0644\u0645\u062c\u0645\u0651\u0639\u0629 \u0645\u0637\u0644\u0648\u0628\u0629 \u0642\u0628\u0644 \u0627\u0644\u062f\u0645\u062c\u060c \u0648\u0627\u0644\u0625\u0635\u0644\u0627\u062d\u0627\u062a \u0627\u0644\u0635\u063a\u064a\u0631\u0629 \u062a\u062a\u0642\u062f\u0645 \u0628\u0641\u062d\u0648\u0635\u0647\u0627."
prefix="\n".join(ls)+"\n\n";rows=canonical[tab:end].splitlines()
states={
"P5 VenueEvents scoped iterator port":" SOURCE APPLIED ready5a4e/producerdfa4/testd8ba afterROOTproposalpeer5657/claimreleasedd551. Ruffformat/coherentactualshadowmypy2PASS326pins; old7tests/Read18Write7/deadlines unchanged; newnamespaceidentityvars exact/typefixRED59764retained. ActualnewABI1+importfence1NEXT only, no133/56/SCOPE1replay. ONEfinalbatchreview/E1mutations/fullgate OPEN. ",
"P5 E0 independent guardrail preparation":" V4SOURCE APPLIED ready65a1/candidate3fbb afterROOTread+AST359/static; failed2V3raw d991 retained. OnlyfailureASCIIJSON32KiB+heldfees/markscalars, no successIO/clock/predicatechange; MVdeltapeerparallel/no microblocking. TypeRED2OLDconsolef322 retained. NativeNEXT onlyoriginalfailed2oncelegA toexposeoperands; originalcauseUNKNOWN/fullE0stillRED. "
}
for task,state in states.items():
 ix=[i for i,x in enumerate(rows) if x.startswith("| "+task+" |")];assert len(ix)==1
 parts=rows[ix[0]].split("|");parts[3]=state;rows[ix[0]]="|".join(parts)
rows.insert(2,"| Per-slice review workflow rule clarification | win-naji; Codex01a16a93 ROOT coordination | CLAIMED AGENTS.md exact1/preimage1ae676d2 onexisting6branches, source AFTERclaimsync; documentalreadybinding893-907: no per-slicepeer blocking, ONE integratedbatchbeforemerge; gates/sourceidentity unchanged. No newuserdecision. |")
prepared=[]
for i,t in enumerate((p5,e0,root,linux)):
 p=t/"docs/HANDOFF.md";raw=p.read_bytes();text=raw.decode();(out/(str(i)+".HANDOFF.before.md")).write_bytes(raw)
 b=text.index("## Work board (");a=text.index("| Task |",b);z=a
 for line in text[a:].splitlines(keepends=True):
  if not line.startswith("|"):break
  z+=len(line)
 rs=list(rows);seen={x.split("|")[1].strip() for x in rows[2:]}
 for line in text[a:z].splitlines()[2:]:
  if line.split("|")[1].strip() not in seen:rs.append(line)
 new=prefix+canonical[board:tab]+"\n".join(rs)+"\n"+text[z:];assert sum(x.startswith("## Now (") for x in new.splitlines())==1
 prepared.append((t,p,raw,new))
for t,files in sources.items():
 for n,(p,b,d) in files.items():
  saved=out/("PR15" if t==p5 else "PR14")/n;saved.parent.mkdir(parents=True,exist_ok=True);saved.write_bytes((t/n).read_bytes());(t/n).write_bytes(p.read_bytes())
updates=[]
for t,p,raw,new in prepared:
 assert p.read_bytes()==raw;p.write_text(new,encoding="utf-8",newline="\n")
 paths=["docs/HANDOFF.md",*sources.get(t,{})]
 msg="feat: expose scoped native user event iteration protocol" if t==p5 else "test: emit bounded R12 operands only after native failure" if t==e0 else "docs: track applied events port and nonblocking repair workflow"
 for args in [("diff","--check","--",*paths),("add","--",*paths),("commit","-m",msg)]:subprocess.run(["git","-c","core.fsmonitor=false",*args],cwd=t,check=True)
 branch=git(t,"branch","--show-current");updates.append({"branch":branch,"head":git(t,"rev-parse","HEAD")})
 receipt={"updates":updates,"files":{str(t):{n:d for n,(_,_,d) in fs.items()} for t,fs in sources.items()},"native":"PENDING newVenue2/R12failed2once","review":"ONEfinalbatchrequired; per-sliceblockingcancelleduser893-907","agents_policy_claim":sha(out/"review-policy-agents-claim.json"),"L6gate":"20940unchangedb29"}
 (out/"receipt.json").write_text(json.dumps(receipt,indent=2)+"\n",encoding="utf-8")
 subprocess.run(["git","-c","core.fsmonitor=false","push","origin",branch],cwd=t,check=True)
print(json.dumps(receipt),flush=True)