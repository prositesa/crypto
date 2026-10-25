from pathlib import Path
import ast,hashlib,json,subprocess
root=Path(r"C:/Users/NSDAA/CRYPTO");tree=Path(r"C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO")
base=root/".cache/continuation-20261024";candidate=base/"windows-runtime-audit/linux-vault-recovery/l6-integration-candidate-v6"
out=base/"linux-runtime-reconciliation/integration-v6-type-source-checkpoint";assert not out.exists();out.mkdir()
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def git(t,*a): return subprocess.check_output(["git","-c","core.fsmonitor=false",*a],cwd=t,text=True,encoding="utf-8").strip()
r=candidate/"proof/source-ready.json"; assert sha(r)=="e976944537e2a7a0c2371e26a03accc581fadb696d5fdec9968622f0aaccdb97"
d=json.loads(r.read_text());row,=d["files"];n=row["path"];p=Path(d["candidate_root"])/n
assert sha(tree/n)==row["before_sha256"] and sha(p)==row["sha256"]
a=ast.parse((tree/n).read_text());b=ast.parse(p.read_text())
helper=next(x for x in b.body if isinstance(x,ast.FunctionDef) and x.name=="_same_entry_opener")
assert ast.unparse(helper.returns)=="bool" and len(helper.body)==2
assert ast.unparse(helper.body[1])=="return consumer is original"
assert [ast.unparse(x.annotation) for x in helper.args.args]==["object","object"]
b.body.remove(helper)
class Norm(ast.NodeTransformer):
    def __init__(self): self.count=0
    def visit_Call(self,node):
        if isinstance(node.func,ast.Name) and node.func.id=="_same_entry_opener":
            assert len(node.args)==2 and not node.keywords
            self.count+=1
            return ast.Compare(left=node.args[0],ops=[ast.Is()],comparators=[node.args[1]])
        return self.generic_visit(node)
norm=Norm();b=norm.visit(b);assert norm.count==2 and ast.dump(a,include_attributes=False)==ast.dump(b,include_attributes=False)
peer={"status":"BOUNDED_TYPE1_PEER_CLOSED","ready_sha256":sha(r),"file_sha256":sha(p),"identity_helper":"plain bool exactly consumer is original, no TypeGuard/Any/cast/ignore","whole_AST_exact_after_inline2_and_removehelper":True,"allconsumerpatches_and_oracles_preserved":True,"issues":[],"native_reuse":"V5actual8PASS on3c80 retained; semantically identical identity helper, no exactbyte/nativeV6run claim. Final actualWT47 remains required."}
peerpath=candidate/"proof/root-independent-review.json";assert not peerpath.exists();peerpath.write_text(json.dumps(peer,indent=2)+"\n",encoding="utf-8")
assert git(tree,"rev-parse","HEAD")=="3c80d8f28c0e00558c798eb3e501beeffe40774c"
assert not git(tree,"status","--porcelain") and not git(root,"status","--porcelain")
gate="scripts/linux_gate.py"; gatesha="a01f90bc9b835033b50db3c74d33c92b1b4328fad7a0983bac1c122fe34ecc24";assert sha(tree/gate)==gatesha
native=json.loads((base/"linux-archives/L6-INTEGRATION-V5-SOURCE/L6-INTEGRATION-REPAIRED8/result.json").read_text());assert native["exit"]==0 and native["source_unchanged"] and native["log_sha256"]=="9175e36b64f1311d2ffc6d36b0c1254c12c4676a8e3359a8e577bdf0d61e865a"
prepared=[]
for number,t in enumerate((tree,root)):
    hand=t/"docs/HANDOFF.md";raw=hand.read_bytes();text=raw.decode("utf-8");(out/(str(number)+".HANDOFF.before.md")).write_bytes(raw)
    text=text.replace("- تصحيح المعلومات مدموج PR17. ربط خزنة Linux في PR18 اجتاز13حالة أوامر مصححة و33عقدًا؛ التكامل63نجاحًا/فشلان في الاختبارات، وإصلاحهما المراجَع مطبّق بانتظار الفحص المتأثر. عقود الفصل167ناجحة محفوظة.","- تصحيح المعلومات مدموج PR17. ربط خزنة Linux في PR18 اجتاز13حالة أوامر و33عقدًا؛ اجتاز إصلاحا التكامل وستة ضوابط جديدة8حالات. نجاحات63و167محفوظة؛ إصلاح نوعي في اختبار واحد ينتظر فحص النسخة الفعلية قبل البوابات الكاملة.")
    a=text.index("## Now (");b=text.index("## Work board (",a);now=text[a:b]
    old="""  all other writer bans/private0/positive1 oracles; six direct negative controls added.
  ActualWT47 mypy RED3/raw81e644742a3eb124e6ba8bcacab92bbfa07df6442d6c0043b2295b062a1c0934;
  all47pins unchanged; all3 confined to test2. Type-onlyV4/27aae87c peer8a4e9cba
  included in V5. Next only affected typecheck and2failed+6new native, retain old63/33/13/167.
  No source-only pass donation/fullL6 claim."""
    new="""  all other writer bans/private0/positive1 oracles; six direct negative controls added.
  Actual V5 on3c80/all1301pins: two repaired+six new cases8PASS,
  raw9175e36b64f1311d2ffc6d36b0c1254c12c4676a8e3359a8e577bdf0d61e865a; no old63/33/13/167 replay.
  ActualWT47 on74b RED3/raw81e64474 retained; V4/27aae87c peer8a4e includedV5.
  ActualWT47 on3c80 is RED2/rawbeaa6d6b7e85da8082745a21439bcd62bbaa7bc618d0491ad52bda466b6709ce;
  both test_private_half observers lose callable type after Any-LHS identity narrowing.
  Cause proved in actual import graph (probe rawe7813559), exact final shadow-file1 mypyPASS
  raw8e63ae22. V6/e9769445 plainbool identity helper is now applied, ROOT peer closed;
  no Any/cast/ignore/production change, all consumer patches/oracles ASTexact after inlining.
  Retain semantically unchanged V5native8, without an exactbyte V6native claim.
  Fresh actualWT47 typecheck required; no fullL6 claim."""
    assert old in now;now=now.replace(old,new)
    extra="""- **ARM vault spot coverage exact1 path CLAIMED:** scripts/linux_gate.py preimagea01f90bc.
  KR4 read-only proposal first, source AFTER claim sync. Append native Linux vault/format/
  FIFO/guard/signing coverage only, with zero Windows-skipped modules. Preserve existing
  spot entries, baseline/ledger semantics/limits/timeouts/resources. Prior P4ARM is not
  evidence for new vault source; genuine ARM gate remains required before L6 acceptance.
"""
    now=now.replace("- **NEXT:**",extra+"- **NEXT:**",1)
    now=now.replace("check only repaired integration2+new6 and actualWT type delta;", "obtain fresh actualWT47 type result for applied V6;")
    text=text[:a]+now+text[b:]
    lines=text.splitlines();task="Linux L6 integration and portable API docs";ids=[i for i,x in enumerate(lines) if x.startswith("| "+task+" |")];assert len(ids)==1
    parts=lines[ids[0]].split("|");parts[3]=" BOUNDED NATIVE repair8PASS3c80/1301pins/raw9175e36b plusretained63/33/13/167. Actual47type3c80RED2/rawbeaa6d6b narrowing onlytest1; exactV6e9769445 helperpeerROOT CLOSED applied, shadowtype1PASS/8e63ae22, freshactual47PENDING. Production/oracles/patches unchanged; no oldnative replay/fullL6claim. ";lines[ids[0]]="|".join(parts)
    text="\n".join(lines)+"\n";marker="|---|---|---|\n";pos=text.index(marker,text.index("## Work board ("))+len(marker)
    text=text[:pos]+"| Linux ARM vault spot coverage | win-naji; Codex01a16a93 ROOT / kr4_review; PR18 | CLAIMED exact1 scripts/linux_gate.py preimagea01f90bc; append Linuxvault/formats/FIFO/guard/signing modules only after claimsync and peer. Existing spot/baseline/ledger/limits/resources/timeouts unchanged. Read-only proposal pending; no ARM acceptance from prior P4 run. |\n"+text[pos:]
    prepared.append((t,hand,raw,text))
for t,hand,raw,text in prepared: assert hand.read_bytes()==raw
(out/"test_private_half.before.py").write_bytes((tree/n).read_bytes());(tree/n).write_bytes(p.read_bytes())
updates=[]
for t,hand,raw,text in prepared:
    assert hand.read_bytes()==raw;hand.write_text(text,encoding="utf-8",newline="\n")
    paths=["docs/HANDOFF.md"]+([n] if t==tree else [])
    for args in [("diff","--check","--",*paths),("add","--",*paths),("commit","-m","vault: preserve callable types in private-half observers")]:
        subprocess.run(["git","-c","core.fsmonitor=false",*args],cwd=t,check=True)
    branch=git(t,"branch","--show-current");updates.append({"branch":branch,"head":git(t,"rev-parse","HEAD")})
    record={"updates":updates,"files":{n:sha(p)},"preimages":{n:row["before_sha256"]},"peer_sha256":sha(peerpath),"native8":native,"ARM_claim1":{gate:gatesha},"ARM_release":"PENDING_CLAIM_SYNC","actualWT47":"PENDING"}
    (out/"receipt.json").write_text(json.dumps(record,indent=2)+"\n",encoding="utf-8")
    subprocess.run(["git","-c","core.fsmonitor=false","push","origin",branch],cwd=t,check=True)
print(json.dumps(record),flush=True)