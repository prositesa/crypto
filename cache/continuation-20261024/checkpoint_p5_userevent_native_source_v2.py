from pathlib import Path
import hashlib,json,subprocess
root=Path(r"C:/Users/NSDAA/CRYPTO");linux=Path(r"C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO");p5=root/".claude/worktrees/codex-p5-e1-vocabulary"
base=root/".cache/continuation-20261024";out=base/"phase5-continuation/E1/userevent-native-source-checkpoint-v2";assert not out.exists();out.mkdir(parents=True)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def git(t,*a):return subprocess.check_output(["git","-c","core.fsmonitor=false",*a],cwd=t,text=True,encoding="utf-8").strip()
pins={"src/trader_domain/user_events.py":"c46eb8157b2a8704a78098c7dca3af20e1d839ef38104fdd08e3d9c452ee53d3","tests/unit/execution/test_user_events.py":"a574dfb622efb1c80cb13c4bb8a85257a7606be5335ca74c180773107e88d6b8"}
assert git(p5,"rev-parse","HEAD")=="84e83e6a7ab448cabf2e61279ce810a9f9b4a5dd"
status=git(p5,"status","--porcelain");assert sorted(status.splitlines())==sorted("?? "+n for n in pins)
for n,d in pins.items():assert sha(p5/n)==d,n
m=json.loads((base/"linux-runtime-reconciliation/l6-recovery-type-v2-source-checkpoint/actual-worktree-mypy.json").read_text())
assert m["exit"]==0 and m["source49_unchanged"] and m["log_sha256"]=="b1fdd8413863455c6896d811c9ab42dc9256d679a668643bb18df2318c3bc875"
source_raw=(root/"docs/HANDOFF.md").read_bytes();source_text=source_raw.decode("utf-8")
board=source_text.index("## Work board (");prefix=source_text[:board]
prefix=prefix.replace("طھطµط­ظٹط­ ط§ظ„ط£ظ†ظˆط§ط¹ ط§ظ„ظ…ط±ط§ط¬ظژط¹ ظ…ط·ط¨ظ‚ ظˆظپط­طµظ‡49ظ‡ظˆ ط§ظ„طھط§ظ„ظٹط› ظ„ط§ ط¯ظ…ط¬ ظ‚ط¨ظ„ ط§ظ„ط¨ظˆط§ط¨ط© ط§ظ„ظ…ط·ظ„ظˆط¨ط© ظ„ظ„ظ…طµط¯ط± ط§ظ„ظ†ظ‡ط§ط¦ظٹ.","ظ†ط¬ط­ ظپط­طµ ط§ظ„ط£ظ†ظˆط§ط¹49ط¹ظ„ظ‰ ط§ظ„ظ…طµط¯ط± ط§ظ„ظپط¹ظ„ظٹ. ط¨ظˆط§ط¨ط© ط§ظ„ظ‚ط¨ظˆظ„ ط§ظ„ظ†ظ‡ط§ط¦ظٹط© ظˆARM ظ„ظ„ظ…طµط¯ط± ط§ظ„ظ…طµط­ط­ ط¬ط§ط±ظٹط§ظ†ط› ظ„ط§ ط¯ظ…ط¬ ظ‚ط¨ظ„ ظ†طھظٹط¬طھظ‡ظ…ط§.")
prefix=prefix.replace("  qualification, no new exactbyte native credit/70replay. No production-runtime behavior change.","  qualification, no new exactbyte native credit/70replay. No production-runtime behavior change.\n  Fresh actualWT49 onf713 GREEN0errors/all49pins unchanged,\n  rawb1fdd8413863455c6896d811c9ab42dc9256d679a668643bb18df2318c3bc875.")
prefix=prefix.replace("  fresh actualWT49 NEXT.", "  fresh actualWT49 nowGREEN as below.")
prefix=prefix.replace("  Source AFTER claim sync; apply AFTER repairedL6", "  Source RELEASED after verifiedsync-state43e74fa2/claim8e7f91e4 byteexact; apply AFTER repairedL6")
prefix=prefix.replace("  ROOT peer pending overlays, no native yet.","  ROOT overlaypeer4d4c71fb CLOSED, no native yet.")
start=prefix.index("- **NEXT:**")
prefix=prefix[:start]+"""- **Final repaired-source authoritative checks RUNNING:** sourcef713c2c1801b84774ef95332b5ad70c86f00cbcb,
  archive64eaa3f3/all1301pins. L6-RECOVERY-FINAL gate and L6-RECOVERY-ARM use unchanged
  official profiles/limits; logs/process/result files in linux-archives/L6-RECOVERY-FINAL-SOURCE.
  Original924pre-recovery A/B continues naturally; no restart/stop or acceptance donation.
- **P5 UserEvent2 first native component checkpoint:** SAME PR15/claim ROOT+MV. Frozen files
  c46eb815/a574dfb6 and savedready9c0276d9/peer58054ea2 remain exact, no reauthor/review.
  Source checkpoint commits the two existing untracked files unchanged, then immutable native
  selection tests/unit/execution/test_user_events.py only;133staticexpected, actual0/PENDING.
  STREAMSCOPE remains RED4occurrences/3unique ungranted ListenKeyExpired; native functional
  proof is independent, not SCOPE/fullE1 acceptance. STREAM78c4b21f/VenueEvents97534bb0 unapplied.
  No dependency on Linux native-vault rollout or accounts; separate branch/files/owner.
- **NEXT:** collect finalL6/ARM results without duplicate runs; prepare strictgate3/sourceL721
  cache in parallel and obtain first P5UserEvent native133 with genuine source pins. No L7
  product apply/PR merge before required L6 acceptance; no fake SCOPE waiver or router deploy.

"""
def table_span(text):
    b=text.index("## Work board (");a=text.index("| Task |",b);lines=text[a:].splitlines(keepends=True);total=0;rows=[]
    for line in lines:
        if not line.startswith("|"):break
        total+=len(line);rows.append(line.rstrip("\n\r"))
    return a,a+total,rows
ca,cb,canon_rows=table_span(source_text)
states={
"P5 E1/E3 pure UserEvent projections":" SOURCE CHECKPOINT SAMEPR15/rootMV: existing2c46eb815/a574dfb6 committed unchanged after6dependency+4checker pins/ready9c0276/peer58054 unchanged. Firstnative133PENDING; exacttestmodule only, no repeatedstatic/peer. ActualSCOPE4occurrences3uniqueRED retained, STREAM78c4/VenueEvents9753unapplied; no fullE1acceptance. ",
"Linux L6 restore human confirmation":" BOUNDED actual70PASSd7/1301pins/rawfac04f7f +finalactual49GREENf713/allpins/rawb1fdd841. CLIbd38/peera1d7 exactRESTORE/REPLACE guard,70oldasserts retained. Finalauthoritativegate/ARMRUNNINGf713; no mergebeforeacceptance. ",
"Linux L6 lost-key replacement archive":" BOUNDED owner43within70PASSd7/rawfac04f7f incl6SIGKILL; typeV23886/a32c/peerb521 applied, actual49GREENf713/b1fdd841. Old32kernels/create preserved. Finalgate/ARM f713RUNNING; no70replay/pre-repairARMdonation. ",
"Linux L7 strict gate retirement":" CACHE AUTHORING RELEASED exact3 gate/scriptledger/scaffoldtests claim8e7f91e4 byteexact sync-state43e74fa2; manual34536LOCK_BUSYkept. Handoffauthor/rootapply/KR4peer; no applybeforeL6. Preserve nonledgeroracles/floor15800/resources/slots/locks/strictnoexceptions. ",
"Linux L6 public transaction owner (A3)":" Reviewednativeowner/reinitV23886+IOa32c/peerb521, currentactual49GREENf713/b1fdd841. Original32reader/atomic kernels/create unchanged; qualified1190+owner2proofs andnew43within70PASS retained. init--replace boundedproofclosed, finalL6gate/ARM OPEN; crossUIDcustody L9/H1. ",
"Linux-only runtime reconciliation (Windows remnants)":" ACTIVE PR18: recovery70PASS, finalactual49GREENf713; officialL6-RECOVERY-FINAL+ARMRUNNINGf713/64eaa/1301pins. Old924gatecontinuesnaturally/ARM1278qualifiedprerecovery. L721+V2/V3cachepeerclosed, strict3authoring; no fullL6/L7/merge/deploy before acceptance. RouterDEFERRED. "
}
rowmap={}
order=[]
for line in canon_rows[2:]:
    parts=line.split("|");name=parts[1].strip()
    if name in states:parts[3]=states[name];line="|".join(parts)
    rowmap[name]=line;order.append(name)
# Preserve branch-unique board rows instead of overwriting them with another branch.
prepared=[]
for number,t in enumerate((p5,linux,root)):
    path=t/"docs/HANDOFF.md";raw=path.read_bytes();text=raw.decode("utf-8");(out/(str(number)+".HANDOFF.before.md")).write_bytes(raw)
    a,b,rows=table_span(text)
    unique=[]
    for line in rows[2:]:
        name=line.split("|")[1].strip()
        if name not in rowmap:unique.append(line)
    head=prefix
    newtext=head+text[text.index("## Work board ("):a]+canon_rows[0]+"\n"+canon_rows[1]+"\n"+"\n".join(rowmap[n] for n in order)+"\n"
    if unique:newtext+="\n".join(unique)+"\n"
    newtext+=text[b:]
    lines=newtext.splitlines()
    seen_now=seen_board=seen_summary=0
    for i,line in enumerate(lines):
        if line.startswith("## Now ("):
            seen_now+=1
            if seen_now>1:lines[i]=line.replace("## Now (","## Historical checkpoint (former Now; ",1)
        if line.startswith("## Work board ("):
            seen_board+=1
            if seen_board>1:lines[i]=line.replace("## Work board (","## Historical work board (",1)
        if line.startswith("## ملخص للمستخدم"):
            seen_summary+=1
            if seen_summary>1:lines[i]="## Historical Arabic summary (superseded)"
    newtext="\n".join(lines)+"\n"
    assert sum(line.startswith("## Now (") for line in newtext.splitlines())==1
    prepared.append((t,path,raw,newtext))
updates=[]
for t,path,raw,text in prepared:
    assert path.read_bytes()==raw
    path.write_text(text,encoding="utf-8",newline="\n")
    paths=["docs/HANDOFF.md"]+(list(pins) if t==p5 else [])
    for args in [("diff","--check","--",*paths),("add","--",*paths),("commit","-m","execution: checkpoint reviewed user events for first native validation")]:
        subprocess.run(["git","-c","core.fsmonitor=false",*args],cwd=t,check=True)
    branch=git(t,"branch","--show-current");head=git(t,"rev-parse","HEAD");updates.append({"branch":branch,"head":head})
    (out/"receipt.json").write_text(json.dumps({"updates":updates,"files":pins,"original_WIP_bytes_unchanged":True,"native_expected_not_actual":133,"actual":"PENDING","SCOPE":"RED4occurrences3unique/no waiver","Linux49":m,"Linuxruntime_source":"f713c2c1801b84774ef95332b5ad70c86f00cbcb","new_L6gate_ARM":"RUNNING","source_release":"PENDING_CHECKPOINT_SYNC"},indent=2)+"\n",encoding="utf-8")
    subprocess.run(["git","-c","core.fsmonitor=false","push","origin",branch],cwd=t,check=True)
print(json.dumps({"updates":updates,"UserEvent2":pins,"actual_native":"PENDING","scope":"RED4/3unique"}),flush=True)