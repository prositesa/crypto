from pathlib import Path
import hashlib,json,subprocess,re
root=Path("C:/Users/NSDAA/CRYPTO");pr=root/".claude/worktrees/codex-p5-e0-guardrails";base=root/".cache/continuation-20261024";out=base/"phase5-continuation/E0/r12-diagnostic-claim";assert out.exists() and not (out/'receipt.json').exists()
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def git(t,*a):return subprocess.check_output(["git","-c","core.fsmonitor=false",*a],cwd=t,text=True,encoding="utf-8").strip()
q=base/"phase5-continuation/E0/r12-diagnostic-proposal/v2"
assert sha(q/"proposal.json")=="eb93eddbde960f9f1b3e1d72f9468d7750f06a835a51874c4d12c695a765aca4"
assert sha(q/"mv14-independent-review.json")=="14d13422fd6363847e505d5daf59f8e59af89372bc96baf957ea5d2b609da8c7"
n="tests/unit/ctl/test_risk_command.py";pre="68c11c3535a9d990726bb0ee5c6187cb88163874398d099ac0b3c6915a7430ad";assert sha(pr/n)==pre
assert all(not git(t,"status","--porcelain") for t in (root,pr))
claim={"status":"CLAIMED_AFTER_PUBLISH_SYNC_SOURCE_NOT_YET_RELEASED","owner":"win-naji/Codex01a16a93 ROOT apply; originalhandoffauthor; MVsourcepeerCLOSED","branch":"codex/p5-e0-guardrails SAMEPR14","file":n,"preimage":pre,"candidate":"441fe334d62e368ef33a8fb5939f498b5dd6cd5d271d7dcb14de2414857df8c4","proposal":"eb93eddbde960f9f1b3e1d72f9468d7750f06a835a51874c4d12c695a765aca4","peer":"14d13422fd6363847e505d5daf59f8e59af89372bc96baf957ea5d2b609da8c7","scope":"OnlytwoexistingfailedR12nodes oneboundedheld-codeprofiler failuremessages; no product/clock/limits/argv/identitychange, no whole E0gate or originalcauseproof; static/type beforetrackedapply; nativeexact2onceaftercheckpoint"}
(out/"claim.json").write_text(json.dumps(claim,indent=2)+"\n",encoding="utf-8")
canonical=(root/"docs/HANDOFF.md").read_text();split=canonical.index("## Work board (")
prefix=canonical[:split]
prefix=prefix.replace("Required correct-source whole gate L6-REPAIRED-ACCEPTANCE NEXT on existingb29 pinnedarchive","Required correct-source whole gate L6-REPAIRED-ACCEPTANCE RUNNING session20940 on existingb29 pinnedarchive")
extra="""- **PR14 R12 diagnostic exact1 CLAIMED:** tests/unit/ctl/test_risk_command.py before68c11c35,
  existingV2eb93/candidate441fe334 independently reviewedMV14d13422 CLOSED, not a newdesign.
  Claim phase5-continuation/E0/r12-diagnostic-claim/claim.json; ROOT static/type thenapply
  onlyafterclaimsynchronization. Native next only originalPAPERpublicgraph+explicitbook2once.
  All originalpredicate/clock/argv/identityfences unchanged; profiler observation cannot prove
  originaluninstrumentedcause. No productfix/wholeE0GREEN claim or fullgate replay.
"""
prefix=prefix.replace("- **NEXT:**",extra+"- **NEXT:**",1)
updates=[]
for i,t in enumerate((root,pr)):
 p=t/"docs/HANDOFF.md";raw=p.read_bytes();text=raw.decode();(out/(str(i)+".HANDOFF.before.md")).write_bytes(raw)
 board=text.index("## Work board (");tab=text.index("| Task |",board);rows_end=tab
 for line in text[tab:].splitlines(keepends=True):
  if not line.startswith("|"):break
  rows_end+=len(line)
 # Same currentcanonicalprefix; preserveall unique branch rows and its historicalsuffix.
 can_tab=canonical.index("| Task |",split);can_end=can_tab
 for line in canonical[can_tab:].splitlines(keepends=True):
  if not line.startswith("|"):break
  can_end+=len(line)
 can_rows=canonical[can_tab:can_end].splitlines();seen={x.split("|")[1].strip() for x in can_rows[2:]};oldrows=text[tab:rows_end].splitlines()
 for line in oldrows[2:]:
  if line.split("|")[1].strip() not in seen:can_rows.append(line)
 state=" CLAIMED exact1 test_risk_command.py68c11c35; existingV2eb93/candidate441fe334/MVpeer14d13422CLOSED. Source AFTERclaimsync; ROOTscopedstatic/type thenapply/checkpoint/native2originalfailednodesonce. OriginalE0RED2R12/raw4b1b retained; no clock/limits/nativeidentitywaiver/wholegate replay/originalcauseproof. "
 ix=[j for j,x in enumerate(can_rows) if x.startswith("| P5 E0 independent guardrail preparation |")];assert len(ix)==1
 parts=can_rows[ix[0]].split("|");parts[2]=" win-naji; Codex01a16a93 ROOT / MVsourcepeer; SAMEPR14 ";parts[3]=state;can_rows[ix[0]]="|".join(parts)
 suffix=text[rows_end:]
 suffix=re.sub(r"^## Now \(([^\n]*)",r"## Historical checkpoint (former Now; \1",suffix,flags=re.M)
 suffix=re.sub(r"^## Work board \(([^\n]*)",r"## Historical work board (\1",suffix,flags=re.M)
 new=prefix+canonical[split:can_tab]+"\n".join(can_rows)+"\n"+suffix
 lines=new.splitlines();si=next(j for j,x in enumerate(lines) if x.startswith("- UserEvent "))
 lines[si]="- UserEvent \u0641\u064a \u0627\u0644\u062e\u0627\u0645\u0633\u0629 \u0627\u062c\u062a\u0627\u0632133\u062d\u0627\u0644\u0629 \u0641\u0639\u0644\u064a\u0629\u061b \u0645\u0631\u0634\u062d \u0646\u0637\u0627\u0642\u0647 \u064a\u064f\u0635\u0644\u062d \u0645\u0644\u0627\u062d\u0638\u062a\u064a \u0627\u0644\u0645\u0631\u0627\u062c\u0639\u0629 \u0642\u0628\u0644 \u0627\u0644\u062a\u0637\u0628\u064a\u0642. \u062a\u0634\u062e\u064a\u0635 R12 \u0627\u0644\u0645\u062d\u0641\u0648\u0638 \u0641\u064a PR14 \u0645\u0631\u0627\u062c\u0639 \u0648\u0645\u062d\u062c\u0648\u0632 \u0644\u0644\u0641\u062d\u0635 \u0648\u0627\u0644\u062a\u0637\u0628\u064a\u0642\u061b \u0627\u0644\u062e\u0627\u0645\u0633\u0629 \u0644\u064a\u0633\u062a \u0645\u0643\u062a\u0645\u0644\u0629."
 new="\n".join(lines)+"\n";assert sum(x.startswith("## Now (") for x in new.splitlines())==1
 assert p.read_bytes()==raw;p.write_text(new,encoding="utf-8",newline="\n")
 for args in [("diff","--check","--","docs/HANDOFF.md"),("add","--","docs/HANDOFF.md"),("commit","-m","docs: claim bounded R12 diagnostics after independent source review")]:subprocess.run(["git","-c","core.fsmonitor=false",*args],cwd=t,check=True)
 branch=git(t,"branch","--show-current");updates.append({"branch":branch,"head":git(t,"rev-parse","HEAD")})
 (out/"receipt.json").write_text(json.dumps({"updates":updates,"claim_sha256":sha(out/"claim.json"),"native":0,"source":"PENDING_SYNC","archivedoldbranchdocs":True},indent=2)+"\n",encoding="utf-8")
 subprocess.run(["git","-c","core.fsmonitor=false","push","origin",branch],cwd=t,check=True)
print(json.dumps({"updates":updates,"claim":sha(out/"claim.json")}),flush=True)
