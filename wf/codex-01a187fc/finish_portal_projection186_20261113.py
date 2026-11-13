"""Finish preserved PR186 dependency after correcting metadata-only diff-base census."""
from pathlib import Path
import hashlib,json,re,subprocess
R=Path("C:/Users/NSDAA/CRYPTO");W=R/".claude/worktrees/p6-portal-core-ipc"
E=R/".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-runtime-next-v1/dependency-186-v1"
dep="e51c0f24a32301f6e49b11fa63f552d1fe820322";base="681dfb780f9d00994b13190ab4839d449fe3df7f"
assert subprocess.check_output(["git","rev-parse","HEAD"],cwd=W).decode().strip()=="9055cb5dfb7e4d53f3f399eb02bcb429902dea0f"
assert subprocess.check_output(["git","rev-parse","MERGE_HEAD"],cwd=W).decode().strip()==dep
names=["AGENTS.md","docs/HANDOFF.md","docs/spec/mistakes-ledger.md"]
assert set(subprocess.check_output(["git","diff","--name-only","--diff-filter=U"],cwd=W).decode().splitlines())==set(names)
resolution={}
for name in names:
 text=(W/name).read_text(encoding="utf-8");assert not re.search(r"(?m)^(<<<<<<< |=======|>>>>>>> )",text)
 if name!="docs/HANDOFF.md":
  conflict=(E/"conflicts"/name).read_text(encoding="utf-8")
  blocks=re.findall(r"(?ms)^<<<<<<< [^\n]*\n(.*?)^=======\n(.*?)^>>>>>>> [^\n]*(?:\n|$)",conflict)
  assert len(blocks)==1
  assert all(part.strip() in text for part in blocks[0])
 resolution[name]={"sha256":hashlib.sha256((W/name).read_bytes()).hexdigest(),"original_conflict_preserved":True,"both_unique_rule_ledger_additions_retained":name!="docs/HANDOFF.md","fresh_canonical_currentboard_used":name=="docs/HANDOFF.md"}
mb=subprocess.check_output(["git","merge-base",base,dep],cwd=W).decode().strip()
product=[n for n in subprocess.check_output(["git","diff","--name-only",mb,dep],cwd=W).decode().splitlines() if n.startswith(("src/","tests/"))]
expected={"src/trader/sys/service/brain_portal_view.py","src/trader_domain/brain_portal_view.py","tests/unit/domain/test_brain_portal_view.py","tests/unit/service/test_brain_portal_view.py"}
assert set(product)==expected
for name in product:
 assert (W/name).read_bytes()==subprocess.check_output(["git","show",dep+":"+name],cwd=W),name
p=W/"docs/HANDOFF.md";old=p.read_bytes();t=old.decode("utf-8")
needle="Original4 projection source/tests exactfrom186;"
assert t.count(needle)==1
t=t.replace(needle,needle+" Initialmetadata-onlylastcommitcensusrefusedbeforestage; actualqualifiedmergebase+staged4correctedwithnosourcechange/evidencepreserved;",1)
assert p.read_bytes()==old;p.write_text(t,encoding="utf-8",newline="\n")
subprocess.run(["git","add","--",*names],cwd=W,check=True)
assert not subprocess.check_output(["git","diff","--name-only","--diff-filter=U"],cwd=W).strip()
staged=subprocess.check_output(["git","diff","--cached","--name-only"],cwd=W).decode().splitlines()
assert set(staged)==set(names+product)
subprocess.run(["git","commit","-m","merge(p6): retain private projection dependency for portal IPC"],cwd=W,check=True)
head=subprocess.check_output(["git","rev-parse","HEAD"],cwd=W).decode().strip()
parents=subprocess.check_output(["git","show","-s","--format=%P",head],cwd=W).decode().split()
assert parents==["9055cb5dfb7e4d53f3f399eb02bcb429902dea0f",dep]
subprocess.run(["git","push","origin","codex/p6-portal-core-ipc"],cwd=W,check=True)
assert subprocess.check_output(["git","ls-remote","origin","refs/heads/codex/p6-portal-core-ipc"],cwd=R).decode().split()[0]==head
assert not subprocess.check_output(["git","status","--porcelain"],cwd=W).strip()
(E/"INITIAL_METADATA_CENSUS_REFUSAL.json").write_text(json.dumps({"cause":"last dependency commit was docs-only; it was not the qualified branch product delta base","effects":"resolved docs written; no staging/commit/push or product writes before assertion","correction":"actual common merge-base and actual staged added4 joined against exact dependency blobs","no_test_or_product_failure":True},indent=2)+"\n",encoding="utf-8",newline="\n")
(E/"RESULT.json").write_text(json.dumps({"head":head,"parents":parents,"mergebase":mb,"source4_exact":product,"resolution":resolution,"runtime_acceptance":False,"next":"ordinary190 then187 finite architecture union"},indent=2)+"\n",encoding="utf-8",newline="\n")
print("DEP186_MERGED_PUSHED",head)
