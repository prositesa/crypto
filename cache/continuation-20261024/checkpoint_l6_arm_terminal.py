from pathlib import Path
import hashlib,json,subprocess
root=Path(r"C:/Users/NSDAA/CRYPTO");tree=Path(r"C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO")
base=root/".cache/continuation-20261024";out=base/"linux-runtime-reconciliation/l6-arm-terminal-recovery-release";assert not out.exists();out.mkdir()
archive=base/"linux-archives/L6-CLOSURE-SOURCE";r=json.loads((archive/"arm64-L6-VAULT-ARM-result.json").read_text())
assert r["head"]=="924887c1786a967808e4b7865ea29e4e2b501a70" and r["exit"]==0 and r["source_unchanged"]
log=archive/"arm64-L6-VAULT-ARM.log";assert hashlib.sha256(log.read_bytes()).hexdigest()==r["log_sha256"]=="809a9ba5e6b277be88c43cf0789004be2568dfee85358e407da25430af74165b"
report=json.loads(next(x[len("LINUX-GATE-RESULT "):] for x in log.read_text().splitlines() if x.startswith("LINUX-GATE-RESULT ")))
spot=report["steps"]["pytest-spot"]["report"];assert spot["exit_status"]==0 and spot["outcomes"]=={"passed":1278} and not spot["failures"] and not spot["skips"]
release=json.loads((base/"linux-runtime-reconciliation/l6-recovery-gaps-claim/release.json").read_text())
record={"ARM":r,"cases":1278,"skips":0,"qualification":"Pre-recovery-gap source924; no donation to future changed owner/CLI, no runtime deployment or fullL6acceptance","release":release,"KR6_readonly_conclusion":"Original6StageARED remains; diagnostic6NONREPRODUCTION. Freshpools/noheaders/norefreshtasks; BUDGET_EXHAUSTED20localrefusals/page notquota; exchange_clock_unusable actualcauseofBUDGET_REFUSED. 19-21s not900sageproof. Minimalfuture1after-derive-active undernaturalload, not6/wholegate; scalarOwnedClockController.estimate traceonlyif needed, noProducttimeoutrelax."}
(out/"receipt.json").write_text(json.dumps(record,indent=2)+"\n",encoding="utf-8")
updates=[]
for number,t in enumerate((tree,root)):
    p=t/"docs/HANDOFF.md";raw=p.read_bytes();text=raw.decode("utf-8");(out/(str(number)+".HANDOFF.before.md")).write_bytes(raw)
    text=text.replace("البوابات الكاملة جارية. المراجعة كشفت فجوتَي تأكيد الاستعادة وإعادة التهيئة مع الأرشفة؛ يلزم إصلاحهما قبل الدمج.","نجح ARM الموسع1278حالة بلا تخطٍ على النسخة الحالية وفحص A/B مستمر. فجوتا تأكيد الاستعادة وإعادة التهيئة مع الأرشفة تحت الإصلاح قبل الدمج.")
    a=text.index("## Now (");b=text.index("## Work board (",a);now=text[a:b]
    now=now.replace("  No direct skip/xfail/Windowsfixture consumers; actualARM no-skip still required.","  ActualARM on924/all1301pins PASS1278/no skips/no failures,\n  raw809a9ba5e6b277be88c43cf0789004be2568dfee85358e407da25430af74165b.")
    now=now.replace("  Native gate/ARM execution RUNNING on frozen924887c1/all1301pins, no acceptance yet.","  ARM finishedGREEN on frozen924887c1/all1301pins; nativeA/B stillrunning. This is pre-recovery\n  source proof, not acceptance of missing CLI/native replacement features or future edits.")
    now=now.replace("- **L6 authoritative checks RUNNING:**", "- **L6 authoritative check status:**")
    now=now.replace("  NativeA/B and ARM still RUNNING; this component is not a whole-gate acceptance.","  NativeA/B still RUNNING; ARM finished1278PASS as above. Tools alone is not full acceptance.")
    now=now.replace("  Exact4 claimed paths/preimages:", "  Exact4 cache-source paths/preimages:")
    now=now.replace("  KR4 owns native FileVault/test_file_vault_io pair. Cache source AFTER claim sync; ROOT\n  reviews/applies coherent result.", "  KR4 owns native FileVault/test_file_vault_io pair. Cache authoring now RELEASED via\n  completedwatch36 at06eaba5f/up41/down0/conflicts0; remote sync-state76d3c172 claimblob\n  byteexact3e2fcadf verified. Manual32946LOCK_BUSY retained, never broken or calledsuccess.\n  ROOT reviews/applies coherent result.")
    now=now.replace("  source,0new", "  source,0new")
    text=text[:a]+now+text[b:]
    rows={
    "Linux ARM vault spot coverage":" BOUNDED ARM GREEN: actual1278PASS/0skip924/all1301pins/raw809a9ba5 afterreviewedappend5/c520/peer446a. Existing13prefix/resources/baseline exact. Pre-recovery source; no acceptance of later changedowner/CLI or fullL6/deployment. ",
    "Linux L6 restore human confirmation":" CACHE AUTHORING exact2 vault_commands/test_vault_commands preimages7c0f/871c; source releasewatch36/06eaba/up41/conflicts0/remoteclaim3e2byteexact. MV owns typed interactive confirmation/0write on pipe/EOF/mismatch and wires nativeinitreplaceafterKR4frozenAPI. No productapply/recoveryacceptance yet. ",
    "Linux L6 lost-key replacement archive":" CACHE AUTHORING exact2 FileVault49ce/testIObef5 afterverifiedwatch36sync. KR4 owns durableciphertextarchive-to-lost+newdeliveredkeynativeAPI underexistingflock/limits/atomic owner; MV wiresCLIafterAPI. Preserveoldkernels and truthfulfailure states. No productapply/credentialread. ",
    "KR6 final-gate Stage A failure diagnostics":" READONLY sourceaudit3ee5: original6StageA/raw02377 remainsRED, diagnostic6PASSda5b NONREPRODUCTION. Freshpools/noheaders/nohubrefresh; local20refusals/page notquota, clock_unusable mappingknown butexactclockterm unproved. Minimalfuture1after-derive-active undernatural load then scalarowned-clocktraceifneeded; no6/wholegate replay/timeoutrelax. PrioritizedL6recoverynow. "
    }
    lines=text.splitlines()
    for task,state in rows.items():
        ids=[i for i,x in enumerate(lines) if x.startswith("| "+task+" |")];assert len(ids)==1,task
        parts=lines[ids[0]].split("|");parts[3]=state;lines[ids[0]]="|".join(parts)
    text="\n".join(lines)+"\n";assert p.read_bytes()==raw;p.write_text(text,encoding="utf-8",newline="\n")
    for args in [("diff","--check","--","docs/HANDOFF.md"),("add","--","docs/HANDOFF.md"),("commit","-m","docs: record native ARM acceptance and release mandatory recovery fixes")]:
        subprocess.run(["git","-c","core.fsmonitor=false",*args],cwd=t,check=True)
    branch=subprocess.check_output(["git","branch","--show-current"],cwd=t,text=True).strip()
    head=subprocess.check_output(["git","rev-parse","HEAD"],cwd=t,text=True).strip();updates.append({"branch":branch,"head":head})
    subprocess.run(["git","-c","core.fsmonitor=false","push","origin",branch],cwd=t,check=True)
(out/"commits.json").write_text(json.dumps(updates,indent=2)+"\n",encoding="utf-8")
print(json.dumps({"updates":updates,"ARM":r,"recovery_authoring_release":"watch36/76d3/3e2exact","fullL6":"NOT_ACCEPTED"}),flush=True)