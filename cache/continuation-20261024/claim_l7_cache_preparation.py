from pathlib import Path
import hashlib,json,subprocess
root=Path(r"C:/Users/NSDAA/CRYPTO");tree=Path(r"C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO")
base=root/".cache/continuation-20261024";folder=base/"windows-runtime-audit/linux-vault-recovery/l7-gap-inventory"
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
receipt=folder/"receipt.json";assert sha(receipt)=="d88f76f995594e4b0f49a15d78277f18228c01cef6eea9c592382a1536c3e41d"
d=json.loads(receipt.read_text());rows=d["shortest_useful_next_source_slice"]["preimages"];assert len(rows)==21
preimages={}
for row in rows:
    p=tree/row["path"]
    preimages[row["path"]]=sha(p) if p.exists() else None
assert preimages["tests/unit/vault/test_private_half.py"]=="c0ad1a59d8b652ba364a696c564dbd0561b0269233bf2ed0a16f087903306889"
out=base/"linux-runtime-reconciliation/l7-claim-source-preparation";assert not out.exists();out.mkdir()
claim={"status":"CLAIMED_CACHE_SOURCE_PREPARATION_ONLY_RELEASE_AFTER_SYNC","owner":"win-naji/Codex01a16a93 ROOT/handoff_audit; MV independent portable-oracle mapping/review","task_head":"924887c1786a967808e4b7865ea29e4e2b501a70","preimages":preimages,"scope":"Legacy Windows backend retirement exact21; no product apply until L6 source acceptance, no ledger/gate file ownership.","constraints":"Preserve/port portable original oracles before deleting Windows-specific test adapters. Retain Windows development tooling/ban fixtures/locks; no pywin32 reinstall. Core Protocol/Secret/KeyManager/Masker behavior and limits unchanged."}
(out/"claim.json").write_text(json.dumps(claim,indent=2)+"\n",encoding="utf-8")
prepared=[]
for number,t in enumerate((tree,root)):
    p=t/"docs/HANDOFF.md";raw=p.read_bytes();text=raw.decode("utf-8");(out/(str(number)+".HANDOFF.before.md")).write_bytes(raw)
    a=text.index("## Now (");b=text.index("## Work board (",a);now=text[a:b]
    now=now.replace("  Native gate/ARM execution NEXT, no acceptance yet.","  Native gate/ARM execution RUNNING on frozen924887c1/all1301pins, no acceptance yet.")
    now=now.replace("- **NEXT:** freeze this exact coherent source and run unchanged authoritative whole L6 gate plus\n  official ARM with expanded spot coverage. Do not replay bounded cohorts separately.","""- **L6 authoritative checks RUNNING:** frozen source924887c1786a967808e4b7865ea29e4e2b501a70,
  archive9768edf6/all1301pins; official gate L6-CLOSURE plus arm64 L6-VAULT-ARM.
  Process/log/result files live in .cache/continuation-20261024/linux-archives/L6-CLOSURE-SOURCE.
  No bounded-cohort replay; no router connection/deploy for these local Docker checks.
- **L7 legacy backend cleanup exact21 paths CLAIMED for cache preparation only:**
  claim .cache/continuation-20261024/linux-runtime-reconciliation/l7-claim-source-preparation/claim.json.
  ROOT/handoff_audit author, MV independent portable-oracle mapping/review; source release AFTER
  claim sync, no product application before L6 acceptance. New test_no_windows is included;
  scripts/linux_gate.py/ledger remain ROOT-owned and excluded. Preserve/port old portable
  KeyManager/private-read/whole-command-leak oracles before retiring platform-specific adapters.
  Keep Windows development tools/ban fixtures and existing locks; no dependency re-resolution.
- **NEXT:** collect actual L6/ARM results and fix only new failures. In parallel prepare reviewed
  L7 source in canonical cache under the21path claim; do not apply ahead of L6 acceptance.""")
    text=text[:a]+now+text[b:]
    marker="|---|---|---|\n";pos=text.index(marker,text.index("## Work board ("))+len(marker)
    text=text[:pos]+"| Linux L7 legacy backend retirement | win-naji; Codex01a16a93 ROOT / handoff_audit; MV independent reviewer; PR18 continuation | CLAIMED exact21 paths/preimages in cache l7-claim-source-preparation/claim.json. Cache source authoring only AFTER claimsync; productapply AFTER L6 acceptance. Preserve/port all portable oldoracles before removing Win32 producer/fixtures/5files/2grants/markers; no gate/ledger ownership or devWindows removal. |\n"+text[pos:]
    lines=text.splitlines()
    for task in ["Linux ARM vault spot coverage","Linux-only runtime reconciliation (Windows remnants)"]:
        ids=[i for i,x in enumerate(lines) if x.startswith("| "+task+" |")];assert len(ids)==1
        line=lines[ids[0]].replace("OfficialARMpending","OfficialARMRUNNING924887c1").replace("wholeL6gate+ARM NEXT","wholeL6gate+ARMRUNNING924887c1")
        lines[ids[0]]=line
    text="\n".join(lines)+"\n";prepared.append((t,p,raw,text))
for t,p,raw,text in prepared:assert p.read_bytes()==raw
updates=[]
for t,p,raw,text in prepared:
    assert p.read_bytes()==raw;p.write_text(text,encoding="utf-8",newline="\n")
    for args in [("diff","--check","--","docs/HANDOFF.md"),("add","--","docs/HANDOFF.md"),("commit","-m","docs: record running L6 gates and claim isolated L7 source preparation")]:
        subprocess.run(["git","-c","core.fsmonitor=false",*args],cwd=t,check=True)
    branch=subprocess.check_output(["git","branch","--show-current"],cwd=t,text=True).strip()
    head=subprocess.check_output(["git","rev-parse","HEAD"],cwd=t,text=True).strip();updates.append({"branch":branch,"head":head})
    (out/"receipt.json").write_text(json.dumps({"updates":updates,"claim_sha256":sha(out/"claim.json"),"runtime_source_unchanged":True,"source_release":"PENDING_SYNC"},indent=2)+"\n",encoding="utf-8")
    subprocess.run(["git","-c","core.fsmonitor=false","push","origin",branch],cwd=t,check=True)
print(json.dumps({"updates":updates,"claim_sha256":sha(out/"claim.json"),"paths":list(preimages)}),flush=True)