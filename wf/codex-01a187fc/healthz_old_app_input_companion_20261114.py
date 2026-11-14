from pathlib import Path
import ast
import hashlib
import json

R=Path('C:/Users/NSDAA/CRYPTO')
W=R/'.claude/worktrees/p6-public-core-healthz'
H=R/'.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1'
O=H/'public-healthz-author-v1/checkpoint-001-final-source9'
p='tests/unit/dash/test_app.py'
raw=(W/p).read_bytes()
rows=[]
for n in ast.parse(raw.decode('utf-8')).body:
    if not isinstance(n,ast.FunctionDef) or not n.name.startswith('test_'): continue
    count=1
    for deco in n.decorator_list:
        if isinstance(deco,ast.Call) and isinstance(deco.func,ast.Attribute) and deco.func.attr=='parametrize':
            names=ast.literal_eval(deco.args[0]); names=[v.strip() for v in names.split(',')] if type(names)is str else list(names)
            assert 'request' not in names
            assert isinstance(deco.args[1],(ast.List,ast.Tuple))
            count*=len(deco.args[1].elts)
    rows.append({'selector':p+'::'+n.name,'literal_cases':count})
assert (W/p).read_bytes()==raw
selector=O/'AFFECTED_OLD_APP_SELECTORS.json'
assert not selector.exists()
selector.write_text(json.dumps([r['selector'] for r in rows],indent=2)+'\n',encoding='utf-8')
data={'status':'SOURCE_INPUT_AFFECTED_PREPARATION_ONLY_NOT_EXECUTED','source_path':p,'source_sha256':hashlib.sha256(raw).hexdigest(),
      'concrete_cause':'Actual constructor now qualifies an additional immutable empty-health response; original _SOURCES expands by exacthealth entries/declaring healthwire source/currentmetadata. Unchanged old test functions consume these changed inputs. Root original pregate/import graph remains authoritative; this is not a discretionary blanket replay.',
      'rows':rows,'functions':len(rows),'literal_cases':sum(r['literal_cases'] for r in rows),
      'selector_sha256':hashlib.sha256(selector.read_bytes()).hexdigest(),
      'catalogue_limit':'CP AFFECTED_OLD_HTTP_SELECTORS contains reads+disable ONLY (actual72). This companion covers original app inputs separately; no invented94 receipt or pass list.',
      'final_source_checkpoint_sha256':'9b1cdd5b07690ca868ce1fb641467b406ba3b1b252391f3fffa41111d4d4f401'}
(O/'AFFECTED_OLD_APP_INPUTS.json').write_text(json.dumps(data,indent=2)+'\n',encoding='utf-8')
print(json.dumps({k:v for k,v in data.items() if k!='rows'},indent=2))
