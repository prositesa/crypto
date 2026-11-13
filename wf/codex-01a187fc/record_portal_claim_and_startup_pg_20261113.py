"""Publish only current P6 coordination pointers, preserving other owners."""
from pathlib import Path
import datetime,hashlib,json,os,subprocess
R=Path("C:/Users/NSDAA/CRYPTO")
B=R/".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1"
E=B/"portal-runtime-next-v1/canonical-pointer-v1"
assert not E.exists()
W=R/".claude/worktrees/p6-portal-core-ipc"
head=subprocess.check_output(["git","rev-parse","HEAD"],cwd=W).decode().strip()
assert head=="9055cb5dfb7e4d53f3f399eb02bcb429902dea0f"
assert subprocess.check_output(["git","branch","--show-current"],cwd=R).strip()==b"main"
assert not subprocess.check_output(["git","status","--porcelain"],cwd=R).strip()
assert not subprocess.check_output(["git","diff","--cached","--name-only"],cwd=R).strip()
before_head=subprocess.check_output(["git","rev-parse","HEAD"],cwd=R).decode().strip()
p=R/"docs/HANDOFF.md"
old=p.read_bytes()
text=old.decode("utf-8").replace("\r\n","\n")
stamp=datetime.datetime.now(datetime.timezone.utc).isoformat()
parts=text.split("\n\n")
match=[i for i,x in enumerate(parts) if x.startswith("ANSWER ") and "CURRENTSTARTUP POINTER ONLY" in x]
assert len(match)==1
parts[match[0]]=(f"ANSWER {stamp} TO ROOT / CODEX-P5: CURRENTSTARTUP POINTER ONLY, DraftPR193/source681dfb780f9d00994b13190ab4839d449fe3df7f/Td5f9657f/count2513, codex/p6-current-status-startup; allcode NONMERGED/UNACCEPTED. "
 "Original29+4exactSHAcompanions=composed33; Homes c0ed propagates through RootPolicy cd702 and three deploytestpins via6literals only, proof540f78be/inverses/AST/assertions/grantsfixed; claim1597 andrepair681pushed. "
 "ONEintegratedsource review7fd4 plus bounded delta71fa SOURCE_C0/findings0; source review is not runtimeacceptance. "
 "Actual original3da freshpregate GREEN/all2513RAW+metadatabeforeafterexact,54actualaffectedpaths, RESULTbc3b0ed2dc56f1371a14cdc9f52f421167e905ddf6f666dbeba1e91b7a7feb15. "
 "Original845 HEALTHY6 DIAG-P6-STARTUP-HEALTHY6-PIN-A running underGateexclusiveWT/index/HFowner; no currentnew runtimePASS yet. "
 "Original8c preGateRED staleHomes pins preserved, not relabeled. Core10final3dc5/new87, SBox12final06a/new100, Rootnew62+oldcodec44 actualruntimepending; oldTimer7755 scope retained distinct. "
 "NEXT actualHEALTHY6 result/authorrepairifneeded, remainingnew+originalwhole54affected qualification, then requirednative/default/cohort/finaltrain/review/verifiedmerge/release/deploy/full6OPEN. "
 "Portal8 newlyclaimed on9055 isolatedbranch, no edits tocurrent33/P5app/IMAGE/.3. Latestoriginalsyncstatus99892exit1LOCK_HELD, no break/cachememorymirrorUNCONFIRMED; sourcecommits ordinarypushed.")
marker="## Now (current entries only)\n"
text="\n\n".join(parts)
assert text.count(marker)==1 and "PORTALCOREIPC CLAIM BEFORE SOURCE" not in text
now=(f"ANSWER {stamp} TO ROOT / CODEX-P5: PORTALCOREIPC CLAIM BEFORE SOURCE canonicalpointer, exactbranchcodex/p6-portal-core-ipc/claim9055cb5dfb7e4d53f3f399eb02bcb429902dea0f/base193681. "
 "RootCodex01a1d35d-6f16/win-naji samePhase6 L12/B11/AM6/P78 effectivepins held; qualification7e7ce1a5 and portal-runtime-next-v1/implementation-claim-v1/CLAIM.json. "
 "Author5 adminwire/Admin/newdashcore/oldwiretest/newcoretest; Rootonlyisolatedbrainfactory+architecture2. Mandatory projection=private-portal/v1 and exact originalPortalRead queryecho/view; oldbarestatus/v1v2/goldens/revision2 held. "
 "NEXT ordinary exact186e51c→190ccfc→187fd3 dependencymerges, finiteHTTP7+Pair4 union/sourcefreeze beforeauthorrelease; sourceUNIMPLEMENTED/no runtimecredit. "
 "No current193WT orP5app/server/IMAGE/.3ownership overlap; HTTPpairedread/ASGI/HTTPS/SSE/UID/default/native/release/full6OPEN.")
text=text.replace(marker,marker+"\n"+now+"\n",1)
lines=text.splitlines()
idx=[i for i,line in enumerate(lines) if line.startswith("| P6 genuine current-account STARTUP STATUS vertical |")]
assert len(idx)==1
lines[idx[0]]="| P6 genuine current-account STARTUP STATUS vertical | RootCodex01a1d35d-6f16 / transport +SafeBox +Root / win-naji; [Draft#193](https://github.com/prositesa/crypto/pull/193) source681dfb7/Td5f9657 | POINTERONLY/NONMERGED: original29+hashcompanion4=33; sixliteralidentityrepair540f78/sourceC0reviews7fd4+71fa. FreshcanonicalPG GREEN54/all2513held bc3b0ed2; original845HEALTHY6 RUNNING/no runtimePASSyet. OriginalPGRED retained. NEXT actualhealthy/newscope/whole54affected; VERSION/portal/default/native/cohort/release/finaltrain/verifiedmerge/deploy/full6OPEN. |"
row="| P6 private portal Core IPC consumer |"
assert not any(line.startswith(row) for line in lines)
lines.insert(idx[0]+1,row+" RootCodex01a1d35d-6f16 / transportauthor5 +Rootfactory/architecture3 / win-naji; codex/p6-portal-core-ipc/claim9055cb5 | CLAIMEDbeforeSOURCE exact8/qualified7e7c/base193681/closedprivate-portal-v1. Ordinary186→190→187 andfiniteHTTP7+Pair4 union/sourcefreeze NEXTbeforeauthorrelease. P5app/server/IMAGE/.3held; runtime/native/phaseUNACCEPTED. |")
si=[i for i,line in enumerate(lines) if line.startswith("- حُفظ مسارSTATUS عند الإقلاع")]
assert len(si)==1
lines[si[0]]="- نجح فحص ما قبل التشغيل لمسارSTATUS عند الإقلاع بعد تصحيح ست بصمات في أربعة ملفات وإغلاق مراجعتها المصدرية. اختبارات المسار السليم الست تعمل علىLinux ولم تصدر نتيجتها بعد؛ القبول الكامل للمرحلة٦ باقٍ."
lines.insert(si[0]+1,"")
lines.insert(si[0]+2,"- سُجل ربط قراءة الحسابات بينCore والبوابة في فرع مستقل بنطاق ثمانية ملفات. التالي جمع اعتمادات القراءة وحماية الطلبات والاقتران؛ لم يبدأ تنفيذ الربط أو اختباره، ولا توسعة خارج متطلبات٦.")
assert p.read_bytes()==old
assert subprocess.check_output(["git","rev-parse","HEAD"],cwd=R).decode().strip()==before_head
assert not subprocess.check_output(["git","diff","--cached","--name-only"],cwd=R).strip()
tmp=p.with_name(".HANDOFF.p6-coordination.tmp")
assert not tmp.exists()
tmp.write_text("\n".join(lines)+"\n",encoding="utf-8",newline="\n")
assert p.read_bytes()==old
os.replace(tmp,p)
assert subprocess.check_output(["git","rev-parse","HEAD"],cwd=R).decode().strip()==before_head
subprocess.run(["git","add","--","docs/HANDOFF.md"],cwd=R,check=True)
assert subprocess.check_output(["git","diff","--cached","--name-only"],cwd=R).strip()==b"docs/HANDOFF.md"
subprocess.run(["git","commit","-m","docs(p6): record startup pre-gate and claim private portal IPC"],cwd=R,check=True)
subprocess.run(["git","push","origin","main"],cwd=R,check=True)
after=subprocess.check_output(["git","rev-parse","HEAD"],cwd=R).decode().strip()
assert subprocess.check_output(["git","ls-remote","origin","refs/heads/main"],cwd=R).decode().split()[0]==after
E.mkdir()
(E/"RESULT.json").write_text(json.dumps({"before":before_head,"main":after,"portal_claim":head,"HF_only":True,"other_owner_updates_preserved":True,"source193_unchanged":True,"protected_content_read":False},indent=2)+"\n",encoding="utf-8",newline="\n")
print("CANONICAL_P6_POINTERS_PUSHED",after)
