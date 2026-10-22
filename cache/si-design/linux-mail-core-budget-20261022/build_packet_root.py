"""Closed source/raw epoch proof for mail-budget53+2, no repeated tests/imports."""
import ast
import base64
import hashlib
import json
from pathlib import Path

here=Path(__file__).resolve().parent
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
pins={p.relative_to(here/'source').as_posix():sha(p) for p in (here/'source').rglob('*') if p.is_file()}
assert len(pins)==8 and pins['src/trader_safebox/mail/core_budget.py']=='aa5984761d4f8db03a89b4545b8ebd01032ba7e0b23d14a37542e2ef643fe44d'
proof_path=here/'new2-old53-entire-module-AST-proof.json'
proof=json.loads(proof_path.read_text())
assert proof['all_other_module_AST_exact']
assert proof['new_test_sha256']==pins['tests/safebox/mail/test_core_budget.py']
runtime=[]
cohorts={}
for run,machine,count in [('run0003','x86_64',53),('run0004','aarch64',53),('run0005','x86_64',2),('run0006','aarch64',2)]:
    folder=here/'runs'/run
    receipt=json.loads((folder/'receipt.json').read_text())
    expected=receipt['source_before']
    assert expected==receipt['source_after'] and receipt['network']=='none' and receipt['root_repo_mount'] is receipt['account_mounts'] is False
    assert set(expected)==set(pins)
    for rel,value in expected.items():
        assert sha(folder/'source'/rel)==value
        if rel!='tests/safebox/mail/test_core_budget.py':assert value==pins[rel]
    for leg in ['A','B']:
        raw=(folder/('pytest-'+leg+'.stdout.txt')).read_text()
        row,=[json.loads(s.removeprefix('MAIL_BUDGET_RESULT ')) for s in raw.splitlines() if s.startswith('MAIL_BUDGET_RESULT ')]
        assert row['cases']==count and row['cases_by_file']=={'test_core_budget.py':count}
        assert row['exit']==row['failures']==row['errors']==row['skips']==0
        assert row['source_pins']==expected and row['machine']==machine and row['uid']==1000 and row['home']=='/home/tester'
        assert row['python'].startswith('3.14.8 ') and row['utf8_mode']==(leg=='B')
        ids=set(row['collected']);assert len(ids)==count
        cohorts.setdefault((machine,leg),[]).append(ids)
        runtime.append({'run':run,'machine':machine,'leg':leg,'cases':count,'receipt_sha256':sha(folder/'receipt.json')})
for key,parts in cohorts.items():
    assert len(parts)==2 and not(parts[0]&parts[1]) and len(parts[0]|parts[1])==55
assert len({frozenset(a|b) for a,b in cohorts.values()})==1
old=ast.parse((here/'runs/run0003/source/tests/safebox/mail/test_core_budget.py').read_text())
new=ast.parse((here/'source/tests/safebox/mail/test_core_budget.py').read_text())
new.body=[n for n in new.body if not(isinstance(n,ast.FunctionDef) and n.name in proof['only_added_functions'])]
assert ast.dump(old,include_attributes=False)==ast.dump(new,include_attributes=False)
statics=json.loads((here/'runs/run0005/receipt.json').read_text())['results'][0]
assert statics['label']=='statics' and statics['exit']==0 and statics['proof']['source_pins']==pins
assert len(statics['proof']['tools'])==3 and all(t['exit']==0 for t in statics['proof']['tools'])
mutation_path=here/'mutation-run0001/receipt.json'
mutation=json.loads(mutation_path.read_text())
assert mutation['exit']==0 and mutation['source_before']==mutation['source_after']==pins
rows=mutation['proof']['rows'];assert mutation['proof']['original_source_exact'] and len(rows)==9
assert rows[0]['id']=='BASELINE' and rows[0]['cases']==8
assert rows[0]['exit']==rows[0]['failures']==rows[0]['errors']==rows[0]['skips']==0
plan=json.loads((here/'mutation-run0001/plan.json').read_text())
source=(here/'source/src/trader_safebox/mail/core_budget.py').read_text()
for index,row in enumerate(rows):
    if index:
        assert row['exit']==row['cases']==row['failures']==1 and row['errors']==row['skips']==0
        item=plan['mutants'][index-1]
        assert row['id']==item['id'] and source.count(item['before'])==1
        assert hashlib.sha256(source.replace(item['before'],item['after']).encode()).hexdigest()==row['source_sha256']
    for stream in ['stdout','stderr']:
        data=base64.b64decode(row[stream+'_b64'],validate=True)
        assert hashlib.sha256(data).hexdigest()==row[stream+'_sha256']
        if stream=='stdout':
            assert (b'1 failed' if index else b'8 passed') in data
            marker,=[json.loads(s.removeprefix('SOURCE_PROOF ')) for s in data.decode().splitlines() if s.startswith('SOURCE_PROOF ')]
            assert marker['sha256']==row['source_sha256']
evidence={}
for p in sorted(here.rglob('*')):
    if p.is_file() and p.name!='packet.json':
        evidence[p.relative_to(here).as_posix()]={'sha256':sha(p),'bytes':p.stat().st_size}
out=here/'packet.json'
assert not out.exists()
out.write_text(json.dumps({
 'status':'ROOT_AUTHORED_CACHE_CORE_MAIL_BUDGET55_UNIQUE_GREEN_PENDING_INDEPENDENT_PEER',
 'source':'src/trader_safebox/mail/core_budget.py','tests':'tests/safebox/mail/test_core_budget.py',
 'source_pins':pins,'root_scope_sha256':sha(here/'root-scope.json'),
 'contract':'Core+sictl share10/hour100/day; normal70max preserves30urgentreserve,urgentcanborrowunusednormal. Urgent(template,condition)6h acrossactors. Rolling(now-window,now],0/maxu64/invalidfuturefactrefusal. PuredecisionALLOWhasnosend/reservation/READY/templateauthority.',
 'runtime':runtime,'unique_each_arch_leg':55,'no_full55_run_claim':'53case epoch+2 appendedcontrols finalepoch; allother testmoduleAST/source7exact, all4 unions disjoint55. No old53 rerun. Fresh finalfile strictstatics3all0.',
 'AST_proof_sha256':sha(proof_path),'statics_final':'runs/run0005/receipt.json',
 'mutations':{'path':'mutation-run0001/receipt.json','sha256':sha(mutation_path),'baseline8_pass':True,'functional_failures8':[r['id'] for r in rows[1:]],'final_test55_and_source8_exact':True},
 'history':'Initial statics run0001 RED24ruff+2mypy; format/nativekwonlyfactconstruction/namedconstant/oracleannotation placement fixes,run0002 RED2mypy ignorelocation. Preserved allraw snapshots. Source aa598 unchanged throughout runtime53/new2 andmutation8; no budget/limit/assertion weakened.',
 'limits':'Cacheonly newpolicyprimitive. No actualsource/docs/memory/grants/MANIFEST/SI7/queue/SMTP/network/mail/account/senderidentity/clock/atomicreservation/batch24/own150/RouterOS48/sanitizer/template/delivery/outageheartbeat completion. IDsopaque native text,not futurefullschema. Trusted per-mailboxhistory/classification/UTC/transaction supplied by futureowner, neverderivedhere. No arbitrarysameprocess privategraph isolation promise.',
 'evidence_pins':evidence
},indent=2)+'\n')
print(json.dumps({'packet':str(out),'sha256':sha(out),'evidence':len(evidence),'source_sha256':pins['src/trader_safebox/mail/core_budget.py'],'test_sha256':pins['tests/safebox/mail/test_core_budget.py'],'unique_each_arch_leg':55,'mutants':8}))
