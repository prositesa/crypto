from pathlib import Path
import hashlib,json,subprocess,re
root=Path("C:/Users/NSDAA/CRYPTO");linux=Path("C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO");p5=root/".claude/worktrees/codex-p5-e1-vocabulary";e0=root/".claude/worktrees/codex-p5-e0-guardrails"
base=root/".cache/continuation-20261024";out=base/"phase5-continuation/scope-v3-and-r12-source-checkpoint";assert not out.exists();out.mkdir()
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def git(t,*a):return subprocess.check_output(["git","-c","core.fsmonitor=false",*a],cwd=t,text=True,encoding="utf-8").strip()
def pin(p,s):assert sha(p)==s,str(p);return json.loads(p.read_text())
v=base/"phase5-continuation/E1-user-events-implementation/scope-and-events-candidate-v3"
pin(v/"proof/source-ready.json","d51530a0848fa33a8a7d0d4609a82b34abef7f76d862e06b98508a17d11f97ed")
pin(v/"proof/handoff-independent-review-v3.json","384b23072f38087950b9fa94ba1140bc0b10c966c8f95b32c74e740a9f782ecd")
q=base/"phase5-continuation/E0/r12-diagnostic-proposal/v3"
r=pin(q/"source-ready.json","5be2db8452668befa901d500f93d4735964e1b0b8ced77699ddcbf6e6f88fdc6")
pin(q/"mv14-independent-review.json","c602d9dfbdbcd228758c911529995bcae8adc0e77922c73c1bd5bd1ed97cffac")
p5sources={
"tests/architecture/rules/scope.py":("400c6d92c79e048ffeac975738bbaebc4a6f1d2c7c835522ecf1966d3d43242d","d1a49ec6dbb51ea9ac139c38e06330e251b98d8c6ff562eea3dba93081e549cb"),
"tests/architecture/test_tripwires.py":("3a7b1c8f18838665b4ccd74869a584bc40fb33d44e1632a20bfeb77398e80647","f6e8bad6e2dc8336c3a3a68b6996715696861fdd0bf228ad0d08e533fed74d02")}
e0sources={r["path"]:(r["before_sha256"],r["candidate_sha256"])}
for n,(before,after) in p5sources.items():assert sha(p5/n)==before and sha(v/"source"/n)==after,n
for n,(before,after) in e0sources.items():assert sha(e0/n)==before and sha(Path(r["candidate"]))==after,n
for n,d in {"src/trader_domain/user_events.py":"c46eb8157b2a8704a78098c7dca3af20e1d839ef38104fdd08e3d9c452ee53d3","tests/unit/execution/test_user_events.py":"a574dfb622efb1c80cb13c4bb8a85257a7606be5335ca74c180773107e88d6b8"}.items():assert sha(p5/n)==d
for t in (p5,e0,root,linux):assert not git(t,"status","--porcelain"),str(t)
canonical=(root/"docs/HANDOFF.md").read_text();board=canonical.index("## Work board (");tab=canonical.index("| Task |",board);end=tab
for line in canonical[tab:].splitlines(keepends=True):
 if not line.startswith("|"):break
 end+=len(line)
prefix=canonical[:board]
a=prefix.index("- **P5 UserEvent schema scope");z=prefix.index("- **",a+4)
prefix=prefix[:a]+"""- **P5 UserEvent schema exact2 SOURCE-APPLIED after independent review:** V1ready49d4479b
  retained REDpeer2d3460a4; V2ready50f26799/peer5262 retained sameclasshookissue. V3readyd51530a0/
  independenthandoffpeer384b2307 CLOSED; scope.py d1a49ec6 +tripwiresf6e8bad6 now applied.
  Exact3STREAM schema rows; old5TRADE/rawscanner/apply/unused/identity logic exact. Literal8pin,
  canonicalclass/base/stamp/8union/importbinding/exact4roles, narrowallSTREAMtable identity and
  import-timeclassheader/body/default/decorator/method-name frontier guard. Sixactualvalidator
  names pinned; oldvalidator bodies untouched; 45new controls forecast plus affectedoldmetadata
  controls NEXT actualnative. ProductionUserEventc46/a574 andnative133 unchanged/no replay.
  V1Ruffformat2/shadowmypy2 PASS, V2/V3changedtarget1 actualPR15coherent2shadow PASS; no package
  mirror/ignore/Any waiver. This is source acceptance, not native/fullE1 acceptance.
""" +prefix[z:]
a=prefix.index("- **PR14 R12 diagnostic");z=prefix.index("- **",a+4)
prefix=prefix[:a]+"""- **PR14 R12 diagnostic exact1 SOURCE-APPLIED:** existingV2eb93/candidate441fe334 sourcepeer
  14d13422 CLOSED; actualstaticRED4newRuff retained. V3ready5be2db84/candidate89f0f0b8/
  independentdeltaMVpeerc602d9df CLOSED; formatting/pureexception-labelblock extraction only,
  inversewholeV2AST exact. sys.exception remains originalcallback; exacttype/4literalallowlist/
  strcalls/heldcodefilter/finally/argv/clock/limits/successpredicates unchanged.
  Ruff/format1PASS; coherentactualPR14shadowmypy1 remains RED2OLDconsole78/79/rawf3226972,
  zero newcandidateerrors, no wholetypesGREEN claim. No crossbranchvaultport/typeignore.
  Claimd638 released byteexact actualsync-state83b35f6e/watch67up7/conflicts0;
  manual52800 terminalLOCK_BUSY, notsuccess. NativeNEXT only originalPAPERpublicgraph and
  explicitbook2nodes once onlegA. PASS meansnonreproductiononly; no originalcause/productfix.
""" +prefix[z:]
prefix=prefix.replace("and finish P5scopeV2 independentpeer after exactoldSTREAMoracle repair.","and run appliedP5metadata controls +originalR12diagnostic2once; no133replay.")
prefix=prefix.replace("  No productL7 apply/merge before required acceptance, no fake SCOPE waiver/router deploy.","  L7applymanifest1e859526 has24checkedactions/no overlap withL6repairs; no productL7 apply/merge before requiredacceptance orrouterdeploy.")
lines=prefix.splitlines()
for i,line in enumerate(lines):
 if line.startswith("- UserEvent "):lines[i]="- UserEvent \u0641\u064a \u0627\u0644\u062e\u0627\u0645\u0633\u0629:133\u0627\u062e\u062a\u0628\u0627\u0631\u064b\u0627 \u0645\u062d\u0641\u0648\u0638\u0629. \u0636\u0648\u0627\u0628\u0637 \u0646\u0637\u0627\u0642\u0647 \u0635\u064f\u062d\u062d\u062a \u0648\u0623\u064f\u063a\u0644\u0642\u062a \u0645\u0631\u0627\u062c\u0639\u062a\u0647\u0627 \u0648\u0637\u064f\u0628\u0642\u062a\u061b \u0627\u062e\u062a\u0628\u0627\u0631\u0627\u062a \u0627\u0644\u0636\u0648\u0627\u0628\u0637 \u0627\u0644\u062c\u062f\u064a\u062f\u0629 \u0648\u0627\u0644\u0645\u062a\u0623\u062b\u0631\u0629 \u0647\u064a \u0627\u0644\u062a\u0627\u0644\u064a\u0629. \u062a\u0634\u062e\u064a\u0635 R12 \u0627\u0644\u0645\u0631\u0627\u062c\u0639 \u0645\u0637\u0628\u0642 \u0641\u064a PR14\u061b \u0641\u062d\u0635 \u0627\u0644\u062d\u0627\u0644\u062a\u064a\u0646 \u0627\u0644\u0623\u0635\u0644\u064a\u062a\u064a\u0646 \u064a\u0644\u064a \u0630\u0644\u0643\u060c \u0648\u0627\u0644\u0645\u0631\u062d\u0644\u0629 \u0645\u0627 \u0632\u0627\u0644\u062a \u0645\u0641\u062a\u0648\u062d\u0629."
prefix="\n".join(lines)+"\n\n"
rows=canonical[tab:end].splitlines()
states={
"P5 UserEvent STREAM schema scope":" SOURCE APPLIED exact2 V3d515/independentpeer384bCLOSED afterV1twoissues/V2hookissue retained. scope d1a49ec6/tripwiresf6e8bad6; oldscanner/5TRADE/identity/oracles/producer133 exact. Ruffformat/coherentPR15shadowtypes PASS. Next actual45newstaticforecast+affectedoldcontrols only, no133replay/fullE1claim. ",
"P5 E0 independent guardrail preparation":" SOURCE APPLIED diagnostic1 V3ready5be2/candidate89f0/peerc602CLOSED afterV2eb93/peer14d1; RuffformatPASS. Shadowmypy RED2OLDconsole78/79/rawf322 no newcandidateerrors. OriginalfullE0RED2R12/raw4b1b retained; next original2failednodesoncelegA, PASSnonrepnotcauseproof. ",
"Linux L7 strict gate retirement":" CACHE SOURCE PEER CLOSED72b6/413ad; combined24applymanifest1e859526 verified allpreimagesbfa5, protectedL6repairdiffzerooverlap. Strict3 floor15800/nonledgeroracles/resources/slots/locks unchanged; noapply/native beforeL6acceptance. ",
"Linux-only runtime reconciliation (Windows remnants)":" ACTIVE PR18: recovery70/type51/ARM1321 qualifiedPASS; f713fullgateRED12samelegfindings/rawfc7740be/A+B35035P7F115skip. Sixcauses repairedqualified7+1. Correctedb29wholegateL6-REPAIRED-ACCEPTANCE RUNNING20940/all1301pins, toolsruff/format/23contracts/locksPASS/only4knownL7mypy. L7manifest24ready; no merge/router. "
}
for task,state in states.items():
 ix=[i for i,x in enumerate(rows) if x.startswith("| "+task+" |")];assert len(ix)==1,task
 parts=rows[ix[0]].split("|");parts[3]=state;rows[ix[0]]="|".join(parts)
prepared=[]
for i,t in enumerate((p5,e0,root,linux)):
 p=t/"docs/HANDOFF.md";raw=p.read_bytes();text=raw.decode();(out/(str(i)+".HANDOFF.before.md")).write_bytes(raw)
 b=text.index("## Work board (");a=text.index("| Task |",b);z=a
 for line in text[a:].splitlines(keepends=True):
  if not line.startswith("|"):break
  z+=len(line)
 currentrows=list(rows);seen={x.split("|")[1].strip() for x in rows[2:]}
 for line in text[a:z].splitlines()[2:]:
  if line.split("|")[1].strip() not in seen:currentrows.append(line)
 new=prefix+canonical[board:tab]+"\n".join(currentrows)+"\n"+text[z:]
 assert sum(x.startswith("## Now (") for x in new.splitlines())==1
 prepared.append((t,p,raw,new))
for t,sources in ((p5,p5sources),(e0,e0sources)):
 for n,(before,after) in sources.items():
  backup=out/("PR15" if t==p5 else "PR14")/n;backup.parent.mkdir(parents=True,exist_ok=True);backup.write_bytes((t/n).read_bytes())
  (t/n).write_bytes((v/"source"/n).read_bytes() if t==p5 else Path(r["candidate"]).read_bytes());assert sha(t/n)==after
updates=[]
for t,p,raw,new in prepared:
 assert p.read_bytes()==raw;p.write_text(new,encoding="utf-8",newline="\n")
 sourcepaths=list(p5sources) if t==p5 else list(e0sources) if t==e0 else []
 paths=["docs/HANDOFF.md",*sourcepaths]
 msg="feat: constrain UserEvent expiry grants to reviewed schema contexts" if t==p5 else "test: capture bounded native R12 failure evidence" if t==e0 else "docs: track reviewed Phase5 scope and diagnostic source application"
 for args in [("diff","--check","--",*paths),("add","--",*paths),("commit","-m",msg)]:subprocess.run(["git","-c","core.fsmonitor=false",*args],cwd=t,check=True)
 branch=git(t,"branch","--show-current");updates.append({"branch":branch,"head":git(t,"rev-parse","HEAD")})
 record={"updates":updates,"PR15files":p5sources,"PR14files":e0sources,"P5peer":"384b23072f38087950b9fa94ba1140bc0b10c966c8f95b32c74e740a9f782ecd","R12peer":"c602d9dfbdbcd228758c911529995bcae8adc0e77922c73c1bd5bd1ed97cffac","new_native":"PENDING P5metadataonly/R12original2onceA","P5native133":"retainedunchanged/no replay","L6gate":"RUNNING20940/pinnedb29unchanged","manual52800":"LOCK_BUSY"}
 (out/"receipt.json").write_text(json.dumps(record,indent=2)+"\n",encoding="utf-8")
 subprocess.run(["git","-c","core.fsmonitor=false","push","origin",branch],cwd=t,check=True)
print(json.dumps(record),flush=True)