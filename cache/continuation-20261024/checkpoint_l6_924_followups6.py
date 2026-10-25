from pathlib import Path
import hashlib,json,subprocess,ast
root=Path(r"C:/Users/NSDAA/CRYPTO");linux=Path(r"C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO");p5=root/".claude/worktrees/codex-p5-e1-vocabulary"
base=root/".cache/continuation-20261024";b=base/"linux-runtime-reconciliation";out=b/"l6-924-followups-source-checkpoint";assert not out.exists();out.mkdir()
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def git(t,*args):return subprocess.check_output(["git","-c","core.fsmonitor=false",*args],cwd=t,text=True,encoding="utf-8").strip()
def pin(p,s):assert sha(p)==s,str(p);return json.loads(p.read_text())
d=pin(b/"l6-924-static-candidate/source-ready.json","90fd77b69203c08c813ea9cfef0a5e87a354c4a53712111a00e925ec09c5b9e3")
pin(b/"l6-924-static-candidate/mv14-independent-review.json","83a8a92eff53a88b64cff4484307ee7387fc749dddb6645ae6c3df24d5aa4f6c")
paper=pin(b/"l6-paper-failure-diagnostic-candidate/proof/source-ready.json","a66d3ffad277b94db435e6e9bf287a56e87d60191e039de5d548783d9e793ed5")
pin(b/"l6-paper-failure-diagnostic-candidate/proof/root-independent-review.json","e76168a244c855ccc408041a03a84d8cc8d5ef6d60a8a0779e27ba19d1bde6bf")
sources={r["path"]:(Path(r["candidate"]),r["sha256"],r["before_sha256"]) for r in d["files"]}
for r in paper["files"]:sources[r["path"]]=(Path(r["cache_source"]),r["sha256"],r["before_sha256"])
assert len(sources)==6
for n,(p,d,before) in sources.items():
    assert sha(p)==d and sha(linux/n)==before,n
    if n.endswith(".py"):ast.parse(p.read_text())
    backup=out/"before"/n;backup.parent.mkdir(parents=True,exist_ok=True);backup.write_bytes((linux/n).read_bytes())
assert git(linux,"rev-parse","HEAD")=="33d00d2953817c96c084ce1e0da218bb0bc65c48"
assert not git(linux,"status","--porcelain") and not git(root,"status","--porcelain") and not git(p5,"status","--porcelain")
arm=json.loads((base/"linux-archives/L6-RECOVERY-FINAL-SOURCE/arm64-L6-RECOVERY-ARM-result.json").read_text())
assert arm["exit"]==0 and arm["source_unchanged"] and arm["log_sha256"]=="610a50c09333f24565bd923d045c7b20351680f9d5df656c6b79cd6775701871"
scopeproposal=base/"phase5-continuation/E1-user-events-implementation/scope-and-events-proposal/kr4-readonly-review/proposal.json"
assert sha(scopeproposal)=="05ec31f3e1b37c729128c8aaa8b91074efcd9511aeac9cb7af8c4946e6dfe6ad"
p5pins={"tests/architecture/rules/scope.py":"400c6d92c79e048ffeac975738bbaebc4a6f1d2c7c835522ecf1966d3d43242d","tests/architecture/test_tripwires.py":"3a7b1c8f18838665b4ccd74869a584bc40fb33d44e1632a20bfeb77398e80647"}
assert all(sha(p5/n)==s for n,s in p5pins.items())
claim={"status":"CLAIMED_SOURCE_AFTER_SYNC","branch":"codex/p5-e1-vocabulary SAMEPR15","owner":"ROOT/kr4_review author; MVindependentpeer","preimages":p5pins,"authority":{"originalproposal":"78c4b21f23dc7921999aa9394de4ea1150176114a1d40aaf998d363c30fdd427","readonlyreview":"05ec31f3e1b37c729128c8aaa8b91074efcd9511aeac9cb7af8c4946e6dfe6ad","unchangedUserEvents":"c46eb8157b2a8704a78098c7dca3af20e1d839ef38104fdd08e3d9c452ee53d3","native133":"b8bbad93/3a082637"},"constraints":"Appendonly3exactSTREAMschema rows; old5TRADErows/regex/scanner/apply/unused logic preserved. Independent sorted8literalpins/count plus exact4ASTroles/nativeclass/base/stamp/exact8union/canonicalbindings and rebinding/payload/call/constructor/default/extra/shadow/copyfile negatives. ActualrawlistenKeyread/write/payload/privateHTTP remainsRED. UserEvent2andVenueEvents untouched/no133replay/nofullE1acceptance."}
(out/"p5-userevent-scope-claim.json").write_text(json.dumps(claim,indent=2)+"\n",encoding="utf-8")
prepared=[]
for number,t in enumerate((linux,root,p5)):
    p=t/"docs/HANDOFF.md";raw=p.read_bytes();text=raw.decode("utf-8");(out/(str(number)+".HANDOFF.before.md")).write_bytes(raw)
    text=text.replace("فحص المصدر المصحح ما زال جاريًا.","نجح ARM للمصدر المصحح1321حالة؛ بقيت نتيجة البوابة الكاملة ومعالجة حالة PAPER.")
    a=text.index("## Now (");z=text.index("## Work board (",a);now=text[a:z]
    now=now.replace("L6-RECOVERY-FINAL gate and L6-RECOVERY-ARM use unchanged\n  official profiles/limits;", "L6-RECOVERY-FINAL gate uses unchanged\n  official profiles/limits; ARM actuallyfinished1321PASS/0skip/all1301pins,\n  raw610a50c09333f24565bd923d045c7b20351680f9d5df656c6b79cd6775701871;")
    now=now.replace("- **924 follow-up exact6 paths CLAIMED:**", "- **924 follow-up exact6 paths SOURCE-APPLIED after independent review:**")
    now=now.replace("  test_paper_engine_end_to_end.py failure-only originalassert diagnostic. Source AFTERsync.","""  test_paper_engine_end_to_end.py failure-only originalassert diagnostic.
  ROOT5ready90fd77b6/MVpeer83a8a92e CLOSED plus paperready a66d3ffa/ROOTpeere76168a2 CLOSED
  now applied. Claims+extension byteexactsync62060e19. Six deterministic fixes preserve all old
  production rules/assertions; paper is diagnostic only, original CALC_FAILURE causeUNKNOWN.
  Next6failed+directlyaffectednote/GLreverse controls only; originalSIMULATIONA diagnostic once.
  No whole-gate restart before actual repair results and complete current findings disposition.""")
    extra="""- **P5 UserEvent schema scope exact2 CLAIMED:** only PR15 scope.py/test_tripwires.py,
  pins/proposal05ec31f3 in l6-924-followups-source-checkpoint/p5-userevent-scope-claim.json.
  KR4 cache author/MV independentpeer, source AFTERclaimsync. Three exactSTREAM schema rows
  plus canonical-binding/exact4ASTroles/class/base/stamp/8typeunion guards and negative controls;
  old5TRADErows/rawscanner/apply/unused unchanged. No actuallistenKey access/payload permission,
  no UserEvent producer/133replay/VenueEvents change; fullE1 remainsOPEN.
"""
    now=now.replace("- **NEXT:**",extra+"- **NEXT:**",1)
    now=now.replace("collect finalL6/ARM results without duplicate runs; prepare strictgate3/sourceL721", "check the6followups/onepaperdiagnostic and collect finalL6 result without duplicate runs; retainARM1321/prepare strictgate3/sourceL721")
    text=text[:a]+now+text[z:]
    states={
    "Linux L6 924 deterministic integration failures":" SOURCE APPLIED ROOT5ready90fd77b6/MVpeer83a8a92e: SBexpectedpair/UTF8literal/5falseOSmarkers(GL4+SEC1)/CLIPBOARD_NOTEexplicitWindowsCLIENTsafeguards+Linuxservertext. Alloldasserts/fixturebytes/numbers/rules preserved. Native6failed+directlyaffectedcontrols NEXT; no wholeGREENyet. ",
    "Linux L6 paper SIMULATION diagnostic":" SOURCE APPLIED diagnostic1a050bd1d/readya66d/ROOTpeere761; onlyoriginalassertmessage actualnotes+originalscalarvalues, no newclock/packet/configcalls, oldpredicate/successASTexact. OriginalCALC_FAILUREcauseUNKNOWN; nextoriginalSIMULATIONlegA once, no product/clock/limitfixclaim. ",
    "Linux ARM vault spot coverage":" ACTUALARM1321PASS/0skip/all1301pins f713/raw610a50c0 afterrecovery/typedfix; previous1278on924 retainedhistorical. Allspot18modules/limitsunchanged; forthcomingtestUTF8literalonlydoesnotrewritecrypto. FullL6gateacceptance stillOPEN. "
    }
    lines=text.splitlines()
    for task,state in states.items():
        inds=[i for i,x in enumerate(lines) if x.startswith("| "+task+" |")];assert len(inds)==1,task
        parts=lines[inds[0]].split("|");parts[3]=state;lines[inds[0]]="|".join(parts)
    text="\n".join(lines)+"\n";marker="|---|---|---|\n";pos=text.index(marker,text.index("## Work board ("))+len(marker)
    text=text[:pos]+"| P5 UserEvent STREAM schema scope | win-naji; Codex01a16a93 ROOT / kr4_review author / MVpeer; SAME PR15 | CLAIMED exact2 scope.py400c6d92/test_tripwires3a7b1c8f via proposal05ec/old78c4. Source AFTERsync; append3schemaGRANTS +literal8pin andexact4ASTrole/canonicalshape guards. Realrawsecretpayload/read/write remainsRED; noUserEvent2change/133replay/VenueEvents/wholeE1claim. |\n"+text[pos:]
    prepared.append((t,p,raw,text))
for t,p,raw,text in prepared:assert p.read_bytes()==raw
for n,(p,d,before) in sources.items():(linux/n).write_bytes(p.read_bytes())
updates=[]
for t,p,raw,text in prepared:
    assert p.read_bytes()==raw;p.write_text(text,encoding="utf-8",newline="\n")
    paths=["docs/HANDOFF.md"]+list(sources) if t==linux else ["docs/HANDOFF.md"]
    for args in [("diff","--check","--",*paths),("add","--",*paths),("commit","-m","fix: reconcile Linux gate contracts, encoding and platform-history context")]:
        subprocess.run(["git","-c","core.fsmonitor=false",*args],cwd=t,check=True)
    branch=git(t,"branch","--show-current");updates.append({"branch":branch,"head":git(t,"rev-parse","HEAD")})
    record={"updates":updates,"files":{n:d for n,(_,d,_) in sources.items()},"preimages":{n:s for n,(_,_,s) in sources.items()},"ROOT5peer":"83a8a92eff53a88b64cff4484307ee7387fc749dddb6645ae6c3df24d5aa4f6c","paperpeer":"e76168a244c855ccc408041a03a84d8cc8d5ef6d60a8a0779e27ba19d1bde6bf","ARM1321":arm,"P5scopeclaim_sha256":sha(out/"p5-userevent-scope-claim.json"),"P5source_release":"PENDING_SYNC","new_native_type":"PENDING"}
    (out/"receipt.json").write_text(json.dumps(record,indent=2)+"\n",encoding="utf-8")
    subprocess.run(["git","-c","core.fsmonitor=false","push","origin",branch],cwd=t,check=True)
print(json.dumps(record),flush=True)