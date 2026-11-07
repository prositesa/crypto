from pathlib import Path
import ast
import hashlib
import importlib.util
import json
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO'); Q=Path(__file__).resolve().parent
def git(*args): return subprocess.check_output(['git',*args],cwd=ROOT,encoding='utf-8').strip()
assert not git('status','--porcelain')
head=git('rev-parse','HEAD')
source='822b908c2a2f78ae846016a672e8308fadf533c0'
train='4fcbadb364811f8da9ccb38208af50963b7440f7'
repair='6abc1f5f01ddad1126f91f0841449abce8b5fb36'
old='966bbe1121a81b2bcd31bdc2f8716dfb3d456e65'
path='tests/unit/scaffold/test_hypothesis.py'
before=ast.parse(git('show',old+':'+path))
after=ast.parse(git('show',repair+':'+path))
named=lambda tree:{n.name:ast.dump(n,include_attributes=False) for n in tree.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))}
a,b=named(before),named(after)
assert {n for n,v in a.items() if b.get(n)!=v}=={'run_under_seed'}
assert set(b)-set(a)=={'run_bounded','test_a_bounded_run_past_its_limit_is_killed_with_every_process_it_started'}
assert git('diff','--name-only',old,train).splitlines()==['AGENTS.md','docs/HANDOFF.md','docs/spec/readme-answers.md',path]
train_review={'status':'ROOT_INTEGRATED_SOURCE_DELTA_REVIEW_CLOSED_ZERO','repair_head':repair,'carrier_head':train,
 'parent_carrier':old,'source_delta':[path],'old_named_nodes_exact_except':['run_under_seed'],
 'finding':'Root inspected whole file and exact carrier relation. Original600s nested bound/seed/profile/selection/assertions preserved. New owned session terminates its inherited pipe holders and re-raises TimeoutExpired; original captured stdout/stderr and CompletedProcess classifier remain. New real child/grandchild pipe-holding regression uses original SystemClock and existing60s cleanup observation, not a raised gate/product limit.',
 'whole_gate':'RUNNING_NOT_ACCEPTED','router_delta':'RUNNING_NOT_ACCEPTED','merge_ack':False,
 'scope':'Source-only supplement to retained exact eight-head source disposition; no replay or upgrade of earlier INFRA; final original full GREEN plus exact native-source/pack bridge still required.'}
review_path=ROOT/'.cache/p6-full-closure/phase56-pr-closure-20261107/ROOT_TRAIN5R3_SOURCE_DELTA_REVIEW.json'
review_path.write_text(json.dumps(train_review,indent=2)+'\n',encoding='utf-8')
ir=Q/'INDEPENDENT_WHOLE_COMPONENT_REVIEW_P6.json'
assert hashlib.sha256(ir.read_bytes()).hexdigest()=='030a5361a42667a3a5c1a231f7bf2eeeab65e32b35e32f6cce3514c6190654eb'
assert git('ls-remote','origin','refs/heads/codex/p5-native-position-facts').split()[0]==source
status=('SOURCE IMPLEMENTED at822b908c2a2f78ae846016a672e8308fadf533c0 on codex/p5-native-position-facts, actual frozen original Linux B scope RUNNING (whole adapter/account-reader/decision projection plus affected H5 fill-join killer), full2206 ZIP832e4ca1. Ruff/format/mypy4 GREEN, original54+6 named test nodes AST exact. Public consume-once position_facts keeps only exact same returned original parse through its caller deadline; public pure same_read_position_config(ReadSet,row) is the ONE native/domain join for absent Binance USD_M margin/leverage using accepted complete same-pass keyed positions/config. No extra GET/default/TTL/account cache. P6 independent whole four-file source review CLOSED0, receipt030a5361a42667a3a5c1a231f7bf2eeeab65e32b35e32f6cce3514c6190654eb. All3 affected H5 anchors held. UID is released to ordinary DEVELOPMENT integration only; no source edit to frozen Root tree. Evidence .cache/p6-full-closure/p5-native-position-facts-20261107. Next: actual native terminal/afterguards, samePR134 native account consumer and integrated current acceptance; no runtime/phase acceptance.')
path=ROOT/'docs/HANDOFF.md'; original=path.read_text(encoding='utf-8'); lines=original.splitlines()
replacements=[('- **P5 native Binance position facts CURRENT:', '- **P5 native Binance position facts CURRENT:** '+status),
 ('| P5 native Binance position facts |','| P5 native Binance position facts | Root01a187fc author / P6 reviewer / UID consumer / win-naji | '+status+' |')]
for prefix,new in replacements:
    ids=[i for i,l in enumerate(lines) if l.startswith(prefix)]; assert len(ids)==1
    lines[ids[0]]=new
prefix='- **ROOT priority merge queue CURRENT'
i=next(i for i,l in enumerate(lines) if l.startswith(prefix))
lines[i]=lines[i].replace('First: train5R2 on966bbe112','First: train5R3 on4fcbadb36 (966bbe112 plus exact PR1466abc1f5f0)')
lines[i]+=(' R3 source supplement ROOT_TRAIN5R3_SOURCE_DELTA_REVIEW.json is CLOSED0 SOURCE ONLY; actual original full gate/router delta remain RUNNING. Prior R2 INFRA remains preserved. Root MERGE ACK remains FALSE pending actual GREEN and native source/pack bridge; do not wait for another routine permission after those acceptance conditions are met.')
prefix='- **ROOT to Claude85437152 coordination CURRENT'
i=next(i for i,l in enumerate(lines) if l.startswith(prefix))
lines[i]=lines[i].replace('Current train5R2 is966bbe112; dc3 is preserved RED.','Current train5R3 is4fcbadb36 with repaired nested-session cleanup PR146; R2 INFRA/dc3 RED are preserved.').replace('Integrated PR142 gate on4b4 is running with original3jobs/6slots;','Integrated PR142 gate4b4 ended INFRA in both legs; current ordinary proc merge bad0abc07 awaits affected input qualification;')
lines[i]+=(' SECOND CONCRETE CLAUDE PRODUCER REQUEST: the current config generation API is also required under your existing Store runtime/connection lease. See CLAUDE_CONFIG_GENERATION_API_REQUEST.json beside the startup request. It must detect actual same-owner external data/schema changes and cached repeated config DML without making unrelated financial writes stale, hot-path scans or queues; preserve all native Store writer/file/Clock/current lifetime guards. UID owns pure runtime/config consumers, Root never edits your active files. Please publish exact hook/source/controls to UID in this same HANDOFF, ahead of unrelated cleanup; no generic HUMAN config ingress is requested.')
prefixes=['- **P6 SI9 authenticated initialization and recovery CURRENT','| P6 SI9 authenticated initialization and recovery |']
for prefix in prefixes:
    i=next(i for i,l in enumerate(lines) if l.startswith(prefix))
    lines[i]+=(' Actual ordinary integration is now committed/push-verified bad0abc07bd0bbde51dd4cff8925be44a2a80ea9, parents7634dea93 and exact Root proc1dcd5592d; only HANDOFF conflict, all3 stages retained. E11 owns affected current inputs, no full unchanged gate replay and no inferred common seeded-timeout cause.')
i=lines.index('## ملخص للمستخدم (Arabic summary for the user)')
end=next(j for j in range(i+1,len(lines)) if lines[j].startswith('## '))
lines[i+1:end]=[l for l in lines[i+1:end] if not l.startswith('- ROOT ')]
lines.insert(i+2,'- ROOT مراجعة معطيات المراكز أُغلقت بلا ملاحظات واختبار لينكس جارٍ. حزمة142 استلمت إصلاح الراوتر بدمج عادي. إصلاح تعليق الدفعة الخامسة مُراجع، وفحصها الكامل وفحص الراوتر مستمران؛ لم يصدر قبول الدمج بعد.')
for i,line in enumerate(lines):
    if line.startswith('- **الدفعة ٥**'):
        lines[i]=line.replace('الفحص الثاني شغّال','الفحص الثاني انتهى بمهلة؛ أُصلح تعليق العملية الفرعية في PR146 والفحص الثالث4fcbadb36 شغّال')
assert path.read_text(encoding='utf-8')==original and git('rev-parse','HEAD')==head
path.write_bytes(('\n'.join(lines)+'\n').encode('utf-8'))
for args in [['git','diff','--check'],['git','add','docs/HANDOFF.md'],['git','commit','-m','docs: hand native position producer to consumer and review repaired train source'],['git','push','origin','main']]:subprocess.run(args,cwd=ROOT,check=True)
result=git('rev-parse','HEAD'); assert git('ls-remote','origin','refs/heads/main').split()[0]==result
print(json.dumps({'head':result,'status':'PUSH_VERIFIED','train_source_review_sha256':hashlib.sha256(review_path.read_bytes()).hexdigest()}),flush=True)
