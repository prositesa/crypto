from pathlib import Path
import hashlib,json,subprocess,ast
root=Path(r"C:/Users/NSDAA/CRYPTO"); tree=Path(r"C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO")
base=root/".cache/continuation-20261024"; vault=base/"windows-runtime-audit/linux-vault-recovery"
out=base/"linux-runtime-reconciliation/integration-v5-source-checkpoint"
assert not out.exists(); out.mkdir()
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def git(t,*a): return subprocess.check_output(["git","-c","core.fsmonitor=false",*a],cwd=t,text=True,encoding="utf-8").strip()
def pinned(p,d):
    assert sha(p)==d,str(p)
    return json.loads(p.read_text())
v4=pinned(vault/"l6-integration-candidate-v4/proof/source-ready.json","27aae87cb03cc4067d219c7a6d96c5a29feca3b03043011826b283f4c2b63741")
pinned(vault/"l6-integration-candidate-v4/proof/mv14-independent-review.json","8a4e9cba191acfd9e674f6d28dcb217bc8c2ff97fce967d21cbf4fc87b27e801")
v5=pinned(vault/"l6-integration-candidate-v5/proof/source-ready.json","ce4b3361173416fd7e38fceb93bf8bda1997273cbf2211d212180ab52ff03a41")
pinned(vault/"l6-integration-candidate-v5/proof/mv14-independent-review.json","365ad9bdba25c8e13c4b542d3a049a46b9978bed30b97ba4e99b7a58e757d646")
before={"tests/unit/vault/test_static_rules.py":"9408b650d2fe897508a3972eaecf88ba7729e5eec98ddd01e4716b71f2e33997","tests/unit/vault/test_private_half.py":"c2de728294bef73e892436ce535e9fa873f894660627df1b355cddc9934b3569"}
for r in v4["files"]:
    assert sha(Path(v4["candidate_root"])/r["path"])==r["sha256"]
for r in v5["files"]:
    assert sha(Path(v5["candidate_root"])/r["path"])==r["sha256"]
    assert sha(tree/r["path"])==before[r["path"]]
    assert next(x for x in v4["files"] if x["path"]==r["path"])["sha256"]==r["before_sha256"]
    ast.parse((Path(v5["candidate_root"])/r["path"]).read_text())
assert git(tree,"rev-parse","HEAD")=="74b613d9da0bf599b8462924914008a602a1db39"
assert git(root,"rev-parse","HEAD")=="25ddc4d4f5d1b8e554b5882a543db65792735131"
assert not git(tree,"status","--porcelain") and not git(root,"status","--porcelain")
defer=pinned(base/"router-deferral-20261025/auto-deploy-disabled.json","1877d197e95176aa91ee2bbceee85c5256230cb506db021fa1764940149b5b9a")

archives=base/"linux-archives/L6-INTEGRATION-V3-SOURCE"
evidence={}
for label in ["L6-CLI13-REPAIRED","L6-FILE-CONTRACT","L6-INTEGRATION-NEW","L6-COLLECT-A","L6-COLLECT-B","L6-COMMAND-A"]:
    r=json.loads((archives/label/"result.json").read_text())
    assert r["head"]=="74b613d9da0bf599b8462924914008a602a1db39" and r["source_unchanged"]
    assert r["log_sha256"]==sha(archives/label/"run.log")
    evidence[label]=r
def collect(label,leg):
    text=(archives/label/"run.log").read_text()
    report=json.loads(next(x[len("LINUX-GATE-RESULT "):] for x in text.splitlines() if x.startswith("LINUX-GATE-RESULT ")))
    step=report["steps"]["pytest-"+leg]
    assert step["exit"]==0 and step["report"]["exit_status"]==0 and not step["report"]["failures"]
    nodes=[x for x in text.splitlines() if x.startswith("tests/unit/ctl/") and "::" in x]
    assert len(nodes)==62 and len(set(nodes))==62
    for n in ["test_entry.py","test_key_model_wiring.py","test_market_entry.py"]:
        assert any(x.startswith("tests/unit/ctl/"+n+"::") for x in nodes)
    return nodes
nodes=collect("L6-COLLECT-A","A"); assert nodes==collect("L6-COLLECT-B","B")
(out/"collection-nodes.json").write_text(json.dumps({"source":"74b613d9","nodes":nodes,"pytest_A_B_exit":0,"outer_gate_exit":1,"qualification":"Collection only; outer official gate RED solely zero functional passes/floor, unchanged; no functional acceptance.","all1301pins_unchanged":True},indent=2)+"\n",encoding="utf-8")
(out/"manual-sync-9543.txt").write_text("sync win-naji: claude/project-status-remaining-dd262f at 25ddc4d4\ncode: integrated nothing; pushed nothing; wip2; backup4\nstate: up12 down0 conflicts0 skipped9887\nrouter: not reachable; outside home network; deployment deferred by user; auto_deploy=false\nrefused7697localdeletions; preserved\nterminal_exit=0\n",encoding="utf-8")
prepared=[]
decision="""

## 2026-10-25 — Defer router synchronization and deployment

User confirmed the laptop is connected to another network, then instructed:
«خل اي شئ يتزامن مع الراوتر بعدين».
Defer router file synchronization and deployment until later; continue source changes,
local Docker Linux verification, GitHub commits/PRs and shared project-state synchronization.
Do not require reconnecting to the home network to continue independent work. The supported
manifest setting auto_deploy is now false; its complete prior bytes and unchanged entry fields
are preserved in .cache/continuation-20261024/router-deferral-20261025/.
This is operational deferral, not Linux runtime deployment acceptance or permission for LIVE.
Do not re-enable automatic router deployment or run deploy without a later resume instruction.
The existing synchronizer may still report an unreachable read-only inventory probe; such a
report is not code/cache synchronization failure when the latter completed successfully.
"""
for number,t in enumerate((tree,root)):
    p=t/"docs/HANDOFF.md"; raw=p.read_bytes(); text=raw.decode("utf-8")
    (out/(str(number)+".HANDOFF.before.md")).write_bytes(raw)
    summary_start=text.index("## ملخص"); now_start=text.index("## Now ("); board_start=text.index("## Work board (")
    text=text[:summary_start]+"""## ملخص للمستخدم (Arabic summary for the user)

- التشغيل المعتمد كله على Linux في حاويات الراوتر؛ اللابتوب للتطوير والفحوص والمزامنة والتصفح فقط.
- أُجّل النشر ومزامنة ملفات الراوتر بطلب المستخدم، وعُطّل auto_deploy؛ الكود وأدلة الفحوص مستمران مع GitHub.
- تصحيح المعلومات مدموج PR17. ربط خزنة Linux في PR18 اجتاز13حالة أوامر مصححة و33عقدًا؛ التكامل63نجاحًا/فشلان في الاختبارات، وإصلاحهما المراجَع مطبّق بانتظار الفحص المتأثر. عقود الفصل167ناجحة محفوظة.
- الرابعة مكتملة وPR9 مدموج. الخامسة والسادسة محفوظتان؛ PR10 وPR14 ما زالا RED. بوابات نقل Linux الكاملة وإزالة البقايا باقية.

"""+text[now_start:]
    a=text.index("## Now ("); b=text.index("## Work board (",a); now=text[a:b]
    now=now.replace("- **User priority:", "- **Router operations DEFERRED by user 2026-10-25:** laptop is outside the home network.\n  auto_deploy=false; complete manifest preimage preserved, all other fields unchanged.\n  No deploy/router write/re-enable before later resume. Continue Linux checks and GitHub/cache.\n  Manualsync9543 EXIT0 at25ddc4d4/up12/down0/conflicts0 despite honest unreachable inventory;\n  refusal of7697 local deletions retained. This successful claim/state sync releases ledger2\n  for KR4 cache authoring only; retirement still conditional on actual proofs below.\n- **User priority:",1)
    old="""  retained plus3 real console-boundary controls. Native12failed+1affected PENDING; no
  production key-validation relaxation or133 replay."""
    new="""  retained plus3 real console-boundary controls. Actual13 repaired/affected PASS on74b,
  rawb3bf5000d627d4bfa4294da2d3e8b62fa768d28b246bab271b80a281e0012bd8;
  all1301pins unchanged. No production key-validation relaxation or133 replay."""
    assert old in now; now=now.replace(old,new)
    old="""  V3test9b3cc313/ROOTpeer08444149 now applied, no producer change; fresh check PENDING."""
    new="""  V3test9b3cc313/ROOTpeer08444149 applied; its errors are absent in actual47typecheck below."""
    assert old in now; now=now.replace(old,new)
    now=now.replace("  those diagnosed forms, but fresh actualWT typecheck is required before GREEN.","  those diagnosed forms, absent in actual47 diagnostic; only new integration test errors below remain.")
    now=now.replace("  V3/2e2bc18e/ROOTpeer448970be is now APPLIED; no167replay. Fresh coherent mypy47 PENDING.","  V3/2e2bc18e/ROOTpeer448970be APPLIED; plugin error absent in actual47 below, no167replay.")
    old="""  retained. Native integration and actualWT checks PENDING; no source-only pass donation."""
    new="""  retained. Actual74b/all1301pins: FileVault-only original contract33PASS/100deselected,
  raw5322e1de00bb1ed49d6fd7558e5a0fb27f4008e462ed78b86ab1ca8795635a28.
  New integration63PASS/2FAIL/raw5f2feff2c6651e009f622089492e94710cfe65d2eacb39e3c44efddf897cecaf:
  scanner falsely classifies exact legacy str.replace as a path write; delete actually decrypts0,
  contrary to new test oracle. V5 exact2/ce4b3361 peer365ad9bd CLOSED now APPLIED, preserves
  all other writer bans/private0/positive1 oracles; six direct negative controls added.
  ActualWT47 mypy RED3/raw81e644742a3eb124e6ba8bcacab92bbfa07df6442d6c0043b2295b062a1c0934;
  all47pins unchanged; all3 confined to test2. Type-onlyV4/27aae87c peer8a4e9cba
  included in V5. Next only affected typecheck and2failed+6new native, retain old63/33/13/167.
  No source-only pass donation/fullL6 claim."""
    assert old in now; now=now.replace(old,new)
    now=now.replace("source AFTER successful sync:", "cache authoring RELEASED after successful sync9543:")
    now=now.replace("  ROOT owns coordination/proof and KR4 may author cache only AFTER released claim sync.","""  Actual74b A/B collection each62 identical named nodes/3modules/innerpytest exit0, rawA28db05e6/
  Be5e8db7d; outer official wrapper remainsRED solely zero functional passes/floor, not functional
  acceptance. A4 commands actualPASS/rawe6c7b5e0; B proofs retained133/13. Type proof PENDING.
  ROOT owns coordination/proof; KR4 may author exact2 cache candidate after this recorded release.""")
    n=now.index("- **NEXT:**")
    now=now[:n]+"""- **NEXT:** check only repaired integration2+new6 and actualWT type delta; conditionally
  retire proved L6 ledger rows with independent review, then required whole gates/ARM. Keep L7,
  init--replace/export custody and deployment debt explicit. Router writes remain deferred.
  Preserve terminal results/current summary/Now/row in the same commit; no passed-scope replay.

"""
    text=text[:a]+now+text[b:]
    rows={
    "Linux L6 proven ledger retirement":" CLAIM RELEASED after manualsync9543 EXIT0 at25dd/up12/down0/conflicts0. Exact2 proposalcd389866; KR4 cache authoring allowed. A/Bcollection62identical nodes/3modules/innerpytest0, outerwrapperRED onlyfunctional-floor; notfunctionalPASS. A4commandsPASS/e6c7b5e0; B133/13retained. TypeproofPENDING; retain allL7/baseline/digest/equality/resources/floor. ",
    "Linux CLI native vault integration":" BOUNDED ACTUAL13PASS on74b/1301pins/rawb3bf5000 after V4four/faf668a0 peer3b212; original133P12F preserved. 280oldasserts+3consolecontrols retained. No133replay/productionvalidationwaiver. DraftPR18; fullL6/L7 OPEN. ",
    "Linux L6 integration and portable API docs":" Actual74b contract33PASS/100deselected/raw5322e1de; newintegration63P2F/raw5f2feff2; actual47mypyRED3/raw81e64474 alltest2. Reviewed typeV4/27aae87c peer8a4e and nativeV5/ce4b3361 peer365ad9bd APPLIED exact2, oldoracles retained+6controls. Nextaffectedtype and2failed+6newnative only; no fullL6/L7 claim. ",
    "Linux L6 functional scope and import contracts":" Native167PASS af5b/1301pins/raw546ece5e retained. Annotationc0d7/peer4489 clearsoriginalpluginerror in actual47; onlyintegrationtest3errors remain, repairappliedpendingtype. Old22contracts/rawscope/exact1CREDgrant unchanged. No167replay/fullL6claim. ",
    "Linux process memory guard":" BOUNDED NATIVE CLOSED 11LinuxPASS0ea/1281pins/raw067709bf, peerf20e665d. Existingconsole type errors absent in actual47; remaining3areintegrationtest2, repairedpendingcheck. Guardbeforeactualcustody; no unchanged11replay/fullCLIacceptance. ",
    "Linux-only runtime reconciliation (Windows remnants)":" ACTIVE draftPR18; docsCLOSEDmergedPR17/main1fec. ActualCLI13repairedPASS/nativecore1190+opaque4retained/metadata167/contract33; integration63P2Fandtype3testerrors repairedpendingaffectedchecks. L7/fullgates/ARM/init--replace/exportcustody OPEN. Routerdeployment explicitlyDEFERRED byuser; noWindowsproductruntime. "
    }
    lines=text.splitlines()
    for task,state in rows.items():
        inds=[j for j,line in enumerate(lines) if line.startswith("| "+task+" |")]
        assert len(inds)==1,task
        parts=lines[inds[0]].split("|"); parts[3]=state; lines[inds[0]]="|".join(parts)
    text="\n".join(lines)+"\n"
    marker="|---|---|---|\n"; pos=text.index(marker,text.index("## Work board ("))+len(marker)
    text=text[:pos]+"| Router synchronization deferral | win-naji; Codex01a16a93 ROOT | User deferred all router file sync/deploy; auto_deploy=false, complete manifest preserved in cache/router-deferral-20261025. No router writes; local Linux and GitHub/cache continue. Read-only unreachable inventory is not GitHub failure. Resume only on later user instruction. |\n"+text[pos:]
    answers=t/"docs/spec/readme-answers.md"; answer_raw=answers.read_bytes()
    assert "## 2026-10-25 — Defer router synchronization and deployment" not in answer_raw.decode("utf-8")
    (out/(str(number)+".answers.before.md")).write_bytes(answer_raw)
    prepared.append((t,p,raw,text,answers,answer_raw))
for r in v5["files"]:
    n=r["path"]; backup=out/"before"/n; backup.parent.mkdir(parents=True,exist_ok=True); backup.write_bytes((tree/n).read_bytes())
for t,p,raw,text,answers,answer_raw in prepared:
    assert p.read_bytes()==raw and answers.read_bytes()==answer_raw
for r in v5["files"]: (tree/r["path"]).write_bytes((Path(v5["candidate_root"])/r["path"]).read_bytes())
updates=[]
for t,p,raw,text,answers,answer_raw in prepared:
    assert p.read_bytes()==raw and answers.read_bytes()==answer_raw
    p.write_text(text,encoding="utf-8",newline="\n"); answers.write_text(answer_raw.decode("utf-8")+decision,encoding="utf-8",newline="\n")
    paths=["docs/HANDOFF.md","docs/spec/readme-answers.md"]+([r["path"] for r in v5["files"]] if t==tree else [])
    for args in [("diff","--check","--",*paths),("add","--",*paths),("commit","-m","vault: repair reviewed integration oracles and defer router deployment")]:
        subprocess.run(["git","-c","core.fsmonitor=false",*args],cwd=t,check=True)
    branch=git(t,"branch","--show-current")
    updates.append({"branch":branch,"head":git(t,"rev-parse","HEAD")})
    (out/"receipt.json").write_text(json.dumps({"updates":updates,"files":{r["path"]:r["sha256"] for r in v5["files"]},"preimages":before,"V5peer":"365ad9bdba25c8e13c4b542d3a049a46b9978bed30b97ba4e99b7a58e757d646","evidence":evidence,"router_writes":0,"ledger_claim_release":"sync9543 EXIT0; source conditional on proofs"},indent=2)+"\n",encoding="utf-8")
    subprocess.run(["git","-c","core.fsmonitor=false","push","origin",branch],cwd=t,check=True)
print(json.dumps({"updates":updates,"files":{r["path"]:r["sha256"] for r in v5["files"]},"next":"focused8 and actualWTtype; conditionalledger2"}),flush=True)