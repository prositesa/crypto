from pathlib import Path
import ast,json
E=Path('C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/native-core-schema-export-proposal-v1');J=E/'retained-startup-join-v1';I=json.loads((J/'CURRENT_PUBLIC_INPUTS.json').read_text(encoding='utf-8'))
old=json.loads((E/'preflight/PUBLIC_AST_INDEX.json').read_text(encoding='utf-8'))
runtime='src/trader/store/runtime.py';a=old['P5_owner'][runtime];b=I['landmarks'][runtime]
changed=[name for name in a if name not in b or a[name]['AST_sha256']!=b[name]['AST_sha256']]
print('CURRENT Runtime changed original functions vs a130:',json.dumps(changed));print('CURRENT Runtime new functions:',json.dumps(sorted(b.keys()-a.keys())))
for name in ['src/trader/sys/service/app.py','src/trader/sys/service/execution_bootstrap.py']:
    source=(J/'before/currentP5'/name).read_text(encoding='utf-8');lines=source.splitlines()
    print(name)
    needles=('bootstrap.prepare','ports.server_factory(', 'AdminServerFactory','_preflight_job','original_preflight','open_writer','factory.reap','store.close','preflight_job','_closed','NativePreflight')
    print('\n'.join(str(n+1)+': '+line for n,line in enumerate(lines) if any(k in line for k in needles)))
for name in ['tests/unit/service/test_execution_store.py','tests/unit/service/test_production_execution_inputs.py','tests/unit/service/test_default_paper_bootstrap.py','tests/unit/service/test_native_paper_fresh_bootstrap.py','tests/unit/service/test_app.py']:
    funcs=I['landmarks'][name]
    selected={name:row['lines'] for name,row in funcs.items() if name.startswith('test_') and '.' not in name and any(k in name for k in ('preflight','prepare','cancel','close','default','native','production','open','bootstrap','retire'))}
    print(name,json.dumps(selected))
