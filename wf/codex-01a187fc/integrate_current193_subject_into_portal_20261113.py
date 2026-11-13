"""Ordinary dependency join: bring qualified startup fixture sources into the portal review branch."""
from pathlib import Path
import datetime,hashlib,json,re,subprocess
R=Path("C:/Users/NSDAA/CRYPTO");W=R/".claude/worktrees/p6-portal-core-ipc";U=R/".claude/worktrees/p6-current-status-startup";B=R/".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1";E=B/"portal-runtime-next-v1/dependency-current193-subject-v1";assert not E.exists()
dep="0c6aee68b3ae222a573e6b6302e2ed13b30fc5a7";parent="651d964fe2d60092dbbccfeb5d47c1be8efea886";sha=lambda x:hashlib.sha256(x).hexdigest()
assert subprocess.check_output(["git","rev-parse","MERGE_HEAD"],cwd=W).decode().strip()==dep and subprocess.check_output(["git","rev-parse","HEAD"],cwd=W).decode().strip()==parent
docs=["AGENTS.md","docs/HANDOFF.md","docs/spec/mistakes-ledger.md"];assert set(subprocess.check_output(["git","diff","--name-only","--diff-filter=U"],cwd=W).decode().splitlines())==set(docs)
E.mkdir()
for n in docs:
 for s in (1,2,3):
  raw=subprocess.check_output(["git","show",f":{s}:{n}"],cwd=W);p=E/f"stage{s}"/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(raw)
 p=E/"conflicts"/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes((W/n).read_bytes())
pattern=r"(?ms)^<<<<<<< [^\n]*\n(.*?)^=======\n(.*?)^>>>>>>> [^\n]*(?:\n|$)"
for n in (docs[0],docs[2]):
 p=W/n;old=p.read_bytes();t=old.decode("utf-8");blocks=re.findall(pattern,t);assert blocks
 t=re.sub(pattern,lambda m:m.group(1).rstrip()+"\n\n"+m.group(2).lstrip(),t)
 assert all(value.strip() in t for block in blocks for value in block if value.strip())
 assert not re.search(r"(?m)^(<<<<<<< |=======|>>>>>>> )",t)
 assert p.read_bytes()==old;p.write_text(t,encoding="utf-8",newline="\n")
own=(E/"stage2/docs/HANDOFF.md").read_text(encoding="utf-8");upraw=(U/"docs/HANDOFF.md").read_bytes();up=upraw.decode("utf-8");parts=own.split("\n\n");other=up.split("\n\n")
a=[i for i,x in enumerate(parts) if x.startswith("ANSWER ") and "CURRENTSTARTUP" in x];b=[i for i,x in enumerate(other) if x.startswith("ANSWER ") and "CURRENTSTARTUP" in x];assert len(a)==len(b)==1;parts[a[0]]=other[b[0]]
i=[i for i,x in enumerate(parts) if x.startswith("ANSWER ") and "PORTALCOREIPC " in x];assert len(i)==1;stamp=datetime.datetime.now(datetime.timezone.utc).isoformat()
parts[i[0]]=(f"ANSWER {stamp} TO ROOT / CODEX-P5: PORTALCOREIPC DraftPR194 exact9 sourceinputs composed viaordinaryjoin193source0c6aee68 intoportal651d964. DependencyCoretest3a11/Native77c1/MF872f matchactualupstreamsource, no mainmerge orinheritedGREEN. Allnamed9unchanged: authorrepair3qualified0b561/static91554/independent7494SOURCE_C0; rootarchrepair985cb/staticb081/pure20bf9bfd/independentf7ccSOURCE_C0 closesARCH01. PriorIR01IR02/ARCH01 findingsandallWIP/static/preparationfailures remainhistorical, notrelabeledruntime. "
 "Source9=original8+explicitproducerEOF1declaringcode_activation/_account beforeconstructor/bind, all8instanceguards; oldlegacy37/producer90payloadassertions/rootfactory6613/otherproducer3exact. Old37+new55authorcases +newarchitecture20 pytestUNRUN; actualpureASTcallbacksnotwholegate/nativeUIDacceptance. OriginalNETscanner2b193 unchanged/realconftest, Core2table/HTTP7/Pair4sourcefixed. "
 "ONEintegratedbatch reviewfinalH/T/countsealNEXT onexactcommitted9; boundedsourcefindingsclosedbutno author-issuedfinalC0/gateGREEN. Effectiveanswers2b73qualifiedd4cce/noIPC/field/model/policy/limit change; realaccounts/signin/Kimi/captures/canaries/probesBLOCKEDP7/P8decision/no earlyask/fakeReady. "
 "CurrentSTATUSsource0c6a requiredsubjectfailed2qualificationrunningunderGateonitsownfrozencopy; 50mscleanupfaultkept, originalframe1000restoredonlyfixture+grant3assertions; old243incomplete andalloldREDretained. Portal newcompositionrequiresoriginalPG/healthy+affectedarchitecture/private90/legacy+newtests, no transferoldcomponentgates. "
 "NEXT finalsource9seal then originalcurrentPG/healthy-first/affectedLinux; HTTPpairedread/ASGI/HTTPS/SSE/devicepairlifetime/UID/default/cohort/VERSIONhistory/release/finaltrain/verifiedmerge/deploy/full6OPEN. RootallPortalGitHF; SourceauthorsHOLD/no currentPortalruntime. Latest99892LOCK_HELD/cachememorymirrorUNCONFIRMED/no break.")
lines="\n\n".join(parts).splitlines();row="| P6 genuine current-account STARTUP STATUS vertical |";a=[i for i,x in enumerate(lines) if x.startswith(row)];b=[x for x in up.splitlines() if x.startswith(row)];assert len(a)==len(b)==1;lines[a[0]]=b[0]
row="| P6 private portal Core IPC consumer |";a=[i for i,x in enumerate(lines) if x.startswith(row)];assert len(a)==1;lines[a[0]]=row+" RootCodex01a1d35d-6f16 / sourceauthorsHOLD +Root / win-naji; [Draft#194](https://github.com/prositesa/crypto/pull/194) | Exact9composed/current1930c6a ordinaryjoined; IR01/IR02/ARCH01 SOURCE_C0 deltas7494+f7cc, allnew55+architecture20pytestUNRUN. FinalH/T/countsource sealNEXT→originalPG/healthy+affected/private90; no priorGREENtransfer/native/default/full6acceptance. |"
end=lines.index("## Now (current entries only)");a=[i for i,x in enumerate(lines) if i<end and x.startswith("- اجتاز تصحيح ضابط معمارية البوابة")];assert len(a)==1;lines[a[0]]="- أُغلقت مراجعة إصلاح ضابط المعمارية، وجُمعت اعتمادات الإقلاع المصححة في فرع البوابة. يلي تثبيت هوية النسخة بدء فحص التشغيل السليم والنطاق المتأثر؛ النتائج المصدرية وحدها لا تغلق المرحلة٦."
a=[i for i,x in enumerate(lines) if i<end and x.startswith("- نجحت الحالة المصححة لمسارSTATUS")];assert len(a)==1;lines[a[0]]="- اكتملت تصحيحات تجهيز الإقلاع وفحوصها الثابتة والمصدرية، واختبار الحالتين الأخيرتين جارٍ على نسخته الدقيقة. محاولة٢٤٣ السابقة محفوظة غير مكتملة؛ القبول الشامل والمرحلة٦ مفتوحان."
p=W/"docs/HANDOFF.md";old=p.read_bytes();assert (U/"docs/HANDOFF.md").read_bytes()==upraw;p.write_text("\n".join(lines)+"\n",encoding="utf-8",newline="\n")
dep_paths=["src/trader_safebox/data/MANIFEST.toml","tests/safebox/attestd/test_current_status_native_execution.py","tests/unit/service/test_brain_current_status.py"]
for n in dep_paths:assert (W/n).read_bytes()==subprocess.check_output(["git","show",dep+":"+n],cwd=W),n
nine={"src/trader_domain/brain_adminwire.py":"d236290a968775bd6cd125b92185d90047fe55f020da3a09b13a6a6daca5d15d","src/trader/sys/service/brain_admin.py":"4caae3c8664655e5049ca45062d219f513e2b4ac6c3d7b1c21e5af875fad7511","src/trader/sys/service/brain_portal_view.py":"3b66cb1db64f3d4eadc25fef0f9cc4dc380c5e7576783aebf26218f845484afe","src/trader_dash/core.py":"ccc57bab969b22af7726f2b7bc728e9f4e1ed018cb3d78d61047601756ede0ec","tests/unit/brain/test_adminwire.py":"ff01a680543643740692429ed0966cd1dfb7242e42884330471bdaedea3993a3","tests/unit/dash/test_core.py":"c61d70ad70d7fd07c93be0284fe1be15f2a4325b1d2c1b3a7dc28527afa82459","src/trader/sys/service/brain.py":"6613c60f0c963f28fa9a2c39cbf9f592bcf41251d03040d894a5d30cc0c03620","tests/architecture/rules/scope_portal.py":"4e0993d8303b3f524c46930985c9decf64d2fa16f568cfab3de65f123efe72db","tests/architecture/test_tripwires.py":"e812757172a70eb8c7e64643b53288e5a7d4cd35a55b12a31579815b3c450221"}
for n,h in nine.items():assert sha((W/n).read_bytes())==h,n
assert sha((W/"docs/spec/readme-answers.md").read_bytes())=="2b73d03415792ea820ba78bce760670c613b1d5f2e96fd3010482438cc49e2b9"
subprocess.run(["git","add","--",*docs],cwd=W,check=True);assert not subprocess.check_output(["git","diff","--name-only","--diff-filter=U"],cwd=W).strip();staged=subprocess.check_output(["git","diff","--cached","--name-only"],cwd=W).decode().splitlines();assert set(staged)==set(docs+dep_paths)
subprocess.run(["git","commit","-m","merge(p6): qualify portal IPC against current startup fixture sources"],cwd=W,check=True)
head=subprocess.check_output(["git","rev-parse","HEAD"],cwd=W).decode().strip();tree=subprocess.check_output(["git","rev-parse","HEAD^{tree}"],cwd=W).decode().strip();parents=subprocess.check_output(["git","show","-s","--format=%P",head],cwd=W).decode().split();assert parents==[parent,dep]
names=subprocess.check_output(["git","ls-tree","-r","--name-only",head],cwd=W).decode("utf-8").splitlines();assert "deploy/router/bootstrap.toml" not in names
for n,h in nine.items():assert sha(subprocess.check_output(["git","show",head+":"+n],cwd=W))==h,n
subprocess.run(["git","push","origin","codex/p6-portal-core-ipc"],cwd=W,check=True);assert subprocess.check_output(["git","ls-remote","origin","refs/heads/codex/p6-portal-core-ipc"],cwd=R).decode().split()[0]==head;assert not subprocess.check_output(["git","status","--porcelain"],cwd=W).strip()
(E/"RESULT.json").write_text(json.dumps({"head":head,"tree":tree,"count":len(names),"parents":parents,"source9":nine,"dependency3_exact":dep_paths,"protected_name_absent":True,"all9physical_and_committed_exact":True,"review_deltas":["7494eb80","f7cc9b98"],"runtime":"UNRUN fornewPortal","next":"finalsamebatchsource seal/exactPG/healthy+affected"},indent=2)+"\n",encoding="utf-8",newline="\n")
print("PORTAL_CURRENT_DEPENDENCY_JOINED",head,tree,len(names))
