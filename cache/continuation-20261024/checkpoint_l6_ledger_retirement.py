from pathlib import Path
import hashlib,json,subprocess
root=Path(r"C:/Users/NSDAA/CRYPTO");tree=Path(r"C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO")
base=root/".cache/continuation-20261024/linux-runtime-reconciliation"
cand=base/"l6-ledger-retirement-candidate";out=base/"l6-ledger-source-checkpoint";assert not out.exists();out.mkdir()
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def git(t,*a):return subprocess.check_output(["git","-c","core.fsmonitor=false",*a],cwd=t,text=True,encoding="utf-8").strip()
def pinned(p,d):assert sha(p)==d,str(p);return json.loads(p.read_text())
d=pinned(cand/"proof/source-ready.json","9d62ecbb1c3df0072b7b83fe5691ee7c73c2fa0fcf924d55c7d744665ebf2e4a")
pinned(cand/"proof/root-independent-review.json","e70030be8f73c897d0bb9d069b94153a26462fb401aa73ef95bf890672adeee0")
m=json.loads((base/"integration-v6-type-source-checkpoint/actual-worktree-mypy.json").read_text())
assert m["exit"]==0 and m["source47_unchanged"] and m["source"]=="06e5074ac2164c49a3d8af88ff3aee6a003cf3dd"
assert m["log_sha256"]==sha(base/"integration-v6-type-source-checkpoint/actual-worktree-mypy.log")=="d65cae0083d77ec23a4483dfe03fa5cbfde2ebbad3bc4205bfa20ae5ff3edceb"
assert git(tree,"rev-parse","HEAD")==m["source"]
assert not git(tree,"status","--porcelain") and not git(root,"status","--porcelain")
for r in d["files"]:
    assert sha(tree/r["path"])==r["before_sha256"]
    assert sha(Path(d["source_root"])/r["path"])==r["sha256"]
assert sha(tree/"scripts/linux_gate.py")==d["unchanged_gate_sha256"]
prepared=[]
for number,t in enumerate((tree,root)):
    p=t/"docs/HANDOFF.md";raw=p.read_bytes();text=raw.decode("utf-8");(out/(str(number)+".HANDOFF.before.md")).write_bytes(raw)
    text=text.replace("- تصحيح المعلومات مدموج PR17. ربط خزنة Linux في PR18 اجتاز13حالة أوامر و33عقدًا؛ اجتاز إصلاحا التكامل وستة ضوابط جديدة8حالات. نجاحات63و167محفوظة؛ إصلاح نوعي في اختبار واحد ينتظر فحص النسخة الفعلية قبل البوابات الكاملة.","- تصحيح المعلومات مدموج PR17. ربط خزنة Linux في PR18 اجتاز13حالة أوامر و33عقدًا و8حالات إصلاح وضبط؛ نجاحات63و167محفوظة. فحص الأنواع الفعلي47ملفًا بلا أخطاء؛ حُذفت استثناءات L6 المثبتة، والتحقق النهائي وتغطية ARM باقيان.")
    a=text.index("## Now (");b=text.index("## Work board (",a);now=text[a:b]
    now=now.replace("  Fresh actualWT47 typecheck required; no fullL6 claim.","  ActualWT47 on06e5074a is GREEN0errors/all47pins unchanged, rawd65cae0083d77ec23a4483dfe03fa5cbfde2ebbad3bc4205bfa20ae5ff3edceb.\n  This closes the conditional type proof; no fullL6 claim before authoritative gates.")
    now=now.replace("  Type proof PENDING.", "  Type proof actual47GREEN/d65cae00 is now closed.")
    now=now.replace("  primitive-contract annotation diagnostic was corrected separately).","  primitive-contract annotation diagnostic was corrected separately).")
    start=now.index("- **L6 closure ledger exact2")
    end=now.index("- **ARM vault spot coverage",start)
    now=now[:start]+"""- **L6 closure ledger exact2 is now SOURCE-APPLIED:** ready9d62ecbb/ROOTpeere70030be,
  files scripts/linux_ledger.json f415c6cb and tests/unit/scaffold/test_linux_gate.py fb1382ec.
  Removed only14 proved L6pytest rows+2 consolemypy rows; actual47GREEN now satisfies
  conditional type proof. Keep2L7pytest/2mypy(count4)/skip113+2/allfingerprints/history exact.
  Gate/baseline/digest/genericcompare/resources/deadlines/floors unchanged. Policy test helper
  now explicit historical accepted L6/L7 data, every old assertion/otherhelper ASTexact;
  live repository ledger validation remains live. Next only11 affected scaffold cases.
  Proof bindings: actual74bA/B collection62identical named nodes/3modules/innerpytest0,
  raw28db05e6/e5e8db7d; outer wrapper remainsRED only functional-floor, not functionalPASS.
  A4commands actualPASS/rawe6c7b5e0; Bfirst2 from genuine13 and second2 from exact selected
  singleton133 outcomes/unchangedAST. No successful cohort replay or new L7 waiver.
"""+now[end:]
    now=now.replace("obtain fresh actualWT47 type result for applied V6; conditionally\n  retire proved L6 ledger rows with independent review, then required whole gates/ARM.", "verify only11 affected ledger/scaffold cases; peer/apply ARM coverage, then\n  required whole L6 gates/ARM on the pinned source.")
    now=now.replace("whose diagnosed forms","whose diagnosed forms")
    text=text[:a]+now+text[b:]
    rows={
    "Linux L6 proven ledger retirement":" SOURCE APPLIED exact2 ready9d62ecbb ROOTpeere70030be after actual47typeGREEN/d65cae00. Removed14L6pytest+2consolemypy only; L7rows/skips/baseline/gate/digest/equality/resources/floor exact. Historicalpolicyfixture oldasserts exact/livevalidationlive. Next11affected scaffoldcases, no fullL6acceptance. ",
    "Linux L6 integration and portable API docs":" BOUNDED CLOSED: actualrepair8PASS3c80/1301pins/raw9175e36b plusretained63/33/13/167; V6type1/e9769445 ROOTpeercfbb applied. Actual47mypyGREEN06e/all47pins/d65cae00. Earlier63P2F/REDtypes retainedhistorical; fullL6/L7 gates/ARM pending. ",
    "Linux L6 functional scope and import contracts":" BOUNDED native167PASSaf5b/1301pins/raw546ece5e retained; actual47mypyGREEN06e/d65cae00 afterannotation+test-onlyrepairs. Old22contracts/rawscope/exact1CREDgrant unchanged; no167replay/fullL6claim. ",
    "Linux supported primitive import fence":" BOUNDED native167PASSaf5b/1301pins/raw546ece5e, actual47mypyGREEN06e/d65cae00. Separate23rddirectASTcontract exact13scope/2prefix; oldcontracts unchanged. No dynamic/transitive/universal-linkclaim/no167replay; wholegate/ARM OPEN. ",
    "Linux process memory guard":" BOUNDED CLOSED actual11LinuxPASS0ea/1281pins/raw067709bf peerf20e665d, actual47typeGREEN06e/d65cae00. Guardbeforeactualcustody, sourceunchanged/no11replay; fullCLI/L6 requiredgates remain. ",
    "Linux-only runtime reconciliation (Windows remnants)":" ACTIVE draftPR18; docsCLOSEDmergedPR17. CLI13repairPASS/core1190+opaque4retained/metadata167/contract33/integration63+repair8/actual47typeGREEN. ProvedL6ledger2shrunk/11verificationnext; ARMcoverageclaimed. Orphanbackend/L7/fullgates/init--replace/exportcustody OPEN; routerDEFERRED. "
    }
    lines=text.splitlines()
    for task,state in rows.items():
        inds=[i for i,x in enumerate(lines) if x.startswith("| "+task+" |")];assert len(inds)==1,task
        parts=lines[inds[0]].split("|");parts[3]=state;lines[inds[0]]="|".join(parts)
    text="\n".join(lines)+"\n";prepared.append((t,p,raw,text))
for r in d["files"]:
    p=out/"before"/r["path"];p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes((tree/r["path"]).read_bytes())
for t,p,raw,text in prepared:assert p.read_bytes()==raw
for r in d["files"]:(tree/r["path"]).write_bytes((Path(d["source_root"])/r["path"]).read_bytes())
updates=[]
for t,p,raw,text in prepared:
    assert p.read_bytes()==raw;p.write_text(text,encoding="utf-8",newline="\n")
    paths=["docs/HANDOFF.md"]+([r["path"] for r in d["files"]] if t==tree else [])
    for args in [("diff","--check","--",*paths),("add","--",*paths),("commit","-m","vault: retire proven L6 transition failures after native and type evidence")]:
        subprocess.run(["git","-c","core.fsmonitor=false",*args],cwd=t,check=True)
    branch=git(t,"branch","--show-current");updates.append({"branch":branch,"head":git(t,"rev-parse","HEAD")})
    record={"updates":updates,"files":{r["path"]:r["sha256"] for r in d["files"]},"preimages":{r["path"]:r["before_sha256"] for r in d["files"]},"peer_sha256":"e70030be8f73c897d0bb9d069b94153a26462fb401aa73ef95bf890672adeee0","actual47type":m,"scaffold11":"PENDING","fullL6gateARM":"PENDING"}
    (out/"receipt.json").write_text(json.dumps(record,indent=2)+"\n",encoding="utf-8")
    subprocess.run(["git","-c","core.fsmonitor=false","push","origin",branch],cwd=t,check=True)
print(json.dumps(record),flush=True)