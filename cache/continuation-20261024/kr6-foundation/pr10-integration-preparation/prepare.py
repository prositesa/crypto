"""Read-only Git-object comparison; no checkout, merge, fetch, index or source writes."""
from pathlib import Path
from collections import Counter
import hashlib
import json
import subprocess

ROOT=Path(r"C:/Users/NSDAA/CRYPTO")
WT=ROOT/".claude/worktrees/codex-kr6-public-foundation"
OUT=Path(__file__).resolve().parent
HEAD="c7a1c250d3baa43b91fc599004d5795cb685d177"
MAIN="270653e74cfe4a5d63a47f6a66523940f96ed571"
INCOMING="3bc1572ba05ef020090270cdf0a56e8a3e15bf76"
ARCHIVE=ROOT/".cache/continuation-20261024/linux-archives/KR6-FOUNDATION"
commands=[]
def sha(raw):
    return hashlib.sha256(raw).hexdigest()
def git(*args,allowed=(0,)):
    argv=["git","--no-optional-locks","-c","core.fsmonitor=false","-C",str(WT),*args]
    done=subprocess.run(argv,capture_output=True,check=False)
    commands.append({"argv":argv,"exit":done.returncode,"stdout_sha256":sha(done.stdout),"stderr":done.stderr.decode("utf-8",errors="replace")})
    assert done.returncode in allowed,commands[-1]
    return done.stdout
def text(*args):
    return git(*args).decode("utf-8").strip()
def blob(commit,path):
    done=git("cat-file","-e",commit+":"+path,allowed=(0,128))
    if commands[-1]["exit"]==128:
        return None
    return git("show",commit+":"+path)
def save(name,value):
    with (OUT/name).open("xb") as stream:
        stream.write((json.dumps(value,indent=2,sort_keys=True)+"\n").encode("ascii"))
def changes(left,right):
    rows=[]
    for line in git("diff","--name-status","--no-renames",left,right).decode("utf-8").splitlines():
        status,path=line.split("\t",1)
        rows.append({"status":status,"path":path})
    return rows

assert text("rev-parse","HEAD")==HEAD
assert not git("status","--porcelain=v1","--untracked-files=no")
refs_before={name:text("rev-parse",name) for name in ("refs/remotes/origin/main","refs/remotes/origin/codex/phase4-integration")}
assert refs_before=={"refs/remotes/origin/main":MAIN,"refs/remotes/origin/codex/phase4-integration":INCOMING}
base=text("merge-base",HEAD,INCOMING)
assert base=="61e0779420724c05fb7285732558bba768c7e846"
own=changes(base,HEAD)
incoming=changes(base,INCOMING)
own_paths={row["path"] for row in own}
incoming_paths={row["path"] for row in incoming}
foundation=sorted(path for path in own_paths if path!="docs/HANDOFF.md")
assert len(foundation)==12
assert all(path.startswith(("src/trader/adapters/kraken/","tests/unit/adapters/kraken/")) for path in foundation)
manifest_path=ARCHIVE/"manifest.json"
manifest=json.loads(manifest_path.read_bytes())
assert manifest["head"]=="5ad6572d25bff3a2b1d291dba1576bd8de5194b7"
native_result=json.loads((ARCHIVE/"result.json").read_bytes())
assert native_result["exit"]==0 and native_result["unchanged"] and native_result["head"]==manifest["head"]
foundation_rows=[]
for path in foundation:
    raw=blob(HEAD,path)
    current=blob(INCOMING,path)
    assert raw is not None and sha(raw)==manifest["files"][path]==sha((WT/path).read_bytes())
    assert sha((ARCHIVE/"source"/path).read_bytes())==sha(raw)
    foundation_rows.append({"path":path,"pr10_sha256":sha(raw),"native_5ad_sha256":manifest["files"][path],"incoming_pr9_sha256":None if current is None else sha(current),"incoming_changed_since_common_base":path in incoming_paths,"incoming_identical_to_foundation":current==raw})
overlap=sorted(own_paths&incoming_paths)
overlap_rows=[]
for path in overlap:
    a,b,c=blob(base,path),blob(HEAD,path),blob(INCOMING,path)
    overlap_rows.append({"path":path,"base_sha256":None if a is None else sha(a),"pr10_sha256":None if b is None else sha(b),"incoming_sha256":None if c is None else sha(c),"same_final_bytes":b==c})
tree_paths=set(git("ls-tree","-r","--name-only",INCOMING).decode("utf-8").splitlines())
df_conflicts=[]
for path in foundation:
    if any(parent.as_posix() in tree_paths for parent in Path(path).parents if parent.as_posix()!="."):
        df_conflicts.append(path)
    if any(existing.startswith(path+"/") for existing in tree_paths):
        df_conflicts.append(path)
source_overlaps=[row for row in overlap_rows if row["path"]!="docs/HANDOFF.md" and not row["same_final_bytes"]]
assert not df_conflicts and not source_overlaps
save("incoming-changes.json",{"source_head":INCOMING,"common_base":base,"changes":incoming,"counts":dict(Counter(row["status"] for row in incoming)),"source_paths":[row for row in incoming if row["path"].startswith("src/")],"test_paths":[row for row in incoming if row["path"].startswith("tests/")]})
refs_after={name:text("rev-parse",name) for name in refs_before}
assert text("rev-parse","HEAD")==HEAD and not git("status","--porcelain=v1","--untracked-files=no")
receipt={
 "status":"READ_ONLY_PR10_MAIN9_INTEGRATION_PREPARATION_READY", "reviewer":"/root/kr4_review",
 "worktree":str(WT),"pr10_head":HEAD,"current_main_ref":MAIN,"candidate_accepted_PR9_head":INCOMING,"common_base":base,
 "refs_before":refs_before,"refs_after":refs_after,"refs_changed_during_preparation":refs_before!=refs_after,
 "main9_merge_not_yet_inferred":True,"tracked_worktree_clean":True,
 "own_diff_from_common_base":own,"preserved_12_foundation_blobs":foundation_rows,
 "incoming_exact_inventory":{"path":str(OUT/"incoming-changes.json"),"sha256":sha((OUT/"incoming-changes.json").read_bytes()),"path_count":len(incoming),"status_counts":dict(Counter(row["status"] for row in incoming)),"top_level_counts":dict(Counter(row["path"].split("/",1)[0] for row in incoming))},
 "both_sides_changed":overlap_rows,"source_conflicts_detected":source_overlaps,"directory_file_conflicts":df_conflicts,
 "merge_plan":[
  "ROOT finishes/merges reviewed PR9 into main under existing authorization. Before PR10 mutation re-read actual main OID and compare its non-doc tree with the pinned accepted PR9 source; rebind only genuine new deltas.",
  "ROOT performs ONE ordinary merge of accepted main into the existing codex/kr6-public-foundation branch/worktree. No reset/rebase/force push/new branch. HANDOFF is the only overlapping changed path in this pinned comparison; preserve latest main Phase4 closure and append the standalone foundation claim/status without duplicated Now blocks.",
  "After merge, prove all12 foundation blobs equal this receipt/native5ad including five raw captured fixtures and their exact local -text rules. Review actual merge conflict list; any unexpected non-doc conflict is report-first, not an automatic ours/theirs resolution.",
  "Freeze ONE merged-source archive and run ONE authoritative full linux_gate.py gate label KR6-FOUNDATION-FINAL. Its normal tools and A/B pytest legs include the foundation117 and the accepted main source. Do not first replay standalone117 or K6-5; reuse native117/actual mutation proof as retained bounded evidence.",
  "After the combined full gate and final source/API/review requirements are satisfied, ROOT can publish/merge PR10 explicitly as the offline KR6 foundation. Remaining fullKR6 clients/parsers/config/runtime/LA-KR1 work is recorded separately and is not invented as a prerequisite for this narrowly described preparatory PR."
 ],
 "minimal_standalone_scope":"Exactly2 offline modules (native public outcome classifier and injected-clock shared public governor),2 focused test modules,package init,fixture README,5 byte-exact captured fixtures and scoped .gitattributes. No adapter runtime adoption, config registry, grants, URLs, private/signing/account/write calls or fullKR6 acceptance.",
 "gate_required_selectors":{"authoritative_command":"C:/Python314/python.exe -I scripts/linux_gate.py gate --label KR6-FOUNDATION-FINAL","cwd":"existing PR10 worktree after ordinary accepted-main merge","whole_gate_unchanged":True,"foundation_paths_automatically_included":["tests/unit/adapters/kraken/test_outcomes.py","tests/unit/adapters/kraken/test_budget.py"],"extra_pre_gate_focused_run":False,"keep_unchanged_A_B_leg_resources_profiles_and_ledger":True},
 "retained_evidence":{"native_manifest":{"path":str(manifest_path),"sha256":sha(manifest_path.read_bytes())},"native_result":{"path":str(ARCHIVE/"result.json"),"sha256":sha((ARCHIVE/"result.json").read_bytes())},"native_raw_log":{"path":str(ARCHIVE/"run.log"),"sha256":sha((ARCHIVE/"run.log").read_bytes())},"native117_no_new_credit":True,"real_K6_5":{"path":str(ROOT/".cache/continuation-20261024/kr6-foundation/final-verification.json"),"sha256":sha((ROOT/".cache/continuation-20261024/kr6-foundation/final-verification.json").read_bytes())},"independent_preservation":{"path":str(ROOT/".cache/continuation-20261024/kr6-foundation/independent-preservation-review.json"),"sha256":sha((ROOT/".cache/continuation-20261024/kr6-foundation/independent-preservation-review.json").read_bytes())}},
 "old_fsmonitor_note":"First read-only status emitted fsmonitor IPC warning; repeated with --no-optional-locks and core.fsmonitor=false returned empty clean status. No claim based on warning output.",
 "new_tests":0,"new_imports":0,"new_mutants":0,"git_mutations":0,"tracked_writes":0,"full_KR6_acceptance":False,"PR10_gate_complete":False}
save("receipt.json",receipt)
save("read-only-commands.json",commands)
print(json.dumps({"receipt":str(OUT/"receipt.json"),"sha256":sha((OUT/"receipt.json").read_bytes()),"incoming_paths":len(incoming),"overlap":overlap,"source_conflicts":len(source_overlaps),"preserved_foundation_blobs":12,"new_checks":0}))
