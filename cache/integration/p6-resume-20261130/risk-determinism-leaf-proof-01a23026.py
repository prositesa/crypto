"""Read four DIAG captures and independently derive expected deterministic bytes."""
import ast
import copy
import hashlib
import json
import subprocess
from fractions import Fraction
from pathlib import Path

BASE = Path('C:/Users/NSDAA/.codex/worktrees/e4de/CRYPTO/.cache')
HIST = BASE / 'p6-risk-canonical-180f-01a23026'
CUR = BASE / 'p6-risk-fixture-repair-01a23026'
OUT = Path('C:/Users/NSDAA/CRYPTO/.cache/integration/p6-resume-20261130/risk-determinism-leaf-proof-01a23026.json')

def compact(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True)

def sha(value):
    return hashlib.sha256(compact(value).encode('ascii')).hexdigest()

def read_capture(source, label, marker):
    del source
    path = OUT.parent / 'risk-determinism-capture-logs-01a23026' / (label + '.pytest-B.log')
    lines = [s.split(marker, 1)[1] for s in path.read_text(encoding='utf8').splitlines() if marker in s]
    assert len(lines) == 1
    return json.loads(lines[0])

def node_count(old, new):
    if isinstance(old, dict) and isinstance(new, dict):
        return sum(node_count(old.get(k, object()), new.get(k, object())) for k in old.keys() | new.keys())
    if isinstance(old, list) and isinstance(new, list) and len(old) == len(new):
        return sum(node_count(a, b) for a, b in zip(old, new, strict=True))
    return int(old != new)

def account_position(symbol, amount):
    return {'symbol':symbol,'pool_id':'USD_M:USDT','side':'LONG','notional_usd':amount,
            'x_pos_usd':'-63','isolated_margin_usd':amount,'s_star':'99','whole_cover':True,
            'leverage':1,'predicted_rate':'0','last_rate':'0','is_fast':False,'inverse':False,
            'liquidation_price':'60'}

venue = {'venue':'BINANCE','pools':[
    {'pool_id':'USD_M:USDC','wallet_balance':'1000','margin_balance':'1000','usd_price':'1','coin_collateral':False},
    {'pool_id':'USD_M:USDT','wallet_balance':'9000','margin_balance':'9000','usd_price':'1','coin_collateral':False}],
    'positions':[account_position('ETHUSDT','10'),account_position('XRPUSDT','5')],
    'pending_entries':[],'day_start_equity_usd':'10000','hwm_nav':'1','nav_units':'10000',
    'reference_capital_usd':'10000','fast_realized_pnl_usd':'0','daily_latch':False,
    'fast_latch':False,'drawdown_rest_until_ns':None}
account = {'book':'PAPER','venues':[venue],'as_of_ns':1791619201000000000,'facts_seq':1,
           'registered_authorities':{},'total_latch':False,'fast_latch_total':False}
old_account_hash=sha(account)
venue.update({'realized_day_pnl_usd':'0','total_hwm_nav':'1'})
new_account_hash=sha(account)
assert old_account_hash == 'b56c5943ade9c5e678c58305461ee1f409291b99da96215a9b2ac25d25d51298'
assert new_account_hash == 'b14e4d180cfdd0ee7e2cb0dbf3fb2395ff0e2be4f224b48e446de87b40dff3da'

oldf=read_capture(HIST,'DIAG-P6-RISK-CANONICAL-HIST-01A23026','P6_CANONICAL_JSON=')['fingerprints']
newf=read_capture(CUR,'DIAG-P6-RISK-CANONICAL-CURRENT-01A23026','P6_CANONICAL_JSON=')['fingerprints']
oldp=read_capture(HIST,'DIAG-P6-RISK-PAYLOAD-HIST-01A23026','P6_POLICY_INPUTS_JSON=')
newp=read_capture(CUR,'DIAG-P6-RISK-PAYLOAD-CURRENT-01A23026','P6_POLICY_INPUTS_JSON=')
historical_source=subprocess.check_output(['git','-C',str(CUR),'show','180f343dbf50cae8c6415616fb59f71cc9b9ab42:tests/unit/risk/test_determinism.py'],text=True,encoding='utf8')
module=ast.parse(historical_source)
pins={}
for statement in module.body:
    if isinstance(statement, ast.AnnAssign) and isinstance(statement.target, ast.Name) and statement.target.id in ('GOLDEN','TWO_VENUES'):
        assert isinstance(statement.value, ast.Call)
        pins[statement.target.id]=ast.literal_eval(statement.value.args[0])
assert set(pins)=={'GOLDEN','TWO_VENUES'}
assert set(oldf)==set(newf)==set(oldp)==set(newp)=={'golden','two_venues'}
# Independent exact GR-1 arithmetic for known 10+5 margin, 63+63 loss and fee 0.0006.
assert 10000 * Fraction('0.4') - (63+63) == 3874
assert Fraction(15) + 2 * Fraction('0.0006') * 15 == Fraction('15.018')
assert 4000 - Fraction('15.018') == Fraction('3984.982')
results={}
for name in oldf:
    old=oldf[name]; current=newf[name]; p=oldp[name]; cp=newp[name]
    old_answer=json.loads(old['answer']); old_record=json.loads(old['record'])
    old_pin=pins['GOLDEN' if name=='golden' else 'TWO_VENUES']
    got={k:hashlib.sha256(v.encode('ascii')).hexdigest() if k in ('answer','record') else v for k,v in old.items()}
    assert got == old_pin
    assert sha(p['guard']) == old_answer['approval']['provenance']['guard_snapshot_sha256']
    assert sha(p['limits']) == old_answer['verdict']['limit_set_hash']
    assert sha(p['policy']) == old_answer['verdict']['policy_hash']
    assert p['policy']['guard_origin']['virtual_account_hash'] == old_account_hash
    assert p['policy']['guard_snapshot_hash'] == sha(p['guard'])
    # Apply only contract-derived new fields to the historical JSON, then compare every leaf.
    guard=copy.deepcopy(p['guard']); g=guard['venues']['BINANCE']
    assert not set(('fast_step','gap_exposure_usd','headroom_gap_usd','headroom_total_usd','open_count','realized_day_net_usd','total_hwm_nav','total_latch')) & set(g)
    g.update({'fast_step':'0.02','gap_exposure_usd':'15.018','headroom_gap_usd':'3984.982',
              'headroom_total_usd':'3874','open_count':2,'realized_day_net_usd':'0',
              'total_hwm_nav':'1','total_latch':False})
    limits=copy.deepcopy(p['limits']); l=limits['limits']
    changes={'risk.limits.daily_loss_fraction':('0.02','0.2'),
             'risk.limits.drawdown_breach_action':('FLATTEN','BLOCK_ONLY'),
             'risk.limits.max_drawdown_fraction':('0.1','0.25')}
    for key,(before,after) in changes.items(): assert l[key] == before; l[key]=after
    policy=copy.deepcopy(p['policy']); policy['guard_snapshot_hash']=sha(guard)
    policy['guard_origin']['virtual_account_hash']=new_account_hash
    assert {'guard':guard,'limits':limits,'policy':policy} == cp
    answer=copy.deepcopy(old_answer); verdict=answer['verdict']; approval=answer['approval']
    assert verdict['limit_set_status']=='REGISTRY_DEFAULT'
    verdict['limit_set_status']='USER_SET'; verdict['limit_set_hash']=sha(limits); verdict['policy_hash']=sha(policy)
    approval['limit_set_hash']=sha(limits); approval['provenance']['guard_snapshot_sha256']=sha(guard)
    approval['verdict_hash']=sha(verdict); del approval['approval_hash']; approval['approval_hash']=sha(approval)
    record=copy.deepcopy(old_record); record['verdict']=copy.deepcopy(verdict); del record['record_hash']; record['record_hash']=sha(record)
    assert compact(answer)==current['answer']; assert compact(record)==current['record']
    expected={'answer':sha(answer),'record':sha(record),'verdict_hash':sha(verdict),
              'approval_hash':approval['approval_hash'],'record_hash':record['record_hash'],
              'inputs_hash':old['inputs_hash'],'policy_hash':sha(policy),'derived_hash':old['derived_hash']}
    assert expected == {k:hashlib.sha256(v.encode('ascii')).hexdigest() if k in ('answer','record') else v for k,v in current.items()}
    results[name]={'old_pins':old_pin,'new_pins':expected,
        'answer_changed_leaves':node_count(old_answer,answer),'record_changed_leaves':node_count(old_record,record),
        'guard_changed_leaves':node_count(p['guard'],guard),'limits_changed_leaves':node_count(p['limits'],limits),
        'policy_changed_leaves':node_count(p['policy'],policy)}
proof={'status':'DIAGNOSTIC_NOT_QUALIFYING','source_old':'180f343dbf50cae8c6415616fb59f71cc9b9ab42',
       'source_new':'47d28035a6f298776b73920e19c9505c9c6ff8cb plus dirty test_determinism',
       'arithmetic':'stress min(100*0.30,100/5)*15 = 10000*0.03 = 300; 15.001 breaches',
       'guard_arithmetic':'total 4000 - 2*63 = 3874; gap 10+5+2*0.0006*(10+5) = 15.018; headroom 4000-15.018 = 3984.982',
       'limits_changes':changes,'account_added':{'realized_day_pnl_usd':'0','total_hwm_nav':'1'},
       'account_old_sha256':old_account_hash,'account_new_sha256':new_account_hash,'cases':results}
if OUT.exists():
    assert json.loads(OUT.read_text(encoding='utf8')) == json.loads(json.dumps(proof))
else:
    with OUT.open('x',encoding='utf8') as f: json.dump(proof,f,indent=2); f.write('\n')
for name,result in results.items(): print(name, 'answer/record/guard/limits/policy leaf counts',*[result[k] for k in ('answer_changed_leaves','record_changed_leaves','guard_changed_leaves','limits_changed_leaves','policy_changed_leaves')])
print('proof',OUT)
