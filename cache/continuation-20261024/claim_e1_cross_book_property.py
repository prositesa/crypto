from pathlib import Path
import hashlib,json,subprocess
root=Path("C:/Users/NSDAA/CRYPTO");pr=root/".claude/worktrees/codex-p5-e1-vocabulary";base=root/".cache/continuation-20261024";out=base/"phase5-continuation/E1-cross-book-property-claim";assert not out.exists();out.mkdir()
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def git(t,*a):return subprocess.check_output(["git","-c","core.fsmonitor=false",*a],cwd=t,text=True,encoding="utf-8").strip()
n="tests/unit/execution/test_oms_properties.py";pre="011c2e395537b71ba4dba9816510b91e5d2d4c47915173f516a3d3e02025e63d";assert sha(pr/n)==pre
for t in (root,pr):assert not git(t,"status","--porcelain")
claim={"status":"CLAIMED_SOURCE_AFTER_SYNC","branch":"codex/p5-e1-vocabulary SAMEPR15","owner":"win-naji/Codex01a16a93 ROOTcoord/apply; KR4cacheauthor; ONEfinalbatchreviewbeforemerge","path":n,"preimage":pre,"authority":[".cache/p5-design/PLAN.md1071 requiredcross-bookcollisionproperty","PLAN89 SHAcanonicalincludesbook;AMEND4:2038-2042 actual32charrole3+book1+attempt2+26Crockford","PLAN457-466 exactly3propertyfiles/nocustom@settings;oraclesplainsets/notproducthelpers","PLAN1077 exact8E1mutations;4namedIDsundefinedpendingauthoritylookup, no guessedkillcredit"],"scope":"ONE newproperty inexistingP-file1 only. IndependentliteralCrockfordintent/17coremintroles; validpurpose/ContractVenue,attempt0..99/slice/revision nonnegative. Samekeyrolevenue across explicitL/P/S/B,4distinctfullcids+4distinct26charsuffixes; nofilter/assume/random/hostclock/customsettings. Old2OP4AST/decoratorsexact, productionIDs/UserEvent/VenueEvents unchanged.","checks":"Ruffformat/typeactualcontext thenROOTapply/sourcefreeze/newpropertyONLYregisteredprofile withactualstatistics; noIDs94/unit20/OP4x2/133/56/SCOPE1replay. No extraE1ARM/doublegate invented.","native":0}
(out/"claim.json").write_text(json.dumps(claim,indent=2)+"\n",encoding="utf-8")
updates=[]
for i,t in enumerate((root,pr)):
 p=t/"docs/HANDOFF.md";raw=p.read_bytes();text=raw.decode();(out/(str(i)+".HANDOFF.before.md")).write_bytes(raw)
 a=text.index("## Now (");z=text.index("## Work board (",a);now=text[a:z]
 extra="""- **E1 cross-book cid property exact1 CLAIMED:** tests/unit/execution/test_oms_properties.py
  before011c2e39; ROOTcoord/KR4cacheauthor onSAMEPR15, source AFTERclaimsync. RequiredPLAN1071,
  canonicalbookhashPLAN89+AMEND4; oneproperty into existingP-file1/no@settings, independent
  large-domain generator andplainsets on4fullcids+4suffixes. Old2OP4functions/decorators/IDs94/
  unit20 proof unchanged/no replay. Claim E1-cross-book-property-claim/claim.json.
  E1remaining also exact8mutations perPLAN1077 (4undefinedIDs needoriginalauthority, not
  inventedmeanings) andONEstrictP5-E1 gate afterdependencyclosure. No extraE1ARM/doublegate.
"""
 now=now.replace("- **NEXT:**",extra+"- **NEXT:**",1);text=text[:a]+now+text[z:]
 marker="|---|---|---|\n";ix=text.index(marker,text.index("## Work board ("))+len(marker)
 text=text[:ix]+"| P5 E1 cross-book cid property | win-naji; Codex01a16a93 ROOTcoord / KR4cacheauthor; SAMEPR15 | CLAIMED exact1 test_oms_properties.py011c2e39, source AFTERclaimsync. PLAN1071/89/AMEND4: independentlarge-domain4bookfullcid+suffixcollision property; no@settings/assume/filter/time/random/productionedit. Old2OP4AST/decorators/IDs94/unit20 retained; newpropertyONLYnative/statistics afterapply. ONEfinalbatchbeforemerge. |\n"+text[ix:]
 # Addremainingpropertyfact withoutrewritingcompletedcomponentstatus.
 lines=text.splitlines()
 ix=[j for j,x in enumerate(lines) if x.startswith("| P5 E1/E3 pure UserEvent projections |")];assert len(ix)==1
 lines[ix[0]]=lines[ix[0]].replace("runtimeprivate lifecycle/E1mutants/fullgate/fullP5OPEN","cross-bookpropertyclaim/E1mutants/fullgate/private lifecycle/fullP5OPEN")
 text="\n".join(lines)+"\n";assert p.read_bytes()==raw;p.write_text(text,encoding="utf-8",newline="\n")
 for args in [("diff","--check","--","docs/HANDOFF.md"),("add","--","docs/HANDOFF.md"),("commit","-m","docs: claim the required E1 cross-book collision property")]:subprocess.run(["git","-c","core.fsmonitor=false",*args],cwd=t,check=True)
 branch=git(t,"branch","--show-current");updates.append({"branch":branch,"head":git(t,"rev-parse","HEAD")})
 (out/"receipt.json").write_text(json.dumps({"updates":updates,"claim_sha256":sha(out/"claim.json"),"native":0,"source":"PENDING_SYNC","scope":"newpropertyonly/nooldpropertyreplay"},indent=2)+"\n",encoding="utf-8")
 subprocess.run(["git","-c","core.fsmonitor=false","push","origin",branch],cwd=t,check=True)
print(json.dumps({"updates":updates,"claim":sha(out/"claim.json")}),flush=True)