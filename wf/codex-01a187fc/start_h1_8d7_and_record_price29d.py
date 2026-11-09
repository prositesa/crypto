from pathlib import Path
import ast
import datetime
import hashlib
import json
import subprocess
import sys

R=Path('C:/Users/NSDAA/CRYPTO'); base=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107'
P=base/'native-contract-price-v1/handler-invalidation-remedy-v1/book-diagnostic-v1/phase-v1'
label='ROOT-PRICE-PHASE-29D-ARM'; rp=R/f'.cache/integration/receipts/{label}.json'
r=json.loads(rp.read_text(encoding='utf-8')); assert r['identity']=='PROVEN_CLEAN_AND_UNCHANGED'
raw=Path(r['worktree'])/f'.cache/linux-gate/{label}/run-0001/router-pytest-A.log'; data=raw.read_bytes()
(R/f'.cache/integration/receipts/{label}.router.log').write_bytes(data)
pref='NATIVE_BOOK_WAIT_DIAG '
d=next(json.loads(x[len(pref):]) for x in data.decode('utf-8').splitlines() if x.startswith(pref))
assert d['same_expected_futures_origin'] and set(d['closed_transport_rules'])=={'transport:connect:deadline_expired'}
(P/'ROOT_ACTUAL_PHASE_RESULT.json').write_text(json.dumps({'head':r['before']['head'],'grade':'ACTUAL_NATIVE_DIAGNOSTIC_RED_CLEAN_SOURCE','actual_book_transport_metadata':d,'raw_sha256':hashlib.sha256(data).hexdigest(),'proved':'original correct loopback origin; connect2000/read1000/total6000ms; connect deadline expires before fakehost sees anydepthrequest, p99looplag1266.75ms. AnyIO originalunclosedprotocol known.','limits':'exact TCP/cancellation/CPU cause unproven; no deadline or backend-selection waiver'},indent=2)+'\n',encoding='utf-8')
W=R/'.claude/worktrees/p5-native-reconciliation-runtime'; head='8d7dfea6c4cadb5e17a663b440db13e5177c8269'
assert subprocess.check_output(['git','rev-parse','HEAD'],cwd=W).decode().strip()==head
assert not subprocess.check_output(['git','status','--porcelain'],cwd=W)
Q=base/'native-position-absence-preflight-v1/physical-pass-publisher-v1/system-v2-source-consumer-v1/systemclock-native-commit-replay-v1'
pg=json.loads((Q/'writer-scope-v1/unprofile/pg/PG_RECEIPT.json').read_text(encoding='utf-8'))
assert pg['exit']==0 and pg['identity_exact']
selectors=(Q/'clk15/SELECTORS.txt').read_text(encoding='utf-8').splitlines(); assert len(selectors)==92
for selector in selectors:
    parts=selector.split('::'); p=W/parts[0]; assert p.exists()
    if len(parts)==2:
        tree=ast.parse(p.read_text(encoding='utf-8')); assert any(isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==parts[1] for n in tree.body)
for file,digest in pg['after']['canonical_plans'].items():assert hashlib.sha256((R/file).read_bytes()).hexdigest()==digest
for file,digest in pg['after']['tools'].items():assert hashlib.sha256((R/file).read_bytes()).hexdigest()==digest
p=R/'docs/HANDOFF.md'; b=p.read_bytes(); s=b.decode('utf-8')
old=next(x for x in s.splitlines() if 'STARTONLY ROOT-PRICE-PHASE-29D-ARM' in x)
utc=datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry=f'ANSWER {utc} TO CLAUDE/ROOT/RECON/E11/UID: ROOT-PRICE-PHASE-29D-ARM actualdiagnosticRED/CLEAN, canonicalraw/ROOT_ACTUAL_PHASE_RESULT saved: samecorrectloopbackorigin TRUE, actualconnect2s/read1s/total6s, transport:connect:deadline_expired BEFOREanyfakehostdepthrequest,127depthframesBUFFERING/4TIMEOUT/p99looplag1266.75ms; AnyIO unclosedprotocol proven, exactTCP/cancel/CPUcause stillunproven/no backend/deadlinewaiver. STARTONLY ROOT-H1H5-CLK8D7-ARM currentfailedCLK85literalfunctions+7remainingpaths (92ASTqualifiedselectors) onclean8d7/currentPG160GREEN+fullidentityexact. Retainold904+new3arch/13currentmechanisms/no replay; H1-H5 previouslyUNRUN, alloriginalrules held. SameW/source/HF/gitfrozen untilterminal. Reconreadonlynext_prior Code profileproposal sealed, no Sourceedits whilegate. SYSTEME11+UID issuedwork/stdlibcontext definingcofactors/genuineSQLiteCREATEDreopen15Source/staticpendingactualnative; postLEVERAGErestoreOPEN. SI9ClaudeactualrouteA sourceauthoring/routeBstillimage-mount-init OPEN; finaltrain/default/full5/6/deployOPEN.'
s=s.replace(old,entry,1)
summ=s.splitlines(keepends=True)
for i,line in enumerate(summ):
    if line.startswith('- SYSTEM:'):
        summ[i]='- SYSTEM: المنسق وممثلSYSTEM والحفظ والنتيجة والاستعادة مكتوبة؛ يُستكمل ربط العامل وكاتب قاعدة البيانات والتحقق من أصل قدراتهما. اختبار الاستعادة منSQLite مكتوب أيضًا، لكن التشغيل الفعلي الكامل لم ينجح بعد.\n'
    if line.startswith('- ٥و٦ مفتوحتان:'):
        summ[i]='- ٥و٦ مفتوحتان: TRAIN7 و١٤ طلبًا دُمجت فعلًا. فحوصSI9 السابقة١٬٥١٣ لكلجزء محفوظة، وتعديلالموافقة نجح١١ فيكلجولة. تحسينالمصالحة نجح١٣ضابطًا، لكنالتشغيلالمتكامل مازاليرفضسعرًا يتجاوزثانيتين؛ وضوابطأصلالسعر السبعةناجحة، وتجهيزالدفتر وإغلاقHTTP مفتوحان. باقيSYSTEM والتداولوالحفظوالاسترجاع والتشغيلالافتراضي، صورةالخزنةوعزلهاوتهيئةRoot، التزاماتالإضافاتالمخصصة، التجميعالنهائي والفحوصالشاملةوالمراجعةوالدمجوالنشروالقبول. لارأس مال ينتظرقرارالمستخدم.\n'
    tasks={
        '| P5 native raw1m contract-price publication |':' SAME16729d8 currentPG171GREEN/CLEAN; native origin7PASS onad6 retained, firstcaseRED:127depthBUFFERING, correctloopbackHTTPconnect2s TIMEOUT/0depthrequests, p99lag1266.75ms; originalunclosedprotocolAnyIO. Root measuredtransport/CPU cause next; limits/product3b/94asserts held. Nativewholecase/default/finaltrain/full5/6/deploy OPEN. ',
        '| P5 E13/E17 native reconciliation runtime |':' Source8d7 PG160GREEN/CLEAN; actual Writer13PASS/CLEAN54.90s. Original unprofiledN1stillRED topage1.927before/2.285after, preconditions311ms; same2s/5s4s3s30s held. Current failedCLK85+remainingarchitecture/H1-H5 nativeRUNNING; old904+3arch retained/no replay. Next measuredprior lookup hotspot; default/finaltrain/full5/6/deploy OPEN. ',
        '| P5 native PAPER SYSTEM setting producer |':' E11 actualcoordinator/actor/Source+UID actual4phase Store andgenuine15cases/SQLiteCREATEDreopen sourcewritten; original worker/Writer capability defining fences stillfinishing/staticqualification. No genuinefullpositive/nativepass yet; postLEVERAGErestoreproducer/default/finaltrain/full5/6/deploy OPEN. ',
        '| P6 SI9 authenticated initialization and recovery |':' PR166b347: old3a native1513each held, changedconsent11each actualGREEN/CLEAN; x86affected5632each+approvedskip1. Claude actualrouteA sourceimplementation ACKall15 inROOT_ROUTE_A_DESIGN_ACK; actualimage/mount/Rootinit routeB/default/fullgates/review/merge/deploy/full5/6 OPEN. ',
    }
    for prefix,status in tasks.items():
        if line.startswith(prefix):
            cells=line.split('|'); assert len(cells)==5; cells[3]=status; summ[i]='|'.join(cells)
assert p.read_bytes()==b; p.write_bytes(''.join(summ).encode('utf-8'))
subprocess.run(['git','add','docs/HANDOFF.md'],cwd=R,check=True)
subprocess.run(['git','commit','-m','Update current closure board and run uncollected hardening on qualified source'],cwd=R,check=True)
subprocess.run(['git','push','origin','main'],cwd=R,check=True)
command=[sys.executable,'-I','-B','-X','utf8',str(R/'_wf/claude-85437152/run_with_receipt.py'),str(W),'ROOT-H1H5-CLK8D7-ARM','router-pytest','--leg','A','--label','ROOT-H1H5-CLK8D7-ARM','--','-x',*selectors]
raise SystemExit(subprocess.run(command,cwd=R).returncode)
