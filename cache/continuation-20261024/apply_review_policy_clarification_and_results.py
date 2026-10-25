from pathlib import Path
from decimal import Decimal
import hashlib,json,subprocess,re
root=Path("C:/Users/NSDAA/CRYPTO");linux=Path("C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO");p5=root/".claude/worktrees/codex-p5-e1-vocabulary";e0=root/".claude/worktrees/codex-p5-e0-guardrails"
base=root/".cache/continuation-20261024";claim=base/"phase5-continuation/venue-events-and-r12-v4-source-checkpoint/review-policy-agents-claim.json"
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def git(t,*a):return subprocess.check_output(["git","-c","core.fsmonitor=false",*a],cwd=t,text=True,encoding="utf-8").strip()
assert sha(claim)=="ad0109a57066ac6e3ea017fccda5125b23a5d385e93188b5b1174e9a1c74f423"
remote=git(root,"ls-remote","origin","refs/heads/sync-state").split()[0]
blob=subprocess.run(["git","-c","core.fsmonitor=false","show",remote+":cache/continuation-20261024/phase5-continuation/venue-events-and-r12-v4-source-checkpoint/review-policy-agents-claim.json"],cwd=root,capture_output=True)
if blob.returncode:print(json.dumps({"status":"PENDING_POLICY_CLAIM_SYNC","remote":remote}),flush=True);raise SystemExit(0)
assert blob.stdout==claim.read_bytes()
out=base/"review-policy-agents-clarification";assert not out.exists();out.mkdir()
release={"status":"RELEASED_VERIFIED_REMOTE_BYTEEXACT","sync_state":remote,"claim_sha256":sha(claim)}
(out/"source-release.json").write_text(json.dumps(release,indent=2)+"\n",encoding="utf-8")
policy=(
"- Independent review (user, 2026-10-24; readme-answers.md, \"Cancel the per-slice\n"
"  independent-review blocking rule\"): per-slice peer review is NOT a blocking requirement.\n"
"  Continue claimed source changes and their meaningful checks without waiting for another\n"
"  assistant to review every small delivery or formatting repair. Carry review debt explicitly\n"
"  into ONE later integrated batch review of all delivered work before merge. Existing review\n"
"  evidence remains reusable. The merge precondition \"independent review is closed\" refers\n"
"  to that batch review. Required authoritative gates, mutation/phase acceptance, exact source\n"
"  identity, file ownership and verified merge rules remain in force; this waives none of them.\n\n"
).encode()
roots=[p5,e0,root,linux,root/".claude/worktrees/kimi-p6-chatgpt",root/".claude/worktrees/codex-kr6-public-foundation"]
before=(root/"AGENTS.md").read_bytes();assert hashlib.sha256(before).hexdigest()=="1ae676d25cb839674c973aaa5a670a678f692e0f6eb07026800ab6928538a983"
anchor=b"- Pull requests (user, 2026-10-24,";assert before.count(anchor)==1;after=before.replace(anchor,policy+anchor,1)
assert after.replace(policy,b"",1)==before
for t in roots:assert not git(t,"status","--porcelain") and (t/"AGENTS.md").read_bytes()==before,str(t)
(out/"AGENTS.before.md").write_bytes(before)
venue=json.loads((base/"linux-archives/P5-VENUEEVENTS-SOURCE/P5-VENUEEVENTS-ABI2/result.json").read_text());assert venue["exit"]==0 and venue["source_unchanged"] and venue["pins"]==1294
r12=json.loads((base/"linux-archives/P5-R12-DIAGNOSTIC-V4-SOURCE/P5-R12-JSON-A2/result.json").read_text());assert r12["exit"]==1 and r12["source_unchanged"] and r12["pins"]==1283
log=(base/"linux-archives/P5-R12-DIAGNOSTIC-V4-SOURCE/P5-R12-JSON-A2/run.log").read_text();observed=[]
for line in log.splitlines():
 if line.startswith('{"r12_failure_evidence":'):
  value=json.loads(line)["r12_failure_evidence"];g=value["actual_gate_operands"];value["derived_top_age_ns"]=g["now_utc_ns"]-g["top_at"];value["derived_top_age_seconds"]=str(Decimal(value["derived_top_age_ns"])/Decimal(1000000000));observed.append(value)
assert len(observed)==2;assert [x["derived_top_age_ns"] for x in observed]==[13466672646,12352890597]
(out/"R12-observed-approved-fields.json").write_text(json.dumps({"qualification":"PROFILEDobservationsonly, originaluninstrumentedcauseUNKNOWN, no newnative/statecalls","native":r12,"observed":observed},indent=2)+"\n",encoding="utf-8")
canonical=(root/"docs/HANDOFF.md").read_text();board=canonical.index("## Work board (");tab=canonical.index("| Task |",board);end=tab
for line in canonical[tab:].splitlines(keepends=True):
 if not line.startswith("|"):break
 end+=len(line)
prefix=canonical[:board]
prefix=prefix.replace("  Ordinarydef scopedAsyncIterator[originalUserEvent], no private-lifecycle/backend/reconcile/\n  credentialIO. ActualNEXT onlynewABI1+directimportfence1, no133/56/SCOPE1replay. FinalONE","  Ordinarydef scopedAsyncIterator[originalUserEvent], no private-lifecycle/backend/reconcile/\n  credentialIO. ACTUALnewABI1+directimportfence1:2PASS/0skip/sourcef99ec4b5/all1294pins,\n  raw45044f67f08ce2c32791fce3563f50c6aa6841eace0074d3b21d65b380861192.\n  Session56544consumed; no133/56/SCOPE1replay. FinalONE")
prefix=prefix.replace("  onchangeddiagnostic source to expose operands, no automaticretry/productfix/wholetypesGREEN.","""  ACTUALV4legA2FAIL/sourcea083/all1283pins/rawd180e2da169d667dffd94bb1047ccee86adf3eea473aeda91a73f6f6322c3b65.
  Session32447consumed. PubliconlyLIQUIDITY_UNKNOWN: topage13.466672646s vsmax4s;
  explicitbooktopage12.352890597s; ownedclockbefore/afterunusable/selectedNone/
  selection_stableFalse/state_reasons_stableFalse. FullapprovedJSON saved, no ellipsis.
  QUALIFICATION: profiling may altertiming; originaluninstrumentedcauseUNKNOWN, no productfix.
  V4parallelMVdeltafe310d3d CLOSED, not a sourcewait/finalbatchsubstitute. Handoffread-only
  causal audit nowchecks actualinput-retention fixture seam and_owned_reading/_projectfacts
  withoutwholecommandprofiling. No automaticretry/limitrelax/wholetypesGREEN.""")
prefix=prefix.replace("  AGENTS.md exact1 coordinationclarification CLAIMED onexisting6branches, preimage1ae676d2,\n  review-policy-agents-claim.json; source AFTERclaimsynchronization. No newuserdecision.","  AGENTS.md exact1 clarification nowSOURCE-APPLIED onexisting6branches afterverifiedclaim\n  "+remote[:12]+"/ad0109a5. Onlyexisting893-907 policytext added; allotherbytes preserved.\n  No newuserdecision or product/gatewaiver; ONE integratedreviewdebt stays explicit.")
prefix=prefix.replace("and run appliedVenueEvents2 +failedR12diagnostic2 once; no successfulcohort replay.","and finish IMAGE2/static/native +R12causal source audit; preserveVenue2/133/56/SCOPE1.")
ls=prefix.splitlines()
for i,x in enumerate(ls):
 if x.startswith("- UserEvent ") or x.startswith("- نجحت ضوابط ") or x.startswith("- ربط VenueEvents"):ls[i]="- \u0646\u062c\u062d \u0631\u0628\u0637 VenueEvents \u0628\u0627\u062e\u062a\u0628\u0627\u0631\u064a\u0646 \u0641\u0639\u0644\u064a\u064a\u0646\u061b \u0646\u062c\u0627\u062d\u0627\u062a UserEvent133 \u0648\u0636\u0648\u0627\u0628\u0637\u064756 \u0648\u0645\u0627\u0633\u062d \u0627\u0644\u0646\u0637\u0627\u0642 \u0645\u062d\u0641\u0648\u0638\u0629. \u062a\u0634\u062e\u064a\u0635 R12 \u0623\u062b\u0628\u062a \u062a\u0642\u0627\u062f\u0645\u064b\u0627 \u062a\u062d\u062a \u0627\u0644\u062a\u062a\u0628\u0639\u060c \u0648\u0633\u0628\u0628 \u0627\u0644\u0641\u0634\u0644 \u0627\u0644\u0623\u0635\u0644\u064a \u0645\u0627 \u0632\u0627\u0644 \u0642\u064a\u062f \u0627\u0644\u0639\u0632\u0644. \u0648\u064f\u0636\u0651\u062d\u062a \u0642\u0648\u0627\u0639\u062f \u0627\u0644\u0645\u0631\u0627\u062c\u0639\u0629: \u0627\u0644\u062a\u0646\u0641\u064a\u0630 \u064a\u062a\u0642\u062f\u0645 \u0628\u0641\u062d\u0648\u0635\u0647\u060c \u0648\u0627\u0644\u0645\u0631\u0627\u062c\u0639\u0629 \u0627\u0644\u0645\u062c\u0645\u0639\u0629 \u062a\u0633\u0628\u0642 \u0627\u0644\u062f\u0645\u062c."
prefix="\n".join(ls)+"\n\n";rows=canonical[tab:end].splitlines();states={
"P5 VenueEvents scoped iterator port":" BOUNDED CLOSED actual2LinuxPASS0skip/sourcef99ec4b5/all1294pins/raw45044f67; producerdfa4/testd8ba ready5a4e/staticshadow2GREEN/originalROOTproposalpeer5657 retained. Old7tests/Read18Write7/deadlines/133/56/SCOPE1 not replayed. ONEfinalbatch/E1mutations/fullgate/private lifecycle remainOPEN. ",
"P5 E0 independent guardrail preparation":" V4diagnostic ACTUAL2FAIL/sourcea083/all1283pins/legA/rawd180e2da. Publictopage13.466672646s>4s; explicit12.352890597s+ownedclockunusable/selectedNone. FullallowlistedJSON captured; profiledobservations NOToriginalcauseproof. Handoffread-only fixture-seam/ownedclockaudit next; V4parallelpeerfe310dCLOSED; no retry/productlimit/oraclechange orfullE0GREEN. ",
"Per-slice review workflow rule clarification":" SOURCE APPLIED AGENTS.md onexisting6branches afterbyteexactsyncclaimad0109a5/"+remote[:12]+". Existinguser893-907 only: claimedroutinefixes/checks continuewithoutmicro-peerwait, explicitreviewdebtclosedbyONEintegratedbatchbeforemerge; allgates/sourceidentity/ownership unchanged. No testsneededfordoc-only clarification. "
}
for task,state in states.items():
 ix=[i for i,x in enumerate(rows) if x.startswith("| "+task+" |")];assert len(ix)==1
 parts=rows[ix[0]].split("|");parts[3]=state;rows[ix[0]]="|".join(parts)
prepared=[]
for i,t in enumerate(roots):
 p=t/"docs/HANDOFF.md";raw=p.read_bytes();text=raw.decode();(out/(str(i)+".HANDOFF.before.md")).write_bytes(raw)
 b=text.index("## Work board (");a=text.index("| Task |",b);z=a
 for line in text[a:].splitlines(keepends=True):
  if not line.startswith("|"):break
  z+=len(line)
 rs=list(rows);seen={x.split("|")[1].strip() for x in rows[2:]}
 for line in text[a:z].splitlines()[2:]:
  if line.split("|")[1].strip() not in seen:rs.append(line)
 suffix=text[z:];suffix=re.sub(r"^## Now \(([^\n]*)",r"## Historical checkpoint (former Now; \1",suffix,flags=re.M);suffix=re.sub(r"^## Work board \(([^\n]*)",r"## Historical work board (\1",suffix,flags=re.M)
 new=prefix+canonical[board:tab]+"\n".join(rs)+"\n"+suffix;assert sum(x.startswith("## Now (") for x in new.splitlines())==1
 prepared.append((t,p,raw,new))
updates=[]
for t,p,raw,new in prepared:
 assert p.read_bytes()==raw and (t/"AGENTS.md").read_bytes()==before
 (t/"AGENTS.md").write_bytes(after);p.write_text(new,encoding="utf-8",newline="\n")
 for args in [("diff","--check","--","AGENTS.md","docs/HANDOFF.md"),("add","--","AGENTS.md","docs/HANDOFF.md"),("commit","-m","docs: enforce nonblocking slice workflow and record focused results")]:subprocess.run(["git","-c","core.fsmonitor=false",*args],cwd=t,check=True)
 branch=git(t,"branch","--show-current");updates.append({"branch":branch,"head":git(t,"rev-parse","HEAD")})
 receipt={"updates":updates,"AGENTS_before":hashlib.sha256(before).hexdigest(),"AGENTS_after":hashlib.sha256(after).hexdigest(),"only_policyaddition_allotherbytesexact":True,"claimrelease":release,"Venue2":venue,"R12V4":r12,"R12observedJSON":sha(out/"R12-observed-approved-fields.json"),"native_replay":0,"L6gate20940":"pinnedb29unchanged, onlydocumentationchangedinWT"}
 (out/"receipt.json").write_text(json.dumps(receipt,indent=2)+"\n",encoding="utf-8")
 subprocess.run(["git","-c","core.fsmonitor=false","push","origin",branch],cwd=t,check=True)
print(json.dumps({"updates":updates,"AGENTS":receipt["AGENTS_after"],"Venue2":"PASS","R12V4":"RED2/profiledcausenotoriginalproof","gate20940":"unchanged"}),flush=True)