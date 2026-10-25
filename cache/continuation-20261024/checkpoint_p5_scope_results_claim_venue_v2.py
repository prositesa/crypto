from pathlib import Path
import hashlib,json,subprocess,re,ast
root=Path("C:/Users/NSDAA/CRYPTO");linux=Path("C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO");p5=root/".claude/worktrees/codex-p5-e1-vocabulary";e0=root/".claude/worktrees/codex-p5-e0-guardrails"
base=root/".cache/continuation-20261024";out=base/"phase5-continuation/userevent-scope-results-venue-claim";assert out.exists() and not (out/'receipt.json').exists()
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def git(t,*a):return subprocess.check_output(["git","-c","core.fsmonitor=false",*a],cwd=t,text=True,encoding="utf-8").strip()
q=base/"phase5-continuation/E1-user-events-implementation/scope-and-events-proposal";p=q/"venue-events-port-proposal.json";assert sha(p)=="97534bb05bda5f552a863029abce21064a950d692895ca86ea4f9cde41060db1"
d=json.loads(p.read_text());patch=q/"venue-events-proposed.patch";assert sha(patch)=="014625882dc43bbb579cff7b5f037f6ed7ce39edc7d40808ab80c9138f655152"
assert all(sha(p5/n)==s for n,s in d["current_pins"].items());subprocess.run(["git","-c","core.fsmonitor=false","apply","--check","-"],cwd=p5,input=patch.read_bytes().replace(b"\r\n",b"\n"),check=True)
# Independent hunk reconstruction in memory; no source/cache candidate authored here.
lines=patch.read_text().splitlines(keepends=True);i=0;derived={}
while i<len(lines):
 assert lines[i].startswith("--- a/");name=lines[i][6:].strip();i+=1;assert lines[i].strip()=="+++ b/"+name;i+=1
 orig=(p5/name).read_text().splitlines(keepends=True);dest=[];pos=0
 while i<len(lines) and not lines[i].startswith("--- a/"):
  if not lines[i].startswith("@@"):i+=1;continue
  h=re.match(r"@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@",lines[i]);assert h;start=int(h[1])-1;assert start>=pos
  dest.extend(orig[pos:start]);pos=start;i+=1;minus=plus=0
  while i<len(lines) and not lines[i].startswith(("@@","--- a/")):
   line=lines[i];i+=1
   if line.startswith("\\"):continue
   if line[0] in " -":assert orig[pos]==line[1:],name;pos+=1;minus+=1
   if line[0] in " +":dest.append(line[1:]);plus+=1
  assert minus==int(h[2] or 1) and plus==int(h[4] or 1),name
 dest.extend(orig[pos:]);candidate="".join(dest);assert hashlib.sha256(candidate.encode()).hexdigest()==d["candidate_pins"][name]
 before_ast=ast.parse("".join(orig));after_ast=ast.parse(candidate)
 olddefs={n.name:n for n in before_ast.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))};newdefs={n.name:n for n in after_ast.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))}
 removed={"test_future_e3_events_are_an_explicit_dependency_instead_of_an_empty_or_any_port"}
 for name2,n in olddefs.items():
  if name2 not in removed:assert ast.dump(n,include_attributes=False)==ast.dump(newdefs[name2],include_attributes=False),name2
 derived[name]=hashlib.sha256(candidate.encode()).hexdigest()
peer={"status":"CLOSED_INDEPENDENT_PROPOSAL_OWNER_DELTA_SOURCE_STATIC_NATIVE_PENDING","reviewer":"ROOT independent of originalMVauthor","proposal_sha256":sha(p),"patch_sha256":sha(patch),"exactcurrent_preimages":d["current_pins"],"reconstructed_candidates":derived,"oldnamedASTpreserved":True,"API":"readonlyVenueScope property; ordinary events(self)->AsyncIterator[ORIGINALUserEvent] Protocol; no coroutine/Any/emptyport/duplicateunion/runtimeIO","testchange":"Replace obsolete dependency-placeholder only with exactnonemptyProtocol/nativeunion/ordinarydef/readonlyproperty/ASToracle; oldRead18Write7/token/deadline/capability tests untouched","native_static":0,"patch_transport":"OriginalCRLFpatchretained; drycheckstdin normalizesCRLFtoLF only, originalSHA014625 unchanged. Firstrawgitapplycheckfailedbeforeanytrackedwrites. Independenthunks/AST checks use normalizedtext andmustmatchproposal candidateSHA.","qualification":"Sourceproposal peer only; materializeafterclaimsync, static/type and actualnew+affectedchecks beforeacceptance; originalUserEvent133+metadata56/SCOPE1 retained"}
(out/"root-venue-proposal-peer.json").write_text(json.dumps(peer,indent=2)+"\n",encoding="utf-8")
claim={"status":"CLAIMED_SOURCE_AFTER_VERIFIED_SYNC","owner":"win-naji/Codex01a16a93 ROOT independentpeer/apply; MVcacheauthororiginalproposal","branch":"codex/p5-e1-vocabulary SAMEPR15","paths":d["current_pins"],"proposal":sha(p),"source_patch":sha(patch),"independentpeer":sha(out/"root-venue-proposal-peer.json"),"constraints":"Onlyexact2ports/test. PreserveRead18Write7/token/deadlines/capability/publicnativeUserEventunion. No runtimeIO/credential/private lifecycle/secondunion/mutantwaiver or133/56replay. Static/type then ROOTapply/checkpoint/newevents+directdependency controls; fullE1stillOPEN."}
(out/"venue-claim.json").write_text(json.dumps(claim,indent=2)+"\n",encoding="utf-8")
meta=json.loads((base/"linux-archives/P5-USEREVENT-SCOPE-V3-SOURCE/P5-USEREVENT-SCOPE-CONTROLS/result.json").read_text());assert meta["exit"]==0 and meta["source_unchanged"] and meta["pins"]==1294
scan=json.loads((base/"linux-archives/P5-USEREVENT-SCOPE-V3-SOURCE/P5-USEREVENT-SCOPE-SCAN1/result.json").read_text());assert scan["exit"]==0 and scan["source_unchanged"]
r12=json.loads((base/"linux-archives/P5-R12-DIAGNOSTIC-V3-SOURCE/P5-R12-OBSERVED-A2/result.json").read_text());assert r12["exit"]==1 and r12["source_unchanged"] and r12["pins"]==1283
canonical=(root/"docs/HANDOFF.md").read_text();board=canonical.index("## Work board (");tab=canonical.index("| Task |",board);end=tab
for line in canonical[tab:].splitlines(keepends=True):
 if not line.startswith("|"):break
 end+=len(line)
prefix=canonical[:board]
prefix=prefix.replace("controls NEXT actualnative.","controls ACTUAL56PASS/0skip source56a28555/all1294pins/rawf0743da1.\n  Original failedwholeSCOPEscan separately1PASS/all1294pins/raw86bb0ea1; SCOPE gap closedbounded.\n  No133/56replay; fullE1gate/mutations/VenueEvents remainOPEN.")
prefix=prefix.replace("  mirror/ignore/Any waiver. This is source acceptance, not native/fullE1 acceptance.","  mirror/ignore/Any waiver. Boundedmetadata acceptance only, no fullE1 acceptance.")
prefix=prefix.replace("  explicitbook2nodes once onlegA. PASS meansnonreproductiononly; no originalcause/productfix.","""  explicitbook2nodes ACTUALlegA2FAIL/all1283pins/source049ddea23/raw d9911277; sessions93943 consumed.
  Observedpublicfailedrequires instrument1464/1474 andliquidity1594; explicitbookaccount returns257
  (VirtualGenesisUnavailable). These are profiledbranch observations, not originalcauseproof.
  Pytestrepr truncated allowlistedoperands. HandoffauthorcacheV4failure-onlyboundedJSONstderr/
  heldfee-markscalars nowclaimed samefile89f0; no successIO/newclock/limits/originalassertchange.
  PreservebothoriginalREDs and newdiagnosticRED; no automaticretry/productfix/wholetypesGREEN.""")
prefix=prefix.replace("  Claim p6-image-helper-claim/claim.json; source AFTERclaimsynchronization.","  Claimea070000 RELEASEDbyteexactsync-state8c179b90/source-release.json; KR4cacheauthorACTIVE.")
prefix=prefix.replace("  Higherlevelcharter/SF1/attest/authorityledger/context/fullIMAGE/P6 remainOPEN.","  Separate supplementalrootnative SAMEtestfile uses existingContainerSpec user0:0/sameimage/slots\n  withoutchangingnormaluid1000gate; actualnumeric1120/110x/caps/FD/kill proof, no fakeUID/skips.\n  Snapshotfiles0644 meansfakeCLI executablecreated underprivate/scratch. Higherlevelcharter/\n  SF1/attest/authorityledger/context/fullIMAGE/P6 remainOPEN.")
extra="""- **VenueEvents exact2 CLAIMED on SAME PR15:** existingproposal97534bb0/patch01462588
  independently reviewed ROOT in userevent-scope-results-venue-claim/root-venue-proposal-peer.json.
  venue_ports.py7827b846/test_venue_portsb2c5 exactpreimages; source AFTERclaimsynchronization.
  MVoriginalproposal/cacheauthor, ROOTapply; ordinary scopedAsyncIterator[originalUserEvent]
  protocol only, no actual private-stream lifecycle/reconciliation. PreserveoldRead18/Write7/
  token/deadline/capability AST; no UserEvent133/metadata56 replay orfullE1claim.
"""
prefix=prefix.replace("- **NEXT:**",extra+"- **NEXT:**",1)
for old,new in [("and run appliedP5metadata controls +originalR12diagnostic2once; no133replay.","and advance claimedVenueEvents2 +failure-onlyR12V4 diagnostic; no successfulcohort replay.")]:prefix=prefix.replace(old,new)
ls=prefix.splitlines()
for i,line in enumerate(ls):
 if line.startswith("- UserEvent ") or line.startswith("- ظ†ط¬ط­طھ ط¶ظˆط§ط¨ط· "):ls[i]="- \u0646\u062c\u062d\u062a \u0636\u0648\u0627\u0628\u0637 UserEvent56\u062d\u0627\u0644\u0629 \u0648\u0646\u062c\u062d \u0645\u0627\u0633\u062d \u0627\u0644\u0646\u0637\u0627\u0642 \u0627\u0644\u0641\u0639\u0644\u064a\u060c \u0645\u0639 \u062d\u0641\u0638 \u0627\u0644\u0640133 \u0627\u0644\u0633\u0627\u0628\u0642\u0629\u061b \u0631\u0628\u0637 VenueEvents \u0647\u0648 \u0627\u0644\u062a\u0627\u0644\u064a. \u062a\u0634\u062e\u064a\u0635 R12 \u0623\u0639\u0627\u062f \u0625\u0638\u0647\u0627\u0631 \u0627\u0644\u062d\u0627\u0644\u062a\u064a\u0646 \u0627\u0644\u0623\u0635\u0644\u064a\u062a\u064a\u0646 \u0648\u064a\u062d\u062a\u0627\u062c \u0642\u064a\u0645\u064b\u0627 \u0643\u0627\u0645\u0644\u0629 \u0642\u0628\u0644 \u0625\u0635\u0644\u0627\u062d \u0627\u0644\u0633\u0628\u0628. \u0627\u0644\u062e\u0627\u0645\u0633\u0629 \u0648\u0627\u0644\u0633\u0627\u062f\u0633\u0629 \u0645\u0627 \u0632\u0627\u0644\u062a\u0627 \u0645\u0641\u062a\u0648\u062d\u062a\u064a\u0646."
prefix="\n".join(ls)+"\n\n"
rows=canonical[tab:end].splitlines();states={
"P5 UserEvent STREAM schema scope":" BOUNDED CLOSED: actual56metadataPASS0skip+originalwholeSCOPEscan1PASS/source56a28555/all1294pins/rawf0743da1+86bb0ea1. V3d515/peer384b/source d1a49+f6e8 after2originalreviewissuesfixed. UserEvent133/oldscanner/ReadWrite unchanged; no replay/fullE1claim. ",
"P5 E0 independent guardrail preparation":" DIAGNOSTIC2 ACTUALRED source049ddea23/all1283pins/legA/rawd9911277. Publicfailedinstrument1464/1474+liquidity1594; explicitaccountreturn257. Profiledbranch evidence only/originalcauseunknown; truncatedallowedpayload nowHandoffV4cachefailure-onlyJSON+heldscalars. No clock/limit/oracle/oldRED removal orautoretry. ",
"P5 E1/E3 pure UserEvent projections":" BOUNDED native133PASS/source971245/all1294/rawb8bbad93 retained; metadata56+wholeSCOPE1 actualPASSsource56a28555/rawf074+86bb closesold4occ3uniqueSCOPEgap. VenueEvents2claimedsourceafterSync, runtimeprivate lifecycle/E1mutants/fullgate/fullP5OPEN; no133replay. ",
"Phase6 IMAGE privileged spawn helper":" CACHE AUTHOR ACTIVE KR4 exactNEW2absent onPR13/claim ea070000 RELEASEDsync-state8c179b90. Nativekernelpeer1120/frozenrootpolicy/drop/pgid/SCM3FD/RSS/time only; publicentryHELDwithoutfutureSF1/pins. SupplementalrootfixtureseparateContainerSpecuser0 whiledefaultgateuid1000 unchanged. Existing65/149/source unchanged/noaccounts/router/fullIMAGEclaim. "
}
for task,state in states.items():
 ix=[i for i,x in enumerate(rows) if x.startswith("| "+task+" |")];assert len(ix)==1,task
 parts=rows[ix[0]].split("|");parts[3]=state;rows[ix[0]]="|".join(parts)
rows.insert(2,"| P5 VenueEvents scoped iterator port | win-naji; Codex01a16a93 ROOTpeer/apply / MVcacheauthor; SAMEPR15 | CLAIMED exact2 7827/b2c5 via original97534/patch014625 independentROOTpeer; source AFTERsync venue-claim.json. Static/type thennew+directaffectednative only, no Read18/Write7/UserEvent133/metadata56 replay or fullE1/runtime lifecycle claim. |")
updates=[]
for i,t in enumerate((p5,e0,root,linux)):
 assert not git(t,"status","--porcelain");p=t/"docs/HANDOFF.md";raw=p.read_bytes();text=raw.decode();(out/(str(i)+".HANDOFF.before.md")).write_bytes(raw)
 b=text.index("## Work board (");a=text.index("| Task |",b);z=a
 for line in text[a:].splitlines(keepends=True):
  if not line.startswith("|"):break
  z+=len(line)
 rr=list(rows);seen={x.split("|")[1].strip() for x in rows[2:]}
 for line in text[a:z].splitlines()[2:]:
  if line.split("|")[1].strip() not in seen:rr.append(line)
 new=prefix+canonical[board:tab]+"\n".join(rr)+"\n"+text[z:];assert sum(x.startswith("## Now (") for x in new.splitlines())==1
 assert p.read_bytes()==raw;p.write_text(new,encoding="utf-8",newline="\n")
 for args in [("diff","--check","--","docs/HANDOFF.md"),("add","--","docs/HANDOFF.md"),("commit","-m","docs: close UserEvent scope proof and claim the scoped events port")]:subprocess.run(["git","-c","core.fsmonitor=false",*args],cwd=t,check=True)
 branch=git(t,"branch","--show-current");updates.append({"branch":branch,"head":git(t,"rev-parse","HEAD")})
 record={"updates":updates,"metadata56":meta,"SCOPEscan1":scan,"R12diagnosticRED2":r12,"venueclaim":sha(out/"venue-claim.json"),"ROOTindependentproposalpeer":sha(out/"root-venue-proposal-peer.json"),"IMAGEsource_release":"8c179b90/ea070000","L6gate":"20940stillrunning"}
 (out/"receipt.json").write_text(json.dumps(record,indent=2)+"\n",encoding="utf-8")
 subprocess.run(["git","-c","core.fsmonitor=false","push","origin",branch],cwd=t,check=True)
print(json.dumps({"updates":updates,"venueclaim":record["venueclaim"],"ROOTpeer":record["ROOTindependentproposalpeer"],"P5":"56+SCOPE1PASS","R12":"diagnostic2RED"}),flush=True)