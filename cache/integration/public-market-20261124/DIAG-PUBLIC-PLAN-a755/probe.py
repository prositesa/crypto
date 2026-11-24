import base64,hashlib,json,runpy
from pathlib import Path
api=runpy.run_path('/work/scripts/public_market_history.py',run_name='public_plan_reclassification')
base=Path('/src/.cache/history-plan-input-a755')
inventory=(base/'inventory.json').read_bytes()
symbols=json.loads(inventory)['symbols']
sha=hashlib.sha256(inventory).hexdigest()
old=json.loads((base/'plan.json').read_bytes())
new=api['reclassify_plan'](old,symbols,sha)
rows=api['plan_rows'](new,symbols,sha)
assert new['listed_at_ms']==old['listed_at_ms'] and new['listed_files']==72800 and new['listed_bytes']==607245020793
assert len(rows)==3408 and new['selected_bytes']==306048977828 and new['artifact_bytes']==493879701
assert not new['unresolved']
summary={name:new[name] for name in ['listed_at_ms','listed_files','listed_bytes','selected_files','selected_bytes','artifact_bytes','inventory_sha256']}
print('PUBLIC-RECLASSIFIED-PLAN '+base64.b64encode(api['canonical'](new)).decode(),flush=True)
print('PUBLIC-RECLASSIFIED-SUMMARY '+json.dumps(summary),flush=True)
