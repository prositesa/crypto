from pathlib import Path
import hashlib,json,subprocess,ast
root=Path(r"C:/Users/NSDAA/CRYPTO");tree=Path(r"C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO")
base=root/".cache/continuation-20261024/linux-runtime-reconciliation";out=base/"l6-recovery-source-checkpoint";assert not out.exists();out.mkdir()
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def git(t,*a):return subprocess.check_output(["git","-c","core.fsmonitor=false",*a],cwd=t,text=True,encoding="utf-8").strip()
def pinned(p,d):assert sha(p)==d,str(p);return json.loads(p.read_text())
cli=pinned(base/"l6-recovery-cli-candidate/v1/source-ready.json","8c3e0f5ff388f00d535105d8f50078685532abf99b7aa051be8125a871d991f5")
pinned(base/"l6-recovery-cli-candidate/v1/root-independent-review.json","a1d74258895657904641f1724d05dbb165b2b3da479157489a9b5ee48d97977e")
owner=pinned(base/"reinitialize-owner-candidate/proof/source-ready.json","1568025b952af6412ce6726d3bb668e6234b82864200c17cd1053c2933352786")
pinned(base/"reinitialize-owner-candidate/proof/mv14-independent-review.json","06dc24c1f3f9143c183f211474ec5d50e268bb056ae9961484924840b1e95a9a")
assert owner["API_sha256"]==cli["authority"]["native_API"]["sha256"]=="2f0ccf68809208815ccd4bf0eb13429353591f0c2b98fbf90b54157e9dd73b82"
sources={}
for r in cli["files"]:sources[r["relative_path"]]=(Path(r["candidate"]["path"]),r["candidate"]["sha256"],r["before"]["sha256"])
for r in owner["files"]:sources[r["path"]]=(Path(owner["candidate_root"])/r["path"],r["candidate_sha256"],r["preimage_sha256"])
assert len(sources)==4
assert git(tree,"rev-parse","HEAD")=="d7ea916b1349827d693b24d2304d72736407faab"
assert not git(tree,"status","--porcelain") and not git(root,"status","--porcelain")
for n,(p,d,before) in sources.items():
    assert sha(p)==d and sha(tree/n)==before,n
    ast.parse(p.read_text())
    backup=out/"before"/n;backup.parent.mkdir(parents=True,exist_ok=True);backup.write_bytes((tree/n).read_bytes())
prepared=[]
for number,t in enumerate((tree,root)):
    p=t/"docs/HANDOFF.md";raw=p.read_bytes();text=raw.decode("utf-8");(out/(str(number)+".HANDOFF.before.md")).write_bytes(raw)
    text=text.replace("فجوتا تأكيد الاستعادة وإعادة التهيئة مع الأرشفة تحت الإصلاح قبل الدمج.","طُبق إصلاحا تأكيد الاستعادة وإعادة التهيئة مع الأرشفة بعد مراجعتين مستقلتين؛ فحصهما الفعلي هو التالي، ولا دمج قبل قبولهما.")
    a=text.index("## Now (");b=text.index("## Work board (",a);now=text[a:b]
    start=now.index("- **Independent review found two real L6 recovery blockers")
    end=now.index("- **Remaining Linux closure:",start)
    now=now[:start]+"""- **Required L6 recovery features are now reviewed and SOURCE-APPLIED, not accepted yet:**
  Source4 uses CLIready8c3e0f5f/ROOTpeera1d74258 plus ownerready1568025b/MVpeer06dc24c1;
  shared API2f0ccf68. Report research[1] sections6/9 result.json:129/185/187 remains authority.
  CLI exact interactive RESTORE/REPLACE before native calls; pipe/EOF/mismatch cannot mutate.
  Normal init/create still refuses existing data; init--replace calls separate native reinitialize.
  Native owner requires validated CURRENT, preserves bounded old current/prev/allmanaged<=11
  ciphertext into exclusive lost/reinit.<16hex> with held identities and durability barriers
  BEFORE authenticated emptyg1 publication. No old key/decrypt or archive deletion; existing
  flock5s/limits/32reader+atomic kernels/create ABI unchanged. Committed/uncertain/cleanup-failed
  reports retain true publication facts. Source peers are closed; actual49mypy and focused
  CLI27+owner43 static-expected cases NEXT, actual collection/results decide, no fake native pass.
  Old924A/B gate continues naturally; ARM1278on924 is valid pre-repair proof, not acceptance
  of this changed owner/CLI. No merge before required repaired-source verification.
  H1kill200 is later (L6requires50); crossUIDexport/custody is L9/H1. Existing bounded
  corrupt-current restore works; oversized/symlink refusal is required safety, not a recovery gap.
  Claim release remains actualwatch36/up41/conflicts0/remote76d3/claim3e2exact; manual32946
  LOCK_BUSY was retained and no lock/watch process was broken/stopped.
"""+now[end:]
    now=now.replace("finish the two required recovery features and their reviews/\n  affected native checks", "verify the applied recovery4 actual native/type results and resolve only new findings, then")
    now=now.replace("- **NEXT:** collect actual L6/ARM results and fix only new failures. In parallel prepare reviewed\n  L7 source in canonical cache under the21path claim; do not apply ahead of repaired L6 acceptance.\n  Prioritize the two claimed L6 recovery blockers; preserve all passed-scope proof qualifications.","""- **NEXT:** freeze this coherent recovery4 source, actualWT49 typecheck and focused
  CLI27/owner43 new+affected controls, retaining old bounded/ARM924 source qualifications.
  Complete mandatory repaired-source gate disposition before merge/L7apply. L7source21 is
  frozen5aae815a with guardV2eed4 and DOCONLYV3b1e7; ROOT peer pending overlays, no native yet.""")
    text=text[:a]+now+text[b:]
    rows={
    "Linux L6 restore human confirmation":" SOURCE APPLIED CLI2bd38/a1df ready8c3e ROOTpeera1d74258; exact interactiveRESTORE/REPLACE before nativecalls; 70oldasserts retained with documented obsoleteflag remap/2confirmcontexts. New23+affected4=27expected actualPENDING; no native acceptance/merge before checks. ",
    "Linux L6 lost-key replacement archive":" SOURCE APPLIED owner2FileVault5dca/testIO63d2 ready1568025b MVpeer06dc24c1/API2f0c CLOSED. Durableexclusiveciphertextarchive oldcurrent/prev/all<=11 before newemptyg1; validCURRENT/noolddecrypt/noarchiveunlink; original32kernels/createASTexact. 43newincl6SIGKILL expected, actualPENDING. ",
    "Linux L7 legacy backend retirement":" FROZEN CACHE21 ready5aae815a, portablemap677ccf64/oldoracles preserved; ROOTv1peerc5a0 found3guardholes, V2guardeed4/777a fixes them with24directcases; V3DOCONLY2b1e7 removesstalecurrentWindowsclaims. Overlaypeer/native/type PENDING. No productapply until repairedL6acceptance; gate/ledger/devtools/locks excluded. ",
    "Linux-only runtime reconciliation (Windows remnants)":" ACTIVE draftPR18: boundedpasses/type47/ledger11/ARM1278on924 retained. Requiredrecovery4 nowreviewed/sourceapplied (CLI8c3e/peera1d7+owner1568/peer06dc), actual49type+27CLI+43IO NEXT; old924A/Bstillrunningpre-repair. No fullL6/L7/deploy claim or merge until repairedscope accepted. RouterDEFERRED. "
    }
    lines=text.splitlines()
    for task,state in rows.items():
        ids=[i for i,x in enumerate(lines) if x.startswith("| "+task+" |")];assert len(ids)==1,task
        parts=lines[ids[0]].split("|");parts[3]=state;lines[ids[0]]="|".join(parts)
    text="\n".join(lines)+"\n";prepared.append((t,p,raw,text))
for t,p,raw,text in prepared:assert p.read_bytes()==raw
for n,(p,d,before) in sources.items():(tree/n).write_bytes(p.read_bytes())
updates=[]
for t,p,raw,text in prepared:
    assert p.read_bytes()==raw;p.write_text(text,encoding="utf-8",newline="\n")
    paths=["docs/HANDOFF.md"]+list(sources) if t==tree else ["docs/HANDOFF.md"]
    for args in [("diff","--check","--",*paths),("add","--",*paths),("commit","-m","vault: confirm recovery and archive lost-key state before reinitialization")]:
        subprocess.run(["git","-c","core.fsmonitor=false",*args],cwd=t,check=True)
    branch=git(t,"branch","--show-current");updates.append({"branch":branch,"head":git(t,"rev-parse","HEAD")})
    record={"updates":updates,"files":{n:d for n,(_,d,_) in sources.items()},"preimages":{n:b for n,(_,_,b) in sources.items()},"CLIpeer":"a1d74258895657904641f1724d05dbb165b2b3da479157489a9b5ee48d97977e","ownerpeer":"06dc24c1f3f9143c183f211474ec5d50e268bb056ae9961484924840b1e95a9a","planned_not_actual":{"CLI":27,"owner":43},"actual_native_type":"PENDING","old_gate_source":"924887c1"}
    (out/"receipt.json").write_text(json.dumps(record,indent=2)+"\n",encoding="utf-8")
    subprocess.run(["git","-c","core.fsmonitor=false","push","origin",branch],cwd=t,check=True)
print(json.dumps(record),flush=True)