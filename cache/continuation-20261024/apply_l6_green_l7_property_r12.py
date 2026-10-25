from pathlib import Path
import hashlib,json,subprocess,re
root=Path("C:/Users/NSDAA/CRYPTO");linux=Path("C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO");p5=root/".claude/worktrees/codex-p5-e1-vocabulary";e0=root/".claude/worktrees/codex-p5-e0-guardrails"
base=root/".cache/continuation-20261024";out=base/"l6-green-l7-and-p5-source-checkpoint";assert not out.exists();out.mkdir()
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def git(t,*a):return subprocess.check_output(["git","-c","core.fsmonitor=false",*a],cwd=t,text=True,encoding="utf-8").strip()
gate=json.loads((base/"linux-archives/L6-NOTE-LITERAL-SOURCE/gate-L6-REPAIRED-ACCEPTANCE-result.json").read_text());assert gate["exit"]==0 and gate["source_unchanged"] and gate["log_sha256"]=="dee4dc9faffc3c77d5ddb3bf19ae1234624dd2707c8bc090e88281c75330ce1c"
summary=json.loads((base/"linux-archives/L6-NOTE-LITERAL-SOURCE/source/.cache/linux-gate/L6-REPAIRED-ACCEPTANCE/run-0001/summary.json").read_text());assert summary["verdict"]=="GREEN" and not summary["findings"]
manifest=base/"linux-runtime-reconciliation/l7-apply-precondition/merged-apply-manifest.json";assert sha(manifest)=="1e8595262921b51680db730795885efcbe8ed962bdb9a1fa3812df9b1baaa74c";m=json.loads(manifest.read_text());actions=m["actions"];assert len(actions)==24
files={}
for r in actions:
 n=r["path"];target=(linux/n).resolve();assert target.is_relative_to(linux.resolve()) and str(target)==str(Path(r["target_absolute"]).resolve())
 if r["action"]=="ADD":assert not target.exists() and r["expected_current_sha256"] is None
 else:assert target.is_file() and sha(target)==r["expected_current_sha256"],n
 if r["action"]!="DELETE":assert sha(Path(r["candidate_source"]))==r["candidate_sha256"],n
 files[n]=(None if r["action"]=="DELETE" else Path(r["candidate_source"]),r["expected_current_sha256"],r["candidate_sha256"])
p=base/"phase5-continuation/E1-cross-book-property-candidate/proof/source-ready.json";assert sha(p)=="d216bab6d531ac4b9662180c26b7c6f5c57d0aacfa0dfe81471fd751f87172bf";prop=json.loads(p.read_text())
r=base/"phase5-continuation/E0/r12-diagnostic-proposal/v5/source-ready.json";assert sha(r)=="eac6618d097c65c4cd1b26f61c7466dff857ea5f2c51e8c0027ae0e0ac57c487"
p5files={prop["path"]:(Path(prop["candidate"]),prop["preimage_sha256"],prop["sha256"])}
e0n="tests/unit/ctl/test_risk_command.py";e0files={e0n:(base/"phase5-continuation/E0/r12-diagnostic-proposal/v5/candidate-test_risk_command.py","3fbbcc76e3c479ef96fff079e414ecffdae28a3f39050d56dd46d5ba9d804be8","dfb5993ad8b62d59b79cdb3d4f7865c02303a55f9b840600cfb17171fc7fa4f5")}
for t,fs in ((p5,p5files),(e0,e0files)):
 for n,(p,b,d) in fs.items():assert sha(t/n)==b and sha(p)==d
for t in (linux,p5,e0,root):assert not git(t,"status","--porcelain"),str(t)
canonical=(root/"docs/HANDOFF.md").read_text();board=canonical.index("## Work board (");tab=canonical.index("| Task |",board);end=tab
for line in canonical[tab:].splitlines(keepends=True):
 if not line.startswith("|"):break
 end+=len(line)
prefix=canonical[:board]
def block(s,start,new):
 a=s.index(start);z=s.find("- **",a+4);z=len(s) if z<0 else z;return s[:a]+new+s[z:]
prefix=block(prefix,"- **Recovery-source authoritative checks", """- **L6 required authoritative acceptance GREEN, sourcebound:** L6-REPAIRED-ACCEPTANCE on
  b29c9524/all1301pins/ZIP2c901cef FINISHED exit0/sourceunchanged,
  rawdee4dc9faffc3c77d5ddb3bf19ae1234624dd2707c8bc090e88281c75330ce1c.
  A+B each35041PASS/1knownL7FAIL/115knownWindowsskips; exactexistingtransitionledger only,
  no newfinding/waiver. ToolsRuff/format/23contracts/locksPASS, only4knownL7typeerrors.
  ARM1321f713/raw610a+actual51GREEN59e/raw9187 retained with exact test/doc/NOTEdata qualifications.
  SubsequentHANDOFF/AGENTS edits were documentationonly; all L6 executable/test pins stayedb29.
  Session20940 consumed, DO NOT rerunL6. Original924REDraw4a07/f713REDrawfc7740 remainhistorical
  failures; sixdeterministic fixes qualified7+1/raw39ee+1f852 retained. PAPERoriginalcause
  unproved/nonreproduction1788 retained. This acceptsL6transition scope, notL7/migration/deploy.
""")
prefix=block(prefix,"- **L7 legacy backend cleanup", """- **L7 legacy backend cleanup SOURCE-APPLIED after actualL6GREEN:** mergedmanifest24/1e859526
  freshlyrehashed alltargets; legacy21ready5aae+guardV2eed4/777a+DOCONLYV3b1e7/peer4d4c71fb.
  1ADD/17MODIFY/6DELETE acrosslegacy+strict; everyoriginalpreimage backedup in
  l6-green-l7-and-p5-source-checkpoint/before/Linux; allsource hashes selectedfromclosed peers.
  Native FileVaultportableoldprivate/leak/RSA/locked/contract oracles retained, oldWindows5
  backend/test/helper files retired. No runtimeWindowsalias or dependencyre-resolution.
  Actualscopedmypy/newportedcontrols NEXT, no acceptedL7/nativecount yet. L6runtimefixes protected.
""")
prefix=block(prefix,"- **L7 strict gate exact3", """- **L7 strict gate exact3 SOURCE-APPLIED:** script447923da/scaffold16e913c3 and explicit
  scripts/linux_ledger.json DELETE fromready72b6/peer413ad, completepreimage d975 saved.
  No transitionledger/baselineexceptions innewjudge; explicitnonWindowsskipallowsetempty.
  Floor15800/nonledgerreport/status/count/infra/limits/resources/slots/locks/profiles unchanged.
  This was allowed afteractualL6GREEN; newstrictgate/ARM/causalmutants remainrequired,
  no GREEN inferred fromcache/sourcepeer or oldtransitiongate. Oldrawledgers/history preserved.
""")
prefix=block(prefix,"- **Remaining Linux closure:", """- **Remaining Linux closure:** actual scoped types and changed L7 portable/strictguard tests,
  resolve only actualnewfindings, strictofficialgate/ARM and requiredcausalcontrols/finalbatch.
  PR18 remainsdraft/unmerged; no routerwrite whileuserdeferralactive.
""")
prefix=prefix.replace("**L6 authoritative check status:**","**Historical L6 pre-recovery verification checkpoint (not pending):**")
prefix=prefix.replace("  FullL6gateacceptance stillOPEN.","  L6transitiongateGREEN above; L7strictacceptance remainsOPEN.")
prefix=prefix.replace("No product\n  application before L6 acceptance.","L6condition now fulfilled by b29GREEN;\n  source application recorded below.")
prefix=prefix.replace("  fullL6/L7/runtime deployment acceptance.","  fullL7/runtime deployment acceptance.")
prefix=prefix.replace("  originaluninstrumentedcauseUNKNOWN, no productfix.","  originaluninstrumentedcauseUNKNOWN, no productfix.")
a=prefix.index("- **E1 cross-book cid property");z=prefix.find("- **",a+4)
prefix=prefix[:a]+"""- **E1 cross-book cid property exact1 SOURCE-APPLIED:** claim efb4d792 RELEASEDremote
  dc1cf465; KR4readyd216bab6/candidate1d211602 now applied to existingP-file1. Independent
  literalCrockford/17roles/widedomain, samekeyacross4books/4fullcid+4suffixsets; no settings/
  filters/assume/random/clock/productcodec oracle. Old2OP4fullAST/decorators exact.
  Ruffformat/actualPR15shadowmypy1PASS. NativeNEXT ONLYnewproperty registeredprofile with
  actualHypothesisstatistics; noIDs94/unit20/OP4x2/133/56/SCOPE1replay. E1 exact8mutations
  andonefinalstrictgate remainOPEN;4namedM5IDs stillneedoriginaldefinition, no guessedkills.
""" +prefix[z:]
a=prefix.index("- **PR14 R12 diagnostic");z=prefix.find("- **",a+4);seg=prefix[a:z]
seg+="""  V5readyeac6618d/dfb5993a now SOURCE-APPLIED: wholecommandprofile removed, scopedtyped
  _increase_view forwardinghook callsheldoriginalexactlyonce/returnsSAME native_View/restores
  finally. ExactnativeDTO/collector/root/stamp/ledger/scope checks retained, no identityfence
  bypass/newclock/collect/evaluate call. Actualcanonicalizedinputs/limits+agepolicy captured;
  originalaccountbracket honestlyunavailable/no newreading. 359asserts/messages+JSONencoder
  exact. RuffformatPASS, actualshadowtypeonly2OLDconsole diagnostics/rawf322 unchanged.
  NativeNEXT originalfailed2ONCE legA onlighterdiagnostic to separateprobeoverhead; no causal
  originalfixclaim or automaticretry. ONE integratedreviewdebt remains beforemerge.
"""
prefix=prefix[:a]+seg+prefix[z:]
prefix=block(prefix,"- **NEXT:**","""- **NEXT:** nativeL7ported+strictcontrols andactualchangedtypes; ONLYnewE1property/statistics
  andR12V5failed2once inparallel; IMAGEauthorfixestwoactualcleanup/procbytes findings.
  PreserveL6GREEN/ARM1321/70/51/UserEvent133/metadata56/SCOPE1/Venue2 without unchangedreplay.
  ONEfinalbatchreview andrequiredwholegates beforeverifiedordinarymerges; routerDEFERRED.

""")
ls=prefix.splitlines()
for i,x in enumerate(ls):
 if x.startswith("- PR17 "):ls[i]="- \u0646\u062c\u062d\u062a \u0628\u0648\u0627\u0628\u0629 L6 \u0627\u0644\u0631\u0633\u0645\u064a\u0629 \u0639\u0644\u0649 \u0627\u0644\u0645\u0635\u062f\u0631 \u0627\u0644\u0645\u0635\u062d\u062d \u0645\u0639 \u0628\u0642\u0627\u064a\u0627 L7 \u0627\u0644\u0645\u0633\u062c\u0644\u0629. \u0637\u064f\u0628\u0642\u062a \u0627\u0644\u0622\u0646 \u0625\u0632\u0627\u0644\u0629 \u0627\u0644\u0628\u0642\u0627\u064a\u0627 \u0648\u0645\u0644\u0641 \u0627\u0644\u0627\u0633\u062a\u062b\u0646\u0627\u0621\u0627\u062a \u0648\u0641\u0642 \u0627\u0644\u0645\u0631\u0627\u062c\u0639\u0627\u062a \u0627\u0644\u0645\u062d\u0641\u0648\u0638\u0629\u061b \u064a\u0644\u064a\u0647\u0627 \u0641\u062d\u0635 \u0627\u0644\u0623\u0646\u0648\u0627\u0639 \u0648\u0627\u0644\u0636\u0648\u0627\u0628\u0637 \u0627\u0644\u0645\u062a\u0623\u062b\u0631\u0629 \u0648\u0627\u0644\u0628\u0648\u0627\u0628\u0629 \u0627\u0644\u0635\u0627\u0631\u0645\u0629. PR18 \u0644\u0645 \u064a\u064f\u062f\u0645\u062c \u0628\u0639\u062f\u060c \u0648\u0627\u0644\u0646\u0634\u0631 \u0644\u0644\u0631\u0627\u0648\u062a\u0631 \u0645\u0624\u062c\u0644."
 if x.startswith("- UserEvent ") or x.startswith("- نجحت ضوابط ") or x.startswith("- ربط VenueEvents") or x.startswith("- نجح ربط"):ls[i]="- \u0631\u0628\u0637 \u0627\u0644\u0623\u062d\u062f\u0627\u062b \u0648\u0636\u0648\u0627\u0628\u0637 UserEvent \u0646\u0627\u062c\u062d\u0629 \u0648\u0645\u062d\u0641\u0648\u0638\u0629. \u0637\u064f\u0628\u0642\u062a \u062e\u0627\u0635\u064a\u0629 \u062a\u0635\u0627\u062f\u0645 \u0627\u0644\u0645\u0639\u0631\u0651\u0641\u0627\u062a \u0628\u064a\u0646 \u0627\u0644\u062f\u0641\u0627\u062a\u0631\u060c \u0648\u0627\u0633\u062a\u064f\u0628\u062f\u0644 \u0627\u0644\u062a\u062a\u0628\u0639 \u0627\u0644\u0639\u0627\u0645 \u0641\u064a \u062a\u0634\u062e\u064a\u0635 R12 \u0628\u0627\u0644\u062a\u0642\u0627\u0637 \u0645\u062f\u062e\u0644\u0627\u062a \u0627\u0644\u062a\u0642\u064a\u064a\u0645 \u0627\u0644\u0623\u0635\u0644\u064a\u0629\u061b \u0627\u062e\u062a\u0628\u0627\u0631\u0627\u062a \u0647\u0630\u0647 \u0627\u0644\u062a\u063a\u064a\u064a\u0631\u0627\u062a \u0641\u0642\u0637 \u0647\u064a \u0627\u0644\u062a\u0627\u0644\u064a\u0629. \u0627\u0644\u062e\u0627\u0645\u0633\u0629 \u0648\u0627\u0644\u0633\u0627\u062f\u0633\u0629 \u0645\u0627 \u0632\u0627\u0644\u062a\u0627 \u0645\u0641\u062a\u0648\u062d\u062a\u064a\u0646."
prefix="\n".join(ls)+"\n\n";rows=canonical[tab:end].splitlines()
states={
"Linux-only runtime reconciliation (Windows remnants)":" L6 ACCEPTED transitiongateb29GREEN/all1301/rawdee4dc9f: eachleg35041P1knownL7F115knownskip; no newexceptions. ARM1321/type51/70 qualifiedretained. L7reviewed24SOURCEAPPLIED1ADD17MOD6DELETE/freshpreimages/backup; actualtypes/ported+strictcontrols/strictgate/ARM/causalcontrols/finalbatch NEXT. PR18draft/no merge/routerDEFERRED. ",
"Linux L7 legacy backend retirement":" SOURCE APPLIED merged24manifest1e859526 afterL6actualGREEN; base21+V2guard+V3docs peer4d4closed;5oldbackend/test/helper deleted, nativeportableoracles retained. Completepreimagesbackup/freshSHAchecks; actualnative/type/L7acceptance pending, no countsfromcache. ",
"Linux L7 strict gate retirement":" SOURCE APPLIED strict3ready72b6/peer413ad: gate4479/scaffold16e9/ledgerDELETEd975backedup, within24manifestafterL6GREEN. No ledger/baselineexceptions; emptyexplicitnonWindowsskipallowset. Floor15800/resources/slots/locks/originalnonledgeroracles unchanged; actualnative/types/mutants/strictgate/ARM required. ",
"P5 E1 cross-book cid property":" SOURCE APPLIED oneproperty1d211602/readyd216 afterreleasedclaimefb4/dc1cf. NativeNEXT ONLYnewproperty+Hypothesisstats registeredprofile; literal2^130domain/17roles/4books4fullCID+4suffixsets/plainoracle. Old2OP4AST/decorators andallpriorcohorts unchanged/no replay. FullE1mutants/gate/finalbatchOPEN. ",
"P5 E0 independent guardrail preparation":" V5SOURCE APPLIED eac6618d/dfb5993a replaceswholeprofilewithtypedheld-original_Viewretention once/sameobject/finally. 359asserts/messages/nativeidentitychecks unchanged/no clock ornew evaluation. TypeRED2OLDconsolef322; oldV3/V4diagnosticRED2/profiledtiming retained. NativeNEXT originalfailed2onceAlighterprobe, originalcauseUNKNOWN/ONEfinalbatchrequired. "
}
for task,state in states.items():
 ix=[i for i,x in enumerate(rows) if x.startswith("| "+task+" |")];assert len(ix)==1,task
 parts=rows[ix[0]].split("|");parts[3]=state;rows[ix[0]]="|".join(parts)
# Bound older L6component rows to acceptedtransition scope, without claiming L7.
for i,line in enumerate(rows):
 if line.startswith("| Linux ") and any(s in line for s in ("fullL6 OPEN","fullL6/L7 OPEN","fullL6/L7 gates/ARM pending","FullL6gateacceptance stillOPEN")):
  line=line.replace("fullL6 OPEN","L6transitionGREENb29;L7OPEN").replace("fullL6/L7 OPEN","L6transitionGREENb29;L7OPEN").replace("fullL6/L7 gates/ARM pending","L6transitionGREENb29/ARM1321qualified;L7OPEN").replace("FullL6gateacceptance stillOPEN","L6transitionGREENb29;L7OPEN")
  rows[i]=line
prepared=[]
for i,t in enumerate((linux,p5,e0,root)):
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
allfiles={linux:files,p5:p5files,e0:e0files}
for t,fs in allfiles.items():
 for n,(src,b,d) in fs.items():
  target=(t/n).resolve();assert target.is_relative_to(t.resolve())
  if target.exists():
   backup=out/"before"/("Linux" if t==linux else "PR15" if t==p5 else "PR14")/n;backup.parent.mkdir(parents=True,exist_ok=True);backup.write_bytes(target.read_bytes())
  if src is None:target.unlink()
  else:target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(src.read_bytes());assert sha(target)==d
updates=[]
for t,p,raw,new in prepared:
 assert p.read_bytes()==raw;p.write_text(new,encoding="utf-8",newline="\n")
 fs=allfiles.get(t,{})
 paths=["docs/HANDOFF.md",*fs]
 msg="refactor: retire Windows vault remnants and enforce strict Linux gates" if t==linux else "test: verify cross-book client identifiers without shared hash oracles" if t==p5 else "test: retain actual risk inputs without whole-command profiling" if t==e0 else "docs: record L6 acceptance and parallel source follow-ups"
 for args in [("diff","--check","--",*paths),("add","--",*paths),("commit","-m",msg)]:subprocess.run(["git","-c","core.fsmonitor=false",*args],cwd=t,check=True)
 branch=git(t,"branch","--show-current");updates.append({"branch":branch,"head":git(t,"rev-parse","HEAD")})
 receipt={"updates":updates,"L6gate":gate,"L6counts":summary["counts"],"L7manifest":sha(manifest),"files":{str(tr):{n:d for n,(_,_,d) in fs.items()} for tr,fs in allfiles.items()},"L7_python_targets":[n for n,(src,_,_) in files.items() if src is not None and n.endswith(".py")],"native":"PENDINGL7changedcontrols/newproperty/R12V5","final_review":"ONEbatchbeforemerge; noper-sliceblocking","router":"DEFERRED"}
 (out/"receipt.json").write_text(json.dumps(receipt,indent=2)+"\n",encoding="utf-8")
 subprocess.run(["git","-c","core.fsmonitor=false","push","origin",branch],cwd=t,check=True)
print(json.dumps({"updates":updates,"L6":"GREENacceptedqualified","L7actions":len(files),"typedL7targets":len(receipt["L7_python_targets"]),"P5property":"sourceapplied","R12V5":"sourceapplied"}),flush=True)