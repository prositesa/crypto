from pathlib import Path
import hashlib,json,subprocess
root=Path(r"C:/Users/NSDAA/CRYPTO");tree=Path(r"C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO")
base=root/".cache/continuation-20261024";archive=base/"linux-archives/L6-CLOSURE-SOURCE"
out=base/"linux-runtime-reconciliation/l6-running-tools-and-l7-release";assert not out.exists();out.mkdir()
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
log=archive/"source/.cache/linux-gate/L6-CLOSURE/run-0001/tools.log";raw=log.read_text()
result=json.loads(next(x[len("LINUX-GATE-RESULT "):] for x in raw.splitlines() if x.startswith("LINUX-GATE-RESULT ")))
s=result["steps"]
for name in ["snapshot","install","ruff-check","ruff-format","lint-imports","lock-verify"]:assert s[name]["exit"]==0,name
errors=s["mypy"]["errors"];assert len(errors)==4 and all(x["file"]=="tests/unit/vault/test_windows_real.py" for x in errors)
assert sorted(x["code"] for x in errors)==["unreachable","unused-ignore","unused-ignore","unused-ignore"]
receipt={"source":"924887c1786a967808e4b7865ea29e4e2b501a70","log_sha256":sha(log),"tools_finished":True,"ruff_format_contract23_locks":"PASS","mypy":"Only4retainedL7diagnostics in oldWindows-realtests; fullgate verdict PENDING nativeA/B","errors":errors,"claim_release_sync":{"session":64207,"head":"3798cf4e","exit":0,"up":0,"down":0,"conflicts":0,"wip":2,"backup":4},"L7authoring":"Releasedexact21 cacheonly; no productapply beforeL6acceptance","runtime_sources_changed":False}
(out/"receipt.json").write_text(json.dumps(receipt,indent=2)+"\n",encoding="utf-8")
updates=[]
for number,t in enumerate((tree,root)):
    p=t/"docs/HANDOFF.md";before=p.read_bytes();text=before.decode("utf-8");(out/(str(number)+".HANDOFF.before.md")).write_bytes(before)
    a=text.index("## Now (");b=text.index("## Work board (",a);now=text[a:b]
    old="  No bounded-cohort replay; no router connection/deploy for these local Docker checks."
    new="""  No bounded-cohort replay; no router connection/deploy for these local Docker checks.
  Tools component FINISHED: Ruff/format,23importcontracts and lock verification PASS; whole
  native mypy963sourcefiles has only4retained L7 diagnostics in test_windows_real.py (unreachable1,
  unused-ignore3), no new errors. Rawtools log"""+sha(log)+""".
  NativeA/B and ARM still RUNNING; this component is not a whole-gate acceptance."""
    assert old in now;now=now.replace(old,new,1)
    now=now.replace("  ROOT/handoff_audit author, MV independent portable-oracle mapping/review; source release AFTER\n  claim sync, no product application before L6 acceptance.", "  ROOT/handoff_audit author, MV independent portable-oracle mapping/review; cache-source release\n  recorded after manualsync64207 EXIT0 at3798/up0/down0/conflicts0/wip2/backup4. No product\n  application before L6 acceptance.")
    text=text[:a]+now+text[b:]
    lines=text.splitlines();ids=[i for i,x in enumerate(lines) if x.startswith("| Linux L7 legacy backend retirement |")];assert len(ids)==1
    parts=lines[ids[0]].split("|");parts[3]=" CACHE AUTHORING exact21/preimages4dcff4cd after manualsync64207EXIT0at3798/up0/down0/conflicts0. Handoffauthor/MVoraclemapping+peer; productapply AFTER L6acceptance. Nativeportableoldoracles/whole9commandleakflow preserved/ported before retirement. Gate/ledger/devtools/locks excluded. ";lines[ids[0]]="|".join(parts)
    text="\n".join(lines)+"\n";assert p.read_bytes()==before;p.write_text(text,encoding="utf-8",newline="\n")
    for args in [("diff","--check","--","docs/HANDOFF.md"),("add","--","docs/HANDOFF.md"),("commit","-m","docs: bind L6 tools result and release isolated L7 cache work")]:
        subprocess.run(["git","-c","core.fsmonitor=false",*args],cwd=t,check=True)
    branch=subprocess.check_output(["git","branch","--show-current"],cwd=t,text=True).strip()
    head=subprocess.check_output(["git","rev-parse","HEAD"],cwd=t,text=True).strip();updates.append({"branch":branch,"head":head})
    subprocess.run(["git","-c","core.fsmonitor=false","push","origin",branch],cwd=t,check=True)
(out/"commits.json").write_text(json.dumps(updates,indent=2)+"\n",encoding="utf-8")
print(json.dumps({"updates":updates,**receipt}),flush=True)