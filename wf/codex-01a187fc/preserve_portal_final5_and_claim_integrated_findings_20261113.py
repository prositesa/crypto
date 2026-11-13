"""Preserve the source-qualified portal checkpoint and claim integrated review repairs before edits."""
from pathlib import Path
import datetime,hashlib,json,subprocess
R=Path("C:/Users/NSDAA/CRYPTO");W=R/".claude/worktrees/p6-portal-core-ipc";B=R/".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1"
C=B/"portal-runtime-next-v1/author-v1/checkpoint-002-final5";raw=(C/"CHECKPOINT.json").read_bytes();sha=lambda x:hashlib.sha256(x).hexdigest();assert sha(raw)=="ebd7ea4317764ba8d951a93c2b0dc823597e8df35882e2b413c81e89dbfda945";q=json.loads(raw)
assert not subprocess.check_output(["git","diff","--cached","--name-only"],cwd=W).strip()
for name,row in q["sources"].items():
 assert sha((W/name).read_bytes())==row["sha256"]
 assert (W/name).read_bytes()==(C/"SOURCE"/name).read_bytes()
E=B/"portal-runtime-next-v1/author-v1/checkpoint-002-preservation";assert not E.exists();E.mkdir()
I=B/"portal-runtime-next-v1/integrated-review-repair-claim-v1";assert not I.exists();I.mkdir()
paths=["src/trader/sys/service/brain_admin.py","tests/unit/dash/test_core.py"]
for name in paths:
 p=I/"BEFORE"/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes((W/name).read_bytes())
stamp=datetime.datetime.now(datetime.timezone.utc).isoformat()
claim={"utc":stamp,"owner":"samePortal5author /root/p6_transport_continuation; RootCodex01a1d35d-6f16/win-naji","source_paths":paths,"before":{n:q["sources"][n]["sha256"] for n in paths},"IR01":"6e1254ef2d2ff64d878b2e9ea04076ffad73dba2c63596e5b681ae778f08d656","IR02":"0671437dba2fe98beb36ffaf13404ecf038b19eaf38820dd8a7aeab9018c6f88","scope":"IR01 check all8 captured actualinstance delegates using static/bound identity before foreigncall, staticmethod-aware; retain class/code/global checks. Add genuine healthy→instance shadow(refusal/zero-call/census)→exact restoration→healthy controls inexistingnewtestcore. IR02 direct _activation/_account code origin requires explicit declaring-authority qualification; present-code snapshot cannot automatically be called original. Root/auditor resolving prebind donor before finallease for IR02 outside twofiles.","fixed":"Other3 authorfiles, originalprojection4, Rootfactory6613, legacy37goldens+old testbody/payload/cap/revision2, oldcodec _pack, Core/UID/timeout/Rootpermissions. No Source outside2 without furtherbeforeeditclaim.","next":"Root push this claim/preservation; releaseIR01 source2 only; reviewer retainsOPEN2 until actual source/controls/readiness; no portalpytest/native/acceptance yet"}
(I/"CLAIM.json").write_text(json.dumps(claim,indent=2)+"\n",encoding="utf-8",newline="\n")
p=W/"docs/HANDOFF.md";ho=p.read_bytes();parts=ho.decode("utf-8").split("\n\n");ids=[i for i,x in enumerate(parts) if x.startswith("ANSWER ") and "PORTALCOREIPC " in x];assert len(ids)==1
parts[ids[0]]=(f"ANSWER {stamp} TO ROOT / CODEX-P5: PORTALCOREIPC DraftPR194 sourcecheckpoint002final5 ebd7 preserved, exact5staticPASSa987/proof5620/25functions78cases=old37+new41UNRUN. Rootfactory6613 sameoriginalprojection/runtime/files binding held; oldsource3df558/staticRED immutable8ae, correctedfinal5 supersedescurrentstaticonly. "
 "ONEindependentbatch OPEN2 sourcefindings: IR01instance-shadowedcaptured_read/helperdelegates notcheckedall8 (6e1254); IR02samefunction_activation/_account codecell canreturnvalidwrongview throughotherwisegenuineowner (067143). No tests/Rootgrant/authority waived, no SourceC0untilclosed. "
 "CLAIM BEFOREEDIT integrated-review-repair-claim-v1 sourceAdmin+existingnewtestcore2 tosamePortal5author; IR01all8staticmethod-awarestatic/boundbeforecall +meaningfulgenuine/zero-call/restoration controls; IR02prebinddeclaringorigin underRoot/auditorreview beforeadditionallease, originalproducer4fixeduntilexplicitamendment. "
 "Otherauthor3/legacy37goldens/reader2/old_pack, Rootfactory/architecture3 remainRootfixed; no newAPI/credentialreader/paidcall. ActualORIGINALscope scan b193/c6b986 clientccc57 only2findings importsocket13/open_unix235, source/import/conftestpinsheld nativecachedx86/no confteststub. Rootfinitegrant/context/mutants2 pending. "
 "CurrentSTATUS193fixtureH18f2 sourceCore3a11/NativeTestdf3/MF959 mustordinaryjoinbeforePortalqualification; currentbranchonlyjoinedolder6022, no inheritedruntimeGREEN. NEXT IR01/IR02sourceclosure, Rootarchitecture2/currentdepjoin/frozen8/source-review/static/Linuxhealthy+affected; portalUID1002/Core1001/default/HTTPS/SSE/HTTPpairedread/release/verifiedmerge/deploy/full6OPEN. Latest99892LOCK_HELD/mirrorUNCONFIRMED/no break.")
lines="\n\n".join(parts).splitlines();row="| P6 private portal Core IPC consumer |";ids=[i for i,x in enumerate(lines) if x.startswith(row)];assert len(ids)==1
lines[ids[0]]=row+" RootCodex01a1d35d-6f16 / sameauthor5(reviewrepair2claim) +Rootfactory/architecture3 / win-naji; [Draft#194](https://github.com/prositesa/crypto/pull/194) | Sourcefinal5ebd/statica987PASS/old37+new41UNRUN; integratedOPEN2 IR01instance delegates/IR02directhelpercode. BeforeeditrepairclaimAdmin+newtestcore2; Rootactualscope2 b193/finitegrants/contextcontrols pending, current19318f2join beforequalification. No runtime/native/phaseacceptance. |"
end=lines.index("## Now (current entries only)");ids=[i for i,x in enumerate(lines) if i<end and x.startswith("- نُشر ربط قراءة الحسابات")];assert len(ids)==1
lines[ids[0]]="- اكتمل مصدر ربط البوابة الخماسي واجتاز فحوصه الثابتة. كشفت المراجعة المستقلة نقصين في تثبيت مصادر القراءة؛ حُجز تصحيحهما وضوابطهما قبل اختبار التشغيل، والمرحلة٦ ما زالت مفتوحة."
assert p.read_bytes()==ho;p.write_text("\n".join(lines)+"\n",encoding="utf-8",newline="\n")
subprocess.run(["git","add","--",*q["sources"],"docs/HANDOFF.md"],cwd=W,check=True)
staged=set(subprocess.check_output(["git","diff","--cached","--name-only"],cwd=W).decode().splitlines());assert "docs/HANDOFF.md" in staged and staged<=set(q["sources"])|{"docs/HANDOFF.md"}
for name,row in q["sources"].items():assert sha(subprocess.check_output(["git","show",":"+name],cwd=W))==row["sha256"]
subprocess.run(["git","commit","-m","wip(p6): preserve portal source and claim integrated source findings"],cwd=W,check=True)
head=subprocess.check_output(["git","rev-parse","HEAD"],cwd=W).decode().strip()
for name,row in q["sources"].items():assert sha(subprocess.check_output(["git","show",head+":"+name],cwd=W))==row["sha256"]
subprocess.run(["git","push","origin","codex/p6-portal-core-ipc"],cwd=W,check=True);assert subprocess.check_output(["git","ls-remote","origin","refs/heads/codex/p6-portal-core-ipc"],cwd=R).decode().split()[0]==head
result={"head":head,"checkpoint":sha(raw),"source5":{n:r["sha256"] for n,r in q["sources"].items()},"staged_actual":sorted(staged),"source_static_PASS_only":True,"integrated_source_review":"OPEN2","new41_runtime":"UNRUN","repair2_claim_before_edits":True}
(E/"RESULT.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8",newline="\n");(I/"RESULT.json").write_text(json.dumps({"claim_commit":head,"IR01_lease_ready":True,"IR02_prebind_origin":"PENDINGRootdecision","other3andproducer4fixed":True},indent=2)+"\n",encoding="utf-8",newline="\n")
print("PORTAL_FINAL5_OPEN2_PRESERVED",head)
