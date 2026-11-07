from pathlib import Path
import hashlib
import json
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO');Q=Path(__file__).resolve().parent
def git(*args):return subprocess.check_output(['git',*args],cwd=ROOT,encoding='utf-8').strip()
assert not git('status','--porcelain');head=git('rev-parse','HEAD')
claim=Q/'NATIVE_MARKET_PLANS_MODULE_CLAIM.json'
assert hashlib.sha256(claim.read_bytes()).hexdigest()=='3d7e42162588336c548ee0a6ec363910b4999cfb8eab7557bc73ca8037352ca3'
config=(ROOT/'.claude/worktrees/p5-live-runtime-inputs/pyproject.toml').read_text(encoding='utf-8')
assert 'type = "acyclic_siblings"\nancestors = ["trader", "trader.adapters"]\n# depth 0:' in config
assert '\ndepth = 0\n' in config
path='src/trader/sys/service/native_market_plans.py'
for tree in ['p5-live-runtime-inputs','p5-native-reconciliation-runtime']:
    assert not (ROOT/'.claude/worktrees'/tree/path).exists()
disposition={'status':'SUPERSEDED_UNIMPLEMENTED_NO_NEW_MODULE_OR_MOVE','original_claim_sha256':hashlib.sha256(claim.read_bytes()).hexdigest(),'cause':'The initial assertion that actual AR-D-01 prohibits all intra-Sys module cycles was incorrect. Actual acyclic_siblings ancestors trader/adapters depth0 prohibits sibling package cycles, not call-time concrete imports inside Sys. Existing oms_runtime already uses actual concrete call-time imports.','minimal_repair':'P6 changes only its already owned order_records exact-class import to call-time after real runtime_inputs initialization. Genuine NativeMarketPlans class/object/source/engine/orders/writer/financial/Clock checks stay; no Protocol/type-name or DTO authority. UID keeps actual producer in original module.','new_file_absent':True,'product_function_move':False,'checks':'Meaningful real-source import/architecture and changed bridge controls; no function-move H1-H5 trigger from an abandoned proposal.','phase_accepted':False}
(Q/'NATIVE_MARKET_PLANS_MODULE_DISPOSITION.json').write_text(json.dumps(disposition,indent=2)+'\n',encoding='utf-8')
p=ROOT/'docs/HANDOFF.md';prior=p.read_text(encoding='utf-8');lines=prior.splitlines()
status=(' Precise correction before any new module/source move: the proposed native_market_plans.py extraction is SUPERSEDED_UNIMPLEMENTED. Actual AR-D-01 acyclic_siblings depth0 constrains sibling packages, not every intra-Sys call-time concrete import; the earlier blanket ban was incorrect. P6 owns minimal exact NativeMarketPlans import at call time under existing order_records lease, after real initialization. UID keeps actual producer in runtime_inputs; all real object/actor/engine/Store/Clock/source checks remain. No new module, function movement, Protocol/name/DTO/readiness authority. Existing oms_runtime pattern is reused with genuine import/architecture/native bridge checks. Original unacted claim retained plus NATIVE_MARKET_PLANS_MODULE_DISPOSITION.json; no unnecessary hardening replay from the abandoned move.')
for prefix in ['- **P5 E17 restored execution inputs CURRENT','| P5 E17 restored execution inputs |']:
    ids=[i for i,l in enumerate(lines) if l.startswith(prefix)];assert len(ids)==1
    i=ids[0];line=lines[i]
    if ' Root precise NEW-module claim:' in line:
        line=line.partition(' Root precise NEW-module claim:')[0]
    if prefix.startswith('|'):
        line=line.rstrip().removesuffix('|').rstrip()
        lines[i]=line+status+' |'
    else:lines[i]=line+status
i=lines.index('## ملخص للمستخدم (Arabic summary for the user)');end=next(j for j in range(i+1,len(lines)) if lines[j].startswith('## '))
lines[i+1:end]=[l for l in lines[i+1:end] if not l.startswith('- ROOT ')]
lines.insert(i+2,'- ROOT سلّمنا إصلاح معطيات المراكز. ظهر تعارض تحميل بين ربط مصدر الأوامر ومستهلكه؛ سيُصلح داخل الملف القائم بالطريقة المستخدمة في المنتج، وأُلغي اقتراح فصل ملف جديد قبل تنفيذه. إثبات سجل الصلاحيات على النسخة المثبتة هو عملي التالي.')
assert p.read_text(encoding='utf-8')==prior and git('rev-parse','HEAD')==head
p.write_bytes(('\n'.join(lines)+'\n').encode('utf-8'))
for args in [['git','diff','--check'],['git','add','docs/HANDOFF.md'],['git','commit','-m','docs: correct actual import contract and retain minimal native origin repair'],['git','push','origin','main']]:subprocess.run(args,cwd=ROOT,check=True)
result=git('rev-parse','HEAD');assert git('ls-remote','origin','refs/heads/main').split()[0]==result
print(json.dumps({'head':result,'status':'PUSH_VERIFIED','disposition_sha256':hashlib.sha256((Q/'NATIVE_MARKET_PLANS_MODULE_DISPOSITION.json').read_bytes()).hexdigest()}),flush=True)
