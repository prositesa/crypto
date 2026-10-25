from pathlib import Path
import hashlib,json,subprocess
root=Path(r"C:/Users/NSDAA/CRYPTO");tree=Path(r"C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO")
base=root/".cache/continuation-20261024";out=base/"linux-runtime-reconciliation/l6-recovery-gaps-claim";assert not out.exists();out.mkdir()
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
paths=["src/trader/admin/vault/vault_commands.py","tests/unit/vault/test_vault_commands.py","src/trader/admin/vault/filevault.py","tests/unit/vault/test_file_vault_io.py"]
pins={n:sha(tree/n) for n in paths}
research=root/".cache/linux-design/result.json";doc=json.loads(research.read_text());lines=doc["research"][1]["report"].splitlines()
assert "typed confirmation" in lines[184] and "init --replace" in lines[186] and "lost/" in lines[128]
text=(tree/paths[0]).read_text();assert "result = vault.restore(BackupSelector(generation))" in text
assert text[text.index("def _init"):text.index("def _status")].count("_expect(arguments, 0)")==1
claim={"status":"CLAIMED_TWO_DISJOINT_AUTHOR_PAIRS_RELEASE_AFTER_SYNC","runtime_source":"924887c1786a967808e4b7865ea29e4e2b501a70","preimages":pins,"authority":{"path":str(research),"sha256":sha(research),"report":"research[1].report","lines":[129,185,187]},"findings":[{"id":"L6-RESTORE-CONFIRM","owner":"ROOT/MV","paths":paths[:2],"gap":"restore lacks specified typed confirmation; must refuse pipe/EOF/mismatch before any restore mutation"},{"id":"L6-INIT-REPLACE","owner":"ROOT/KR4","paths":paths[2:],"gap":"native archive-to-lost replacement operation absent; CLI --replace currentlyusage2; wireCLIafterfrozenownerAPI"}],"constraints":"No stop/restart current native gates. Cache candidates first, no existing master/credentials. Preserve protocol/format/limits/guard/atomic operations. Native archive must not read plaintext or discard current/prev/generation backups; durable preservation and truthful commit states with bounded flock and failure/kill controls. No L7 apply until full repaired L6 accepted."}
(out/"claim.json").write_text(json.dumps(claim,indent=2)+"\n",encoding="utf-8")
prepared=[]
for number,t in enumerate((tree,root)):
    p=t/"docs/HANDOFF.md";raw=p.read_bytes();text=raw.decode("utf-8");(out/(str(number)+".HANDOFF.before.md")).write_bytes(raw)
    text=text.replace("تشغيل البوابات الكاملة هو التالي.","البوابات الكاملة جارية. المراجعة كشفت فجوتَي تأكيد الاستعادة وإعادة التهيئة مع الأرشفة؛ يلزم إصلاحهما قبل الدمج.")
    a=text.index("## Now (");b=text.index("## Work board (",a);now=text[a:b]
    old="- **Remaining Linux closure:** required authoritative whole L6 gates/ARM,\n  legitimate L7 removal/ledger disposition, init--replace archive and custody/export obligations."
    new="""- **Independent review found two real L6 recovery blockers, not gate waivers:**
  report research[1] sections6/9 at .cache/linux-design/result.json:129/185/187 requires
  typed confirmation for restore and init--replace archive-to-lost. Current _restore directly
  calls native restore, _init rejects every argument; both gaps independently confirmed.
  Exact4 claimed paths/preimages: .cache/continuation-20261024/linux-runtime-reconciliation/
  l6-recovery-gaps-claim/claim.json. MV owns vault_commands/test_vault_commands pair;
  KR4 owns native FileVault/test_file_vault_io pair. Cache source AFTER claim sync; ROOT
  reviews/applies coherent result. Current924gates continue naturally and are pre-repair
  source evidence, not acceptance of missing recovery features. No merge before fixes/proofs.
  H1kill200 is later (L6requires50, already covered), sameUID encrypted export is implemented;
  crossUIDcustody is later L9/H1 deployment evidence. Bounded corrupt-current restore works
  in existing proof; oversized/symlink-current refusal is required safety, not a recovery gap.
- **Remaining Linux closure:** finish the two required recovery features and their reviews/
  affected native checks, legitimate required gates/ARM and L7 removal/strictledger closure."""
    assert old in now;now=now.replace(old,new)
    now=now.replace("  source,0new", "  source,0new")
    now=now.replace("L7 source in canonical cache under the21path claim; do not apply ahead of L6 acceptance.","L7 source in canonical cache under the21path claim; do not apply ahead of repaired L6 acceptance.\n  Prioritize the two claimed L6 recovery blockers; preserve all passed-scope proof qualifications.")
    text=text[:a]+now+text[b:]
    marker="|---|---|---|\n";pos=text.index(marker,text.index("## Work board ("))+len(marker)
    rows="| Linux L6 restore human confirmation | win-naji; Codex01a16a93 ROOT / mv14c_review; PR18 | CLAIMED exact2 vault_commands.py/test_vault_commands.py in recovery-claim; report9:185 requires typedconfirmation before restore. Currentdirectcall gap VERIFIED; source AFTER claimsync. Preserve existing7verbs/oracles and no pipe/EOF/mismatch mutation. No L6acceptance/merge before fix. |\n| Linux L6 lost-key replacement archive | win-naji; Codex01a16a93 ROOT / kr4_review; PR18 | CLAIMED exact2 FileVault/test_file_vault_io in recovery-claim; report6:129/9:187 requires init--replace archive-to-lost. Native owner API and durable old current/prev/backups preservation first; wireCLI via MV pair after frozenAPI. Cache source AFTER claimsync, no existing credentials/deletions or L7apply. |\n"
    text=text[:pos]+rows+text[pos:]
    lines=text.splitlines();ids=[i for i,x in enumerate(lines) if x.startswith("| Linux-only runtime reconciliation (Windows remnants) |")];assert len(ids)==1
    parts=lines[ids[0]].split("|");parts[3]=" ACTIVE draftPR18 NOTready: boundedpasses/type47/ledger11 retained,924L6+ARM gatesRUNNINGpre-recovery. Reviewfoundmandatoryrestoretypedconfirmation+init--replace/lostarchive gaps, exact4claimed splitMV/KR4. L7cacheauthorparallel; no acceptance/merge until repairedsourceproofs. RouterDEFERRED. ";lines[ids[0]]="|".join(parts)
    text="\n".join(lines)+"\n";prepared.append((t,p,raw,text))
updates=[]
for t,p,raw,text in prepared:
    assert p.read_bytes()==raw;p.write_text(text,encoding="utf-8",newline="\n")
    for args in [("diff","--check","--","docs/HANDOFF.md"),("add","--","docs/HANDOFF.md"),("commit","-m","docs: record mandatory vault recovery gaps and split exact ownership")]:
        subprocess.run(["git","-c","core.fsmonitor=false",*args],cwd=t,check=True)
    branch=subprocess.check_output(["git","branch","--show-current"],cwd=t,text=True).strip()
    head=subprocess.check_output(["git","rev-parse","HEAD"],cwd=t,text=True).strip();updates.append({"branch":branch,"head":head})
    (out/"receipt.json").write_text(json.dumps({"updates":updates,"claim_sha256":sha(out/"claim.json"),"source_release":"PENDING_SYNC"},indent=2)+"\n",encoding="utf-8")
    subprocess.run(["git","-c","core.fsmonitor=false","push","origin",branch],cwd=t,check=True)
print(json.dumps({"updates":updates,"claim_sha256":sha(out/"claim.json"),"preimages":pins}),flush=True)