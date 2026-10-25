from pathlib import Path
import hashlib,json,subprocess,re
root=Path("C:/Users/NSDAA/CRYPTO");pr=root/".claude/worktrees/kimi-p6-chatgpt";base=root/".cache/continuation-20261024";out=base/"p6-image-helper-claim";assert not out.exists();out.mkdir()
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def git(t,*a):return subprocess.check_output(["git","-c","core.fsmonitor=false",*a],cwd=t,text=True,encoding="utf-8").strip()
new2=["deploy/router/brain_spawn_helper.py","tests/unit/deploy/test_brain_spawn_helper.py"]
assert all(not(pr/n).exists() for n in new2)
assert all(not git(t,"status","--porcelain") for t in (root,pr))
proposal=base/"p6-si6a-server-next/proposal.json";d=json.loads(proposal.read_text());assert d["next_disjoint_IMAGE_claim"]["new2_paths"]==new2
claim={"status":"CLAIMED_PUBLISH_SYNC_BEFORE_SOURCE","branch":"kimi/p6-chatgpt-provider SAMEPR13","owner":"win-naji/Codex01a16a93 ROOT coordination; KR4cacheauthor; MVindependentpeer","new2_paths":new2,"preimages":"ABSENT both","authority":{"existing_next_proposal":sha(proposal),"SI_PLAN":"4.7 lines784-797; SI6A IMAGE","retained_server65":"source7083411d/1360pins/raw7d379cc0/peer39d5c4c8"},"source_constraints":["OnlyIMAGEhelper2; noexistingserver/profile/slots/attest/manifest/bootwiring/runner changes or SI31429/149/65replay.","ActualnativeSO_PEERCRED1120only, roothelperfrozenbinary/UID/argv/env/treepolicy; rejectrunner/calleroverrides/unknownpins. ProductionprofilesUNKNOWNstayHELD; no fakepins/captures/accounts.","Protectedrun/in+tmp/cwd ownership/modes; longlivedparent/setpriv/prlimit/pdeathsig/no-new-privs/ownpgroup;actual3pipeFD SC M_RIGHTS transfer/validation/closeallunexpected; boundedRSS/timegroupTERMthenKILL.","Reusefrozenpolicyinterfaces/plan; noSAFE_BOXcrossimportorcallerprovidedprivilegedauthority. OfflinepublicsyntheticCLI/tree only fornativekernelproof.","HigherlevelExecutionPort/charter/SF1/releaseverification/hash/attest/authorityledger/context remainseparatelyOPEN; helperkernelnotfullIMAGEdispatchacceptance. No routerdeploy."],"next":"cacheauthor AFTERverifiedclaimsync; nativeonlyafterfrozenpeer/ROOTapply/checkpoint"}
(out/"claim.json").write_text(json.dumps(claim,indent=2)+"\n",encoding="utf-8")
canonical=(root/"docs/HANDOFF.md").read_text();board=canonical.index("## Work board (");tab=canonical.index("| Task |",board);end=tab
for line in canonical[tab:].splitlines(keepends=True):
 if not line.startswith("|"):break
 end+=len(line)
prefix=canonical[:board];extra="""- **Phase6 IMAGE helper exactNEW2 CLAIMED on SAME PR13:** deploy/router/brain_spawn_helper.py
  and tests/unit/deploy/test_brain_spawn_helper.py absent; ROOTcoord/KR4cacheauthor/MVpeer.
  Reuse p6-si6a-server-next/proposal.json next_disjoint_IMAGE_claim, no new providerdesign.
  Claim p6-image-helper-claim/claim.json; source AFTERclaimsynchronization. Nativepeer1120/
  frozenpolicy/3FDcustody/privilegedprocess-group/RSS+timeout mechanics only; fakeCLI/tree
  stays synthetic, productionUNKNOWNpins remainHELD. Preserve server65/149/previousproofs;
  no existingSAFE_BOX/server/profile/bootwiring/runner edits, no accounts/router/LIVE.
  Higherlevelcharter/SF1/attest/authorityledger/context/fullIMAGE/P6 remainOPEN.
"""
prefix=prefix.replace("- **NEXT:**",extra+"- **NEXT:**",1)
state=" CLAIMED NEW2absent IMAGEhelper+nativekerneltests; existingnextproposal reuse. ROOTcoord/KR4cacheauthor/MVpeer, source AFTERsync p6-image-helper-claim. Nativepeer1120/trustedfrozenpolicy/ownpgroup/setpriv/prlimit/pdeathsig/3pipeFD/RSS+timeout; UNKNOWNprod pinsHELD. No server65/149replay/accounts/router/fullIMAGE/P6acceptance. "
newrow="| Phase6 IMAGE privileged spawn helper | win-naji; Codex01a16a93 ROOT / KR4author / MVpeer; SAME PR13 |"+state+"|"
can_rows=canonical[tab:end].splitlines();can_rows.insert(2,newrow)
updates=[]
for i,t in enumerate((root,pr)):
 p=t/"docs/HANDOFF.md";raw=p.read_bytes();text=raw.decode();(out/(str(i)+".HANDOFF.before.md")).write_bytes(raw)
 b=text.index("## Work board (");a=text.index("| Task |",b);z=a
 for line in text[a:].splitlines(keepends=True):
  if not line.startswith("|"):break
  z+=len(line)
 rows=list(can_rows);seen={x.split("|")[1].strip() for x in rows[2:]}
 for line in text[a:z].splitlines()[2:]:
  if line.split("|")[1].strip() not in seen:rows.append(line)
 suffix=text[z:];suffix=re.sub(r"^## Now \(([^\n]*)",r"## Historical checkpoint (former Now; \1",suffix,flags=re.M);suffix=re.sub(r"^## Work board \(([^\n]*)",r"## Historical work board (\1",suffix,flags=re.M)
 new=prefix+canonical[board:tab]+"\n".join(rows)+"\n"+suffix;assert sum(x.startswith("## Now (") for x in new.splitlines())==1
 assert p.read_bytes()==raw;p.write_text(new,encoding="utf-8",newline="\n")
 for args in [("diff","--check","--","docs/HANDOFF.md"),("add","--","docs/HANDOFF.md"),("commit","-m","docs: claim offline IMAGE spawn and descriptor custody kernel")]:subprocess.run(["git","-c","core.fsmonitor=false",*args],cwd=t,check=True)
 branch=git(t,"branch","--show-current");updates.append({"branch":branch,"head":git(t,"rev-parse","HEAD")})
 (out/"receipt.json").write_text(json.dumps({"updates":updates,"claim_sha256":sha(out/"claim.json"),"source_release":"PENDING_SYNC","native":0},indent=2)+"\n",encoding="utf-8")
 subprocess.run(["git","-c","core.fsmonitor=false","push","origin",branch],cwd=t,check=True)
print(json.dumps({"updates":updates,"claim":sha(out/"claim.json")}),flush=True)