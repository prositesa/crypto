"""Prepare a reviewable official manifest delta; do not install or deploy it."""
import hashlib
import json
from pathlib import Path

canonical=Path('C:/Users/NSDAA/CRYPTO')
area=canonical/'.cache/integration/public-market-20261124'
source=canonical/'.cache/sync-router/manifest.json'
original=source.read_bytes()
manifest=json.loads(original)
py='/data/recorder/venv/bin/python'
folder='/data/recorder/'
test={'argv':['{python}','-I','public_release_receipts.py'],'cwd':'cache/sync-router'}
def entry(name,src,dst,after,mode='0644',restart=None):
    return {'name':name,'src':src,'dst':dst,'mode':mode,'test':test,'after':after,'restart':restart}
inventory=folder+'market-symbols.json'
history=folder+'public_market_history.py'
seed=folder+'aggTrades-seed-plan.json'
inventory_check='import json,re,sys; x=json.load(open(sys.argv[1],encoding="utf-8")); s=x["symbols"]; assert x["schema"]==1 and len(s)==50 and len(set(s))==50 and all(isinstance(v,str) and re.fullmatch(r"[A-Z0-9]+USDT",v) for v in s)'
additions=[entry('market_symbols','cache/integration/public-market-20261124/pinned-market-symbols.json',inventory,[py,'-I','-c',inventory_check,inventory])]
for name in ['public_market_recorder','public_market_history','public_market_reconcile','public_deribit_recorder']:
    target=folder+name+'.py'
    additions.append(entry(name,'repo/scripts/'+name+'.py',target,[py,'-I',target,'--selftest' if name=='public_market_recorder' else '--help']))
additions.append(entry('public_aggtrades_seed','cache/integration/public-market-20261124/DIAG-PUBLIC-PLAN-a755/aggTrades-plan.json',seed,[py,'-I',history,'check-plan','--inventory',inventory,'--initial-plan',seed]))
additions.append(entry('start_public_market','repo/deploy/router/start-public-market.sh',folder+'start-public-market.sh',['sh','-n',folder+'start-public-market.sh'],'0755'))
additions.append(entry('start_recorder','repo/deploy/router/start-recorder.sh',folder+'start-recorder.sh',['sh','-n',folder+'start-recorder.sh'],'0755',['sh',folder+'start-recorder.sh']))
names={item['name'] for item in additions}
assert len(names)==8 and len(additions)==8
previous=[item for item in manifest['entries'] if item['name'] not in names]
assert len(manifest['entries'])-len(previous)==1 and [item['name'] for item in manifest['entries'] if item['name'] in names]==['start_recorder']
manifest['entries']=previous+additions
assert source.read_bytes()==original
destination=area/'manifest.public.pending.json'
assert not destination.exists()
destination.write_text(json.dumps(manifest,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
plan={'status':'PREPARED_NOT_INSTALLED','original_manifest_sha256':hashlib.sha256(original).hexdigest(),'pending_manifest_sha256':hashlib.sha256(destination.read_bytes()).hexdigest(),'pending_manifest':str(destination),'only': [item['name'] for item in additions],'entries':additions,'existing_other_entries_preserved':True,'activation':'parent installed last, self-check sh -n, official restart calls same parent; existing locks retain legacy workers','eligibility':'all shared full x86/native A/B GREEN + final integrated review + exact merged main + eight file hashes; reuse verifier is official manifest test','seed':'immutable632517byte plan; runtime plan is never source-managed','router_write':False}
(area/'deployment-preparation.json').write_text(json.dumps(plan,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
print('Prepared',len(additions),'official entries; retained',len(previous),'existing entries; actualmanifestunchanged')
