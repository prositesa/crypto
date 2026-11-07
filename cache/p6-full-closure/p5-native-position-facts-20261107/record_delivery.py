from pathlib import Path
import hashlib
import importlib.util
import json
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO'); WORK=ROOT/'.claude/worktrees/p5-native-position-facts'; Q=Path(__file__).resolve().parent
def git(work,*args):return subprocess.check_output(['git',*args],cwd=work,encoding='utf-8').strip()
source='8f3113c601f900576d7bdb574dc35f175ff2b556'
assert git(WORK,'rev-parse','HEAD')==source and not git(WORK,'status','--porcelain')
first=json.loads((Q/'RESULT.json').read_text(encoding='utf-8'))
second=json.loads((Q/'failed11-remedy/RESULT.json').read_text(encoding='utf-8'))
assert first['actual_report']['outcomes']=={'passed':110,'failed':11}
assert second['actual_report']['outcomes']=={'passed':11} and second['qualified'] is True
assert second['after']==[] and second['own_remaining_containers']==[]
assert second['raw_log_sha256']=='4ab3257bd418bc6b189b4e99b9d5cae623a2e46b4c40dcccc114c006f9386383'
for name,pin in [('INDEPENDENT_WHOLE_COMPONENT_REVIEW_P6.json','030a5361a42667a3a5c1a231f7bf2eeeab65e32b35e32f6cce3514c6190654eb'),('INDEPENDENT_FIXTURE_DELTA_REVIEW_P6.json','c6cb81f1d2b44f6ab09ed94b70c1f14e7a1794c71368b05826ec61a09b947ee5')]:
    assert hashlib.sha256((Q/name).read_bytes()).hexdigest()==pin
status=('BOUNDED FOUR-FILE PRODUCER DELIVERED on source8f3113c601f900576d7bdb574dc35f175ff2b556 (production exact822b908c2), samePR134 handback. FIRST original Linux B on822/full2206 ZIP832e4ca1 remains actual110 PASS/11 FAIL, rawfb27630fdf8323a8b74455fe49cc60c8489b31e3212478f327e1bc4829a6657a. Eleven new config targets initially failed at strict fixture InstrumentKey construction, before target; repaired only by two explicit original key instances, whole-file inverse AST exact, all original assertions/production unchanged. Failed11 ONLY now strict11 PASS on8f311/full2206 ZIPa5f3f5ed, raw4ab3257bd418bc6b189b4e99b9d5cae623a2e46b4c40dcccc114c006f9386383; no skip/deselect/failure. Original HEAD/index/allphysical/frozen/ZIP/image/caller held and ownCID retired/label0 in both runs. No110 replay or fresh121 GREEN claim. Four-file statics GREEN; P6 whole-source review030a5361 and fixture-delta reviewc6cb81f1 CLOSED0. Original54+6 named test AST and3 affected H5 anchors held. Native consumers reuse exact own consume-once position_facts and ONE pure same_read_position_config(ReadSet,row) join; no defaults/extra GET/TTL/cache/new authority. Evidence .cache/p6-full-closure/p5-native-position-facts-20261107/INTEGRATION_HANDBACK.json. Source lease RELEASED TO UID for ordinary integration; next actual same-pass account projection/Store/Clock/current source controls plus current integrated full/native gates and review. This is not full E17/runtime/phase acceptance.')
handback={'status':'BOUNDED_PRODUCER_DELIVERED_INTEGRATION_RELEASED','source':source,'production_source':'822b908c2a2f78ae846016a672e8308fadf533c0','branch':'codex/p5-native-position-facts','scope':['src/trader/adapters/binance/recon_reads.py','src/trader_domain/recon_model.py','tests/unit/adapters/binance/test_recon_reads.py','tests/unit/recon/test_account_reader.py'],'first_native':first['actual_report']['outcomes'],'first_raw':first['raw_log_sha256'],'failed_only_remedy':second['actual_report']['outcomes'],'remedy_raw':second['raw_log_sha256'],'full_source_review':'030a5361','fixture_review':'c6cb81f1','actual_native_ARM_UNRUN':True,'same_PR134':True,'whole_gate_accepted':False,'phase_accepted':False,'next':'UID ordinarily integrate and consume exact same-pass facts/config helper; actual native projection/current Store/Clock commit source binding remains independent.'}
(Q/'INTEGRATION_HANDBACK.json').write_text(json.dumps(handback,indent=2)+'\n',encoding='utf-8')
for work in (WORK,ROOT):
    head=git(work,'rev-parse','HEAD');assert not git(work,'status','--porcelain')
    p=work/'docs/HANDOFF.md'; prior=p.read_text(encoding='utf-8');lines=prior.splitlines()
    for prefix,value in [('- **P5 native Binance position facts CURRENT:','- **P5 native Binance position facts CURRENT:** '+status),('| P5 native Binance position facts |','| P5 native Binance position facts | Root01a187fc author / P6 reviewer / UID consumer / win-naji | '+status+' |')]:
        ids=[i for i,l in enumerate(lines) if l.startswith(prefix)];assert len(ids)==1;lines[ids[0]]=value
    i=next(i for i,l in enumerate(lines) if l in {'## Summary for the user','## ملخص للمستخدم (Arabic summary for the user)'})
    end=next(j for j in range(i+1,len(lines)) if lines[j].startswith('## '))
    lines[i+1:end]=[l for l in lines[i+1:end] if not l.startswith('- ROOT ')]
    lines.insert(i+2,'- ROOT إصلاح معطيات المراكز سُلّم للربط: الحالات11 التي أخفقت بسبب fixture اجتازت الفحص بعد إصلاحها وحدها، والـ110 السابقة لم تُعد. المراجعتان أُغلقتا؛ ربط الحساب وفحص التشغيل الكامل ما زالا مطلوبين.')
    assert p.read_text(encoding='utf-8')==prior and git(work,'rev-parse','HEAD')==head
    p.write_bytes(('\n'.join(lines)+'\n').encode('utf-8'))
    branch=git(work,'branch','--show-current')
    for args in [['git','diff','--check'],['git','add','docs/HANDOFF.md'],['git','commit','-m','docs: deliver exact position facts after failed-only fixture controls pass'],['git','push','origin',branch]]:subprocess.run(args,cwd=work,check=True)
    result=git(work,'rev-parse','HEAD');assert git(work,'ls-remote','origin','refs/heads/'+branch).split()[0]==result
    print(json.dumps({'branch':branch,'head':result,'status':'PUSH_VERIFIED'}),flush=True)
