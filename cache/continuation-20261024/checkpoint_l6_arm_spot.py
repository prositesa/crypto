from pathlib import Path
import ast,hashlib,json,subprocess
root=Path(r"C:/Users/NSDAA/CRYPTO");tree=Path(r"C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO")
base=root/".cache/continuation-20261024/linux-runtime-reconciliation";candidate=base/"l6-arm64-append-candidate"
out=base/"l6-arm64-source-checkpoint";assert not out.exists();out.mkdir()
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def git(t,*a):return subprocess.check_output(["git","-c","core.fsmonitor=false",*a],cwd=t,text=True,encoding="utf-8").strip()
r=candidate/"proof/source-ready.json";assert sha(r)=="c520633d6f5022d643ad08ddffb2d9770b2b35d6e80a1fadbf6ed420e098a179"
d=json.loads(r.read_text());row=d["file"];n=row["path"];p=Path(d["source_root"])/n
assert sha(tree/n)==row["before_sha256"] and sha(p)==row["sha256"]
a=ast.parse((tree/n).read_text());b=ast.parse(p.read_text())
def assignment(module):
    return next(x for x in module.body if isinstance(x,ast.AnnAssign) and isinstance(x.target,ast.Name) and x.target.id=="ARM64_SPOT_TESTS")
old=assignment(a);new=assignment(b);oldpaths=ast.literal_eval(old.value);newpaths=ast.literal_eval(new.value)
assert len(oldpaths)==13 and newpaths[:13]==oldpaths and list(newpaths[13:])==d["append_paths"] and len(newpaths)==18
for name in d["append_paths"]:
    assert (tree/name).is_file()
    text=(tree/name).read_text();module=ast.parse(text)
    assert not any(isinstance(x,ast.Call) and isinstance(x.func,ast.Attribute) and x.func.attr in {"skip","skipif","xfail"} for x in ast.walk(module)),name
    assert "windows_only" not in text and "windows_credman" not in text,name
new.value=old.value
assert ast.dump(a,include_attributes=False)==ast.dump(b,include_attributes=False)
peer={"status":"BOUNDED_ARM_APPEND1_SOURCE_PEER_CLOSED_NATIVE_PENDING","ready_sha256":sha(r),"candidate_sha256":sha(p),"old13_prefix_exact":True,"append5":d["append_paths"],"whole_AST_except_tuple_exact":True,"baseline_ledger_resources_timeouts_floors_unchanged":True,"module_source_markers_no_skip":True,"qualification":"Actual ARM still required, no prior P4ARM donation, no encryptedRSA wholeintegration claim from transport signing witness.","issues":[]}
pp=candidate/"proof/root-independent-review.json";assert not pp.exists();pp.write_text(json.dumps(peer,indent=2)+"\n",encoding="utf-8")
assert git(tree,"rev-parse","HEAD")=="65696fd08b45ab8ed980f5a8fce6aefa22763d62"
assert not git(tree,"status","--porcelain") and not git(root,"status","--porcelain")
ledgerjson="scripts/linux_ledger.json";ledger_lf=sha(tree/ledgerjson);assert ledger_lf=="d9757613bed854df9452de3f7964e9df21460f841b81557c71fd69f466f01c5a"
rawpath=root/".cache/continuation-20261024/linux-archives/L6-LEDGER-SOURCE/L6-LEDGER-REPAIRED11"
native=json.loads((rawpath/"result.json").read_text());assert native["exit"]==0 and native["source_unchanged"]
assert native["log_sha256"]==sha(rawpath/"run.log")=="bc998263be65002a465aa83e4c37eb739baf6eb4647de7944cd0cc02e4e1bf4c"
prepared=[]
for number,t in enumerate((tree,root)):
    hand=t/"docs/HANDOFF.md";raw=hand.read_bytes();text=raw.decode("utf-8");(out/(str(number)+".HANDOFF.before.md")).write_bytes(raw)
    text=text.replace("حُذفت استثناءات L6 المثبتة، والتحقق النهائي وتغطية ARM باقيان.","حُذفت استثناءات L6 المثبتة واجتازت11حالة، وأُضيفت تغطية ARM بخمسة مسارات مراجَعة؛ تشغيل البوابات الكاملة هو التالي.")
    a=text.index("## Now (");b=text.index("## Work board (",a);now=text[a:b]
    now=now.replace("  refusal of7697 local deletions retained. This successful claim/state sync releases ledger2\n  for KR4 cache authoring only; retirement still conditional on actual proofs below.","  refusal of7697 local deletions retained. Latest manualsync18449 EXIT0 at ebb02/up5/down0/\n  conflicts0 released ARMclaim; both claims are now reviewed/source-applied below.")
    now=now.replace("ActualWT mypy32 is RED only4", "Historical actualWT mypy32 was RED only4")
    now=now.replace("- **CORE native result is retained, overall RED:** source2e89d041, all1296pins unchanged,", "- **CORE qualified native proof retained; original RED repaired below:** source2e89d041, all1296pins unchanged,")
    now=now.replace("  those diagnosed forms, absent in actual47 diagnostic; only new integration test errors below remain.","  those diagnosed forms; all were absent in the final actual47GREEN/d65cae00.")
    now=now.replace("  ActualWT39mypy RED only1", "  Historical actualWT39mypy was RED only1")
    now=now.replace("- **Remaining Linux closure:** actualCLI/metadata/integration checks, required whole gates/ARM,", "- **Remaining Linux closure:** required authoritative whole L6 gates/ARM,")
    now=now.replace("  files scripts/linux_ledger.json f415c6cb and tests/unit/scaffold/test_linux_gate.py fb1382ec.","  files scripts/linux_ledger.json committedLFd9757613 (candidateCRLFf415c6cb, JSONexact)\n  and tests/unit/scaffold/test_linux_gate.py fb1382ec; original candidate bytes preserved.")
    now=now.replace("  live repository ledger validation remains live. Next only11 affected scaffold cases.","  live repository ledger validation remains live. Actual11affected scaffoldPASS on65696/\n  all1301pins unchanged, rawbc998263be65002a465aa83e4c37eb739baf6eb4647de7944cd0cc02e4e1bf4c.")
    start=now.index("- **ARM vault spot coverage");end=now.index("- **NEXT:**",start)
    now=now[:start]+"""- **ARM vault spot coverage exact1 now SOURCE-APPLIED:** scripts/linux_gate.py bee9a16c,
  readyc520633d/ROOTpeer CLOSED. Original13 entries exact prefix; append5native modules:
  vectors, FileVaultIO(realflock/50kill/rotation/backups), LinuxCLI/FIFO, transportRSAsigning,
  processguard. No direct skip/xfail/Windowsfixture consumers; actualARM no-skip still required.
  Entire gate AST besides tuple exact; baseline/ledger/compare/limits/resources/timeouts/floor
  unchanged. Old P4ARM does not prove new vault source; transportRSA is not a new full
  encryptedRSA integration proof. Native gate/ARM execution NEXT, no acceptance yet.
"""+now[end:]
    now=now.replace("verify only11 affected ledger/scaffold cases; peer/apply ARM coverage, then\n  required whole L6 gates/ARM on the pinned source.", "freeze this exact coherent source and run unchanged authoritative whole L6 gate plus\n  official ARM with expanded spot coverage. Do not replay bounded cohorts separately.")
    text=text[:a]+now+text[b:]
    rows={
    "Linux ARM vault spot coverage":" SOURCE APPLIED exact1gate bee9a16c readyc520633d ROOTpeer CLOSED. Original13prefix+5nativevault/IO/FIFO/signing/guard modules only; allotherAST/baseline/ledger/resources/timeouts/floor exact. Claimsync18449EXIT0. OfficialARMpending/noP4donation/nofullencryptedRSAclaim. ",
    "Linux L6 proven ledger retirement":" BOUNDED NATIVE11PASS65696/1301pins/rawbc998263 afterreviewedexact2 ready9d62 ROOTpeere700/actual47typeGREENd65. Removed14L6pytest+2consolemypy only; allL7/skips/baseline/digest/rules exact. LedgercandidateCRLFf415→committedLFd975 JSONexact, bytespreserved; fullL6gatespending. ",
    "Linux-only runtime reconciliation (Windows remnants)":" ACTIVE draftPR18; docsmergedPR17. CLI13/core1190+opaque4/metadata167/contract33/integration63+repair8/ledger11/type47GREEN retained. ARMappend5reviewedsourceapplied; wholeL6gate+ARM NEXT. Orphanbackend/L7/init--replace/exportcustody OPEN; routerDEFERRED. "
    }
    lines=text.splitlines()
    for task,state in rows.items():
        ids=[i for i,x in enumerate(lines) if x.startswith("| "+task+" |")];assert len(ids)==1,task
        parts=lines[ids[0]].split("|");parts[3]=state;lines[ids[0]]="|".join(parts)
    text="\n".join(lines)+"\n";prepared.append((t,hand,raw,text))
(out/"linux_gate.before.py").write_bytes((tree/n).read_bytes())
for t,hand,raw,text in prepared:assert hand.read_bytes()==raw
(tree/n).write_bytes(p.read_bytes())
updates=[]
for t,hand,raw,text in prepared:
    assert hand.read_bytes()==raw;hand.write_text(text,encoding="utf-8",newline="\n")
    paths=["docs/HANDOFF.md"]+([n] if t==tree else [])
    for args in [("diff","--check","--",*paths),("add","--",*paths),("commit","-m","gate: cover native Linux vault and signing in ARM spot checks")]:
        subprocess.run(["git","-c","core.fsmonitor=false",*args],cwd=t,check=True)
    branch=git(t,"branch","--show-current");updates.append({"branch":branch,"head":git(t,"rev-parse","HEAD")})
    record={"updates":updates,"files":{n:sha(p)},"preimages":{n:row["before_sha256"]},"peer_sha256":sha(pp),"native11":native,"ledger_committed_LF":ledger_lf,"full_gate_ARM":"NEXT_NOT_YET_STARTED"}
    (out/"receipt.json").write_text(json.dumps(record,indent=2)+"\n",encoding="utf-8")
    subprocess.run(["git","-c","core.fsmonitor=false","push","origin",branch],cwd=t,check=True)
print(json.dumps(record),flush=True)