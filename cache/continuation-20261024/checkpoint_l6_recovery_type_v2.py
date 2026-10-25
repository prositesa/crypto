from pathlib import Path
import hashlib,json,subprocess
root=Path(r"C:/Users/NSDAA/CRYPTO");tree=Path(r"C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO")
base=root/".cache/continuation-20261024/linux-runtime-reconciliation";out=base/"l6-recovery-type-v2-source-checkpoint";assert not out.exists();out.mkdir()
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def git(t,*a):return subprocess.check_output(["git","-c","core.fsmonitor=false",*a],cwd=t,text=True,encoding="utf-8").strip()
ready=base/"reinitialize-owner-candidate-v2/proof/source-ready.json";assert sha(ready)=="5dde391379a223f639fde4500277f0e70c524dcd90c0daca8b51653c07bd32df"
d=json.loads(ready.read_text());peer=base/"reinitialize-owner-candidate-v2/proof/mv14-independent-review.json";assert sha(peer)=="b52133ed70a32da8b3b20e0cddefb5c2ba0054e39abfc8a7830c3de6b09a3f11"
for r in d["files"]:
    assert sha(tree/r["path"])==r["preimage_sha256"]
    assert sha(Path(d["candidate_root"])/r["path"])==r["candidate_sha256"]
    p=out/"before"/r["path"];p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes((tree/r["path"]).read_bytes())
assert git(tree,"rev-parse","HEAD")=="d7a2ad00fd53f7ae08c7cd144cb8afc7a5e18158"
assert not git(tree,"status","--porcelain") and not git(root,"status","--porcelain")
native=json.loads((root/".cache/continuation-20261024/linux-archives/L6-RECOVERY-SOURCE/L6-RECOVERY70/result.json").read_text());assert native["exit"]==0 and native["source_unchanged"] and native["log_sha256"]=="fac04f7f530063206e570f2531a08f35a27f6b17b1cdb5d97d77eec1b1d39a5f"
claimpaths=["scripts/linux_gate.py","tests/unit/scaffold/test_linux_gate.py","scripts/linux_ledger.json"];claimpins={n:sha(tree/n) for n in claimpaths}
claim={"status":"CLAIMED_CACHE_PREPARATION_SOURCE_AFTER_SYNC_APPLY_AFTER_L6_ACCEPTANCE","owner":"ROOT/handoff_audit; KR4/MVpeer","preimages":claimpins,"scope":"L7 strict gate/baseline+transition ledger retirement, distinct from frozen legacy21","policy":"No ledger exceptions. Preserve all non-ledger report/exit/count/floor/infra/resource/timeout/slot/lock/native profiles and old non-ledger assertion oracles. Keep PASSED_FLOOR unchanged. Explicit nonWindows skip allowset starts empty because current L7 removes all existing Windows-only skips; no silent new skip acceptance. Delete only obsolete ledger/baseline feature and its dedicated policy tests, add independent strict rejection tests/mutants.","release":"PENDING_SYNC"}
(out/"l7-strict-claim.json").write_text(json.dumps(claim,indent=2)+"\n",encoding="utf-8")
prepared=[]
for number,t in enumerate((tree,root)):
    p=t/"docs/HANDOFF.md";raw=p.read_bytes();text=raw.decode("utf-8");(out/(str(number)+".HANDOFF.before.md")).write_bytes(raw)
    text=text.replace("فحصهما الفعلي هو التالي، ولا دمج قبل قبولهما.","اجتازت70حالة فعلية تشمل6انقطاعات SIGKILL. تصحيح الأنواع المراجَع مطبق وفحصه49هو التالي؛ لا دمج قبل البوابة المطلوبة للمصدر النهائي.")
    a=text.index("## Now (");b=text.index("## Work board (",a);now=text[a:b]
    old="""  reports retain true publication facts. Source peers are closed; actual49mypy and focused
  CLI27+owner43 static-expected cases NEXT, actual collection/results decide, no fake native pass."""
    new="""  reports retain true publication facts. Actual d7a2ad00/all1301pins: focused70PASS/0skip
  (27CLI+43owner including6SIGKILL), rawfac04f7f530063206e570f2531a08f35a27f6b17b1cdb5d97d77eec1b1d39a5f.
  Initial selection-helper KeyError stopped before any test, corrected to actual owner-plan tests/node
  schema;0native on failed setup, original helper retained. ActualWT49 on d7 was RED5, all ownedpair,
  rawb7065605ab4d742db0f65a57fec9f94e7c8135a8ab4c8de038e5184ad88ac8c1.
  Type-onlyV2/5dde3913 peerb52133ed now APPLIED: local list annotation, defining imports with
  true owner consumer identity, fixed same sentinel Path. Coherentactual-context shadowmypy2PASS/
  raw0c37c415,50pins unchanged; fresh actualWT49 NEXT. Reuse70 with explicit type-delta
  qualification, no new exactbyte native credit/70replay. No production-runtime behavior change."""
    assert old in now;now=now.replace(old,new)
    now=now.replace("CLI27/owner43 new+affected controls, retaining old bounded/ARM924 source qualifications.","retain actual70 and obtain actualWT49 after applied type-only2; keep old bounded/ARM924 source qualifications.")
    now=now.replace("frozen5aae815a with guardV2eed4 and DOCONLYV3b1e7; ROOT peer pending overlays, no native yet.","frozen5aae815a with guardV2eed4 and DOCONLYV3b1e7; ROOT overlaypeer4d4c71fb CLOSED, no native yet.")
    extra="""- **L7 strict gate exact3 paths CLAIMED for cache preparation only:** scripts/linux_gate.py,
  tests/unit/scaffold/test_linux_gate.py and scripts/linux_ledger.json; preimages and constraints
  in l6-recovery-type-v2-source-checkpoint/l7-strict-claim.json. Handoff author, ROOT apply/
  coordination, independent KR4/MV review. Source AFTER claim sync; apply AFTER repairedL6
  acceptance. Retire only obsolete transition ledger/baseline feature and dedicated tests;
  preserve non-ledger report/exit/infra/count/floor/limits/resources/timeouts/slots/locks and
  assertion oracles. Do not lower PASSED_FLOOR or invent skipped-case exceptions; explicit
  nonWindows allowset initiallyempty. Legacy21 excludes these paths.
"""
    now=now.replace("- **NEXT:**",extra+"- **NEXT:**",1)
    text=text[:a]+now+text[b:]
    rows={
    "Linux L6 restore human confirmation":" BOUNDED ACTUAL70PASSd7/1301pins/rawfac04f7f (27CLI+43owner), producerCLIbd38/peera1d7 unchanged. All70oldCLIasserts preserved; exactRESTORE/REPLACE guards tested. TypeonlyownerV2applied, finalactual49NEXT; whole finalsourcegates remain before merge. ",
    "Linux L6 lost-key replacement archive":" BOUNDED ACTUAL43owner cases within70PASSd7/rawfac04f7f incl6SIGKILL, durablearchive/currentrole/uncertaincleanup proofs. V2type-only3886/a32c ready5dde peerb521 nowapplied; shadowmypy2GREEN50pins/raw0c37, actual49NEXT. Retain70qualified/noreplay, old32kernels/createASTexact. ",
    "Linux L7 legacy backend retirement":" SOURCE PEER CLOSED cache21ready5aae+V2guardeed4+V3DOCONLYb1e7/ROOTpeer4d4c71fb. Allportableoldoracles+9commandflow retained, new24guardcontrols unexecuted. No trackedapply/type/native before repairedL6acceptance; strictgate3separatelyclaimed. "
    }
    lines=text.splitlines()
    for task,state in rows.items():
        ids=[i for i,x in enumerate(lines) if x.startswith("| "+task+" |")];assert len(ids)==1,task
        parts=lines[ids[0]].split("|");parts[3]=state;lines[ids[0]]="|".join(parts)
    text="\n".join(lines)+"\n";marker="|---|---|---|\n";pos=text.index(marker,text.index("## Work board ("))+len(marker)
    text=text[:pos]+"| Linux L7 strict gate retirement | win-naji; Codex01a16a93 ROOT / handoff_audit; independent KR4/MVpeer | CLAIMED exact3 gate/scriptledger/scaffoldtests in l7-strict-claim.json; cache source AFTER claimsync, no apply before L6acceptance. Remove obsolete ledger/baseline only; preserve all nonledger report/exit/infra/count/floor/resource/timeout/slot/lock invariants and oldoracles. No passed-floor reduction or silent skips. |\n"+text[pos:]
    prepared.append((t,p,raw,text))
for t,p,raw,text in prepared:assert p.read_bytes()==raw
for r in d["files"]:(tree/r["path"]).write_bytes((Path(d["candidate_root"])/r["path"]).read_bytes())
updates=[]
for t,p,raw,text in prepared:
    assert p.read_bytes()==raw;p.write_text(text,encoding="utf-8",newline="\n")
    paths=["docs/HANDOFF.md"]+([r["path"] for r in d["files"]] if t==tree else [])
    for args in [("diff","--check","--",*paths),("add","--",*paths),("commit","-m","vault: close bounded recovery proof and correct strict type bindings")]:
        subprocess.run(["git","-c","core.fsmonitor=false",*args],cwd=t,check=True)
    branch=git(t,"branch","--show-current");updates.append({"branch":branch,"head":git(t,"rev-parse","HEAD")})
    record={"updates":updates,"files":{r["path"]:r["candidate_sha256"] for r in d["files"]},"preimages":{r["path"]:r["preimage_sha256"] for r in d["files"]},"peer_sha256":sha(peer),"native70":native,"reuse_qualification":"Onlyproducerannotation/testnativebindingidentity+samePath; oldruntime/assertionASTpreserved; no newnativeafteroverlay/no70replay","new_claim3":claimpins,"actual49":"PENDING"}
    (out/"receipt.json").write_text(json.dumps(record,indent=2)+"\n",encoding="utf-8")
    subprocess.run(["git","-c","core.fsmonitor=false","push","origin",branch],cwd=t,check=True)
print(json.dumps(record),flush=True)