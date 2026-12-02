import copy,hashlib,json
A='01JA0000000000000000000000'
B='01JB0000000000000000000000'
C='01JC0000000000000000000000'
created=1_791_619_200*1_000_000_000
entry={
'book':'PAPER','origin':'AI','strategy_version_id':'brk_vol@v1.2#9f3a1c22',
'decision_id':f'dec_{A}','opportunity_id':f'opp_{C}','venue':'USD_M','symbol':'BTCUSDT',
'reference_symbol':'BTCUSDT','action':'ENTER_LONG','trade_ref':'NEW','target_ref':'NONE',
'trigger_ref':f'opp_{C}','leg':0,'order_kind':'LIMIT','entry_price':'82760','time_in_force':'GTC',
'sizing':{'basis':'RISK_FRACTION','value':'0.005'},'reduce_fraction':None,'leverage_request':None,
'margin_type_pref':None,'protection':{'stop':{'trigger_price':'81518.6','working_type':'MARK_PRICE'},
'take_profits':[],'trailing':None},'invalidation_price':'81000','timeframe':'1h','raw_confidence':'0.6',
'risk_reward':'2','expected_value_r':'0.3','evidence_refs':[f'snp_{C}'],'authority_ref':f'dec_{A}',
'authority_kind':'PLAN','authority_valid_until_utc_ns':created+3_600_000_000_000,'authority_scope':{
'symbols':['BTCUSDT'],'clusters':[],'families':[],'excluded_symbols':[],'sides':['LONG']},
'created_utc_ns':created}
legacy=copy.deepcopy(entry)
legacy.update(action='CANCEL_ENTRY',trade_ref=f'trd_{A}',target_ref=f'ent-{B}',leg=1,
    order_kind=None,entry_price=None,time_in_force=None,sizing=None,leverage_request=None,
    margin_type_pref=None,protection=None,invalidation_price=None,timeframe=None)
current=copy.deepcopy(entry)
current['sizing']['value']='0.1'
def canonical(v):
    return json.dumps(v,sort_keys=True,separators=(',',':'),ensure_ascii=True,allow_nan=False).encode('ascii')
def summarize(v):
    body=canonical(v)
    identity_keys='strategy_version_id book venue symbol action trade_ref target_ref trigger_ref leg'.split()
    identity=canonical({'v':2,**{k:v[k] for k in identity_keys}})
    abc='0123456789ABCDEFGHJKMNPQRSTVWXYZ'
    bits=int.from_bytes(hashlib.sha256(identity).digest(),'big')
    ident='ti_'+''.join(abc[(bits>>(256-5*(i+1)))&31] for i in range(26))
    return {'sha256':hashlib.sha256(body).hexdigest(),'bytes':len(body),'intent_id':ident}

from fractions import Fraction
from math import floor

def down(value, quantum):
    return floor(value / quantum) * quantum

historical_entry=summarize(entry)
historical_cancel=summarize(legacy)
current_sizing_only=summarize(current)
assert historical_entry['sha256']=='15883bda37bb5f8c9497be1a3b148546461c79c0ddd8e6cf2d8145206c46ebdd'
assert historical_cancel['sha256']=='dadd786be25a5cd0ac8a8b3b80543f9ed938f04044efc245461f6e91a60c23b0'
assert historical_entry['intent_id']=='ti_J02WC314PP7HE3S7PNVZS58E0F'
assert historical_cancel['intent_id']=='ti_SE0E4WXWVKWNBWFSXAQ75KJFDG'

E=10_000
P=100
stop=99
lot=Fraction(1,1000)
risk_budget=E*Fraction('0.0025')
stress_move=Fraction('0.30')
stress_budget=E*Fraction('0.03')
requested=Fraction(3000,P)
best_by_leverage={
    L:down(min(requested,risk_budget/(P-stop),stress_budget/(P*min(stress_move,Fraction(1,L)))),lot)
    for L in range(1,6)
}
assert list(best_by_leverage.values())==[10,10,10,12,15]
margin=best_by_leverage[5]*P/5
assert requested==30 and risk_budget==25 and margin==300
guard_loss_per_unit=(P-stop)+Fraction('0.0006')*(P+stop)+Fraction('0.002')*stop
assert best_by_leverage[5]*guard_loss_per_unit < E*Fraction('0.005')*Fraction('0.98')
liq_price=Fraction(P)*(1-Fraction(1,5))/(1-Fraction('0.005'))
liq_gap=(P-liq_price)/P
assert liq_gap>max(Fraction('0.08'),4*Fraction('0.01'),4*Fraction('0.005'))

ratio_grid=Fraction(1,10**12)
depth=Fraction('0.20')-ratio_grid
draw_brake=down(1-(1-Fraction('0.25'))*(depth-Fraction('0.03'))/(Fraction('0.25')-Fraction('0.03')),ratio_grid)
day_brake=Fraction('0.50')
assert depth>Fraction('0.20')/2
sized={}
for notional in (200,300):
    wanted=Fraction(notional,P)
    effective=down(wanted*(P-stop)*draw_brake*day_brake/E,ratio_grid)
    quantity=down(E*effective/(P-stop),lot)
    sized[notional]={'quantity':str(quantity),'notional':str(quantity*P),'effective_risk_fraction':str(effective)}
assert sized[200]['quantity']=='21/50' and sized[300]['quantity']=='63/100'
assert Fraction(sized[200]['notional'])<50<Fraction(sized[300]['notional'])
assert Fraction(45,200)>Fraction('0.20') and Fraction(45,200)<Fraction('0.25')
assert Fraction(40,200)==Fraction('0.20')

result={
    'canonical_fixture':{'pre_feature_entry':historical_entry,'pre_feature_cancel':historical_cancel,
                         'changing_only_sizing_value_to_0.1':current_sizing_only},
    'stress':{'requested_quantity':str(requested),'cold_kelly_usd':str(risk_budget),'stress_usd':str(stress_budget),
              'max_closed_per_candidate_leverage':{L:str(value) for L,value in best_by_leverage.items()},
              'margin_at_5_usd':str(margin),'guard_stop_charge_at_q15':str(best_by_leverage[5]*guard_loss_per_unit),
              'unrounded_flat_maintenance_liquidation_gap':str(liq_gap)},
    'day_hard':{'loss_depth':str(depth),'drawdown_brake':str(draw_brake),'day_brake':str(day_brake),
                'before_after_declared_notional':sized,'min_notional':50},
    'h1':{'rebuilt_start_nav':1,'rebuilt_start_equity_usd':200,'rebuilt_realized_net_usd':-45,
          'rebuilt_current_equity_usd':155,'rebuilt_loss_fraction':str(Fraction(45,200)),
          'latch_synthetic_mark_equity_usd':170,'latch_closed_net_usd':-40,'latch_loss_fraction':str(Fraction(40,200))},
}
print(json.dumps(result,sort_keys=True,separators=(',',':')))
