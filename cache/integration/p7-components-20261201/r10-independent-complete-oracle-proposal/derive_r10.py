"""Reconstruct the exact approved R10 sample independently with Python's standard library."""
import ast, json, pathlib, subprocess
from decimal import Decimal
from hashlib import sha256

def exact(path,head):
    return subprocess.check_output(['git', '-C', str(REPO), 'show', f'{head}:{path}'])

def decimal_text(value):
    text = format(Decimal(value),'f')
    if Decimal(value)==0:
        return '0'
    return text.rstrip('0').rstrip('.') if '.' in text else text

def method_values(source, contract):
    method = next(row for row in ast.parse(contract).body if isinstance(row, ast.AnnAssign)
                  and isinstance(row.target, ast.Name) and row.target.id=='METHOD_KEYS')
    pairs = ast.literal_eval(method.value.args[0])
    methods = {}
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node,ast.Call):
            continue
        kws = {opt.arg:opt.value for opt in node.keywords}
        name = node.args[0] if node.args else kws.get('name')
        if not isinstance(name,ast.Constant) or type(name.value) is not str or name.value not in pairs:
            continue
        default = kws['default']
        if isinstance(default,ast.Call) and isinstance(default.func,ast.Name) and default.func.id in ('with_default','Decimal'):
            default=default.args[0]
        value=ast.literal_eval(default)
        key=pairs[name.value]
        assert key not in methods,name.value
        if type(value) is str and key != 'stats_timeframe':
            value=decimal_text(value)
        assert type(value) in (str,int),name.value
        methods[key]=value
    assert set(methods)==set(pairs.values()),set(pairs.values())-set(methods)
    return methods

def canonical(value):
    return json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=True,allow_nan=False).encode('ascii')

def digest(value):
    return sha256(canonical(value)).hexdigest()

def derived_body(methods):
    scenarios={'v':1,'coins':['BTC'],'days':[1,2],'moves':[['-0.01'],['0.01']],
               'sigmas':{'BTC':'0.005'},'short_history':[]}
    body={'scenario_set_hash':digest(scenarios),'method':methods,
          'matrix_coins':['BTC'],'matrix_groups':{'BTC':'CRYPTO'},'matrix_values':[],
          'stress_moves':[['BTC','LONG','0.3'],['BTC','SHORT','0.3']],
          'instruments':[{'venue':'USD_M','symbol':'BTCUSDT','vol_quality':'OK',
            'sigma_now':'0.005','sigma_ref':'0.005','sigma_1h':'0.005','sigma_1d':'0.005',
            'sigma_floor':'0.005','atr_quality':'OK','atr':'100'}]}
    return scenarios, body


from fractions import Fraction

NOW=1791619201000000000
def value_str(n): 
    assert n.denominator==1
    return str(n.numerator)
def build_policy(methods, current):
    ceiling={'values':{'RISK_PER_TRADE':'0.1','DAILY_LOSS':'0.2','DRAWDOWN_FLATTEN':'0.25',
                'DRAWDOWN_REST_S':'86400','TOTAL_LOSS':'0.4','LEVERAGE':'50','LIQ_BUFFER_MULT':'3',
                'FAST_DAILY_LOSS':'0.1','OPEN_POSITIONS':'10','MARGIN_MODE':'ISOLATED'},
             'liquidity':{'min_quote_volume_24h':'5000000','max_notional_share_of_volume_24h':'0.001',
                 'new_listing_cooldown_hours':72,'max_spread_bps':{'CRYPTO_PERPETUAL':'10','COIN_M_PERPETUAL':'12.5'}},
             'max_slippage_bps':{'CRYPTO_PERPETUAL':'20'},'allowed_families':['CRYPTO_PERPETUAL','COIN_M_PERPETUAL'],
             'gap_budget_on':True,'f_v':dict.fromkeys(['BINANCE','BYBIT','OKX'],'0.0006'),
             'slippage_allowance':'0.002','m_min':'0.005','band_tol_bps':'5','version':3,'sha256':'a'*64,
             'as_of_ns':1760000000000000000}
    bracket={'symbol':'BTCUSDT','venue':'USD_M','source':'SYNTHETIC_PAPER','basis':'NOTIONAL',
             'as_of_utc_ns':None,
             'tiers':[dict(zip(['floor','cap','maint_margin_ratio','cum','max_leverage'],r,strict=True)) for r in (
                  ['0','50000','0.01','0',20],['50000','250000','0.02','500',10],['250000','1000000','0.05','8000',5])]}
    paper_account_venue={'venue':'BINANCE','pools':[{'pool_id':'USDT','wallet_balance':'10000',
                          'margin_balance':'10000','usd_price':'1','coin_collateral':False}],
                         'positions':[],'pending_entries':[],'day_start_equity_usd':'10000','hwm_nav':'1',
                         'nav_units':'10000','reference_capital_usd':'10000','fast_realized_pnl_usd':'0',
                         'daily_latch':False,'fast_latch':False,'drawdown_rest_until_ns':None}
    if current:
        paper_account_venue.update(realized_day_pnl_usd='0',total_hwm_nav='1')
    paper_account={'book':'PAPER','venues':[paper_account_venue],'as_of_ns':NOW,'facts_seq':1,
                   'registered_authorities':{},'total_latch':False,'fast_latch_total':False}
    e=Fraction(paper_account_venue['pools'][0]['wallet_balance'])
    positions=paper_account_venue['positions']
    pending=paper_account_venue['pending_entries']
    assert positions==pending==[]
    day=Fraction(paper_account_venue['day_start_equity_usd'])
    hwm=Fraction(paper_account_venue['hwm_nav'])*Fraction(paper_account_venue['nav_units'])
    reference=Fraction(paper_account_venue['reference_capital_usd'])
    if current:
        reference=Fraction(paper_account_venue['total_hwm_nav'])*Fraction(paper_account_venue['nav_units'])
    b3={'daily_loss':'0.1','drawdown':'0.15'}
    fast='0.02'
    daily_room=day*Fraction(b3['daily_loss'])-(max(0,-Fraction(paper_account_venue['realized_day_pnl_usd'])) if current else max(0,day-e))
    drawdown_room=e-(1-Fraction(b3['drawdown']))*hwm
    total_room=e-(1-Fraction(ceiling['values']['TOTAL_LOSS']))*reference
    fast_room=day*Fraction(fast)
    guard_venue={'entry_blocked':False,'block_reasons':[],'unrestored':False,'stale':False,
                'equity_guard_usd':value_str(e),'day_start_equity_usd':value_str(day),'hwm_nav':'1',
                'nav_units':'10000','open_at_risk_usd':'0','pending_entries':0,
                'headroom_daily_usd':value_str(daily_room),'headroom_drawdown_usd':value_str(drawdown_room),
                'daily_latch':False,'drawdown_rest_until_ns':None,'fast_latch':False,
                'headroom_fast_usd':value_str(fast_room),'withdrawal_permission':'NOT_CONNECTED',
                'permission_read_at_ns':None,'venue_switch':{'state':'STARTED','reason':'virtual account'},
                'steps':{'risk_per_trade':'0.005',**b3,'last_up_ns':None},'steps_pending':{'daily':None,'drawdown':None},
                'b3_steps':b3,'positions':[],'funding_reserve_usd':'0','leverage_in_force':{},
                'canary':{'active':False,'evidence_venue':None,'risk_cap_fraction':None,'max_positions_per_venue':0},
                'state_age_ms':0}
    if current:
        guard_venue.update(total_hwm_nav='1',total_latch=False,headroom_total_usd=value_str(total_room),
                           open_count=0,gap_exposure_usd='0',headroom_gap_usd=value_str(total_room),
                           realized_day_net_usd='0',fast_step=fast)
    guard={'venues':{'BINANCE':guard_venue},'live_on':False,'halt':False,'total_latch':False,
          'headroom_total_usd':value_str(total_room),'fast_latch_total':False,'headroom_fast_total_usd':value_str(fast_room),
          'sbox_unstable':False,'open_count':0,'open_count_max':int(ceiling['values']['OPEN_POSITIONS']),
          'steps':{'fast':fast,'last_up_ns':None},'human_resumes':[],'registered_authorities':{},
          'gap_exposure_usd':'0','headroom_gap_usd':value_str(total_room),'gap_budget_on':True,
          'release_suspect':None,'ceiling_set_sha256':ceiling['sha256'],'consent_id':None,'facts_seq':1,'as_of_ns':NOW}
    gate_policy={'instrument_max_age_ns':120000000000,'depth_snapshot_max_age_ns':5000000000,
          'operating_max_age_ns':10000000000,'fee_max_age_ns':120000000000,'bracket_max_age_ns':120000000000,
          'schedule_max_age_ns':120000000000,'integrity_enabled':False,'integrity_max_age_ns':None}
    policy={'method':methods,'book_terms':{'max_account_age_ns':10000000000,'max_price_age_ns':10000000000,
              'stress_moves':[['BTC','LONG','0.3'],['BTC','SHORT','0.3']],'clusters':[['BTC']]},
            'intent_ttl_ns':60000000000,'verdict_max_age_ns':5000000000,'max_guard_age_ns':3000000000,
            'authority_margin_ns':2000000000,'stop_slippage_bps':'0','entry_slippage_bps':'20','funding_intervals':3,
            'funding':[{'symbol':'BTCUSDT','venue':'USD_M','predicted_rate':'0','last_rate':'0','as_of_utc_ns':NOW}],
            'live_stage':'FULL','reference_equity':None,'gate_codes':[],'downward_multipliers':[],
            'ceiling_snapshot_hash':digest(ceiling),'guard_snapshot_hash':digest(guard),
            'guard_leverage':{'symbol':'BTCUSDT','venue':'USD_M','m_eff':'0.01','max_leverage':50,
               'bracket_sha256':digest(bracket),'as_of_utc_ns':NOW},
            'fence_margin':'0.02','fast':False,'dry_run':False,'reservation_id':None,'venue_terms':None,
            'engine_version':'p4-r10','swing_price':None,'open_move':None,'gate_policy':gate_policy,
            'guard_origin':{'book':'PAPER','source':'VIRTUAL_ACCOUNT','virtual_account_hash':digest(paper_account),
               'canary_source':'UNAVAILABLE','canary_other_venues':None}}
    return {'policy':policy,'ceiling':ceiling,'guard':guard,'paper_account':paper_account,'bracket':bracket}

def build_inputs(bracket):
    instrument={'symbol':'BTCUSDT','venue':'USD_M','quantity_unit':'BASE','family':'CRYPTO_PERPETUAL',
        'base_asset':'BTC','quote_asset':'USDT','margin_asset':'USDT','contract_size':None,'contract_value':None,
        'tick':'0.1','step':'0.001','min_qty':'0.001','max_qty':'1000','market_step':'0.001',
        'market_min_qty':'0.001','market_max_qty':'120','min_notional':'50','percent_price_up':'1.05',
        'percent_price_down':'0.95','market_take_bound':'0.05','trigger_protect':'0.05','liquidation_fee':'0.0125',
        'underlying_type':'COIN','underlying_sub_types':['PoW','Crypto'],'delivery_ms':4133404800000,
        'onboard_ms':1567965300000,'position_control_side':'NONE','status_raw':'TRADING',
        'as_of_utc_ns':NOW-61_000_000_000}
    pool={'venue':'USD_M','asset':'USDT','wallet_balance':'10000','margin_balance':'10000','available_balance':'10000'}
    account={'as_of_utc_ns':NOW,'venue_id':'BINANCE','durable':False,'reconciled':True,'pools':[pool],
        'positions':[],'working_entries':[],'modes':{'one_way':True,'single_asset_ok':True,'trading_locked':False}}
    operating={'as_of_utc_ns':NOW,'ai_available':True,'db_ok':True,'audit_ok':True,'malformed_ai_response':False}
    venue_operating={'as_of_utc_ns':NOW,'venue_id':'BINANCE','network_down':False,
        'exchange_degraded':False,'exchange_inconsistent':False,'reconciliation':'CLEAN',
        'unknown_position_symbols':[],'clock_usable':True,'withdrawal_permission_detected':False,
        'live_lock_passed':False}
    mapping={'venue':'USD_M','symbol':'BTCUSDT','match':'MATCHED','coin':'BTC','multiplier':'1',
        'reference_symbol':'BTCUSDT','as_of_ms':NOW//1_000_000}
    top={'best_bid':'82784.3','best_ask':'82784.4','as_of_utc_ns':NOW}
    bid, ask, band=map(Decimal,('82784.3','82784.4','.005'))
    midpoint=(bid+ask)/2
    bids=((bid,Decimal('6.401')),(bid-1000,Decimal(3)))
    asks=((ask,Decimal('5.654')),(ask+1000,Decimal(3)))
    included_bids=[row for row in bids if row[0]>=midpoint*(1-band)]
    included_asks=[row for row in asks if row[0]<=midpoint*(1+band)]
    assert len(included_bids)==len(included_asks)==1
    depth={'symbol':'BTCUSDT',**top,'band_fraction':decimal_text(band),
        'bid_quantity':decimal_text(sum(q for _,q in included_bids)),
        'ask_quantity':decimal_text(sum(q for _,q in included_asks)),
        'bid_notional':decimal_text(sum(p*q for p,q in included_bids)),
        'ask_notional':decimal_text(sum(p*q for p,q in included_asks)),
        'bid_complete':True,'ask_complete':True}
    market={'symbol':'BTCUSDT','venue':'USD_M',
        'mark':{'mark_price':'82786.24767391','index_price':'82830.84630435','funding_rate':'-0.000005',
            'next_funding_ms':1791648000000,'as_of_utc_ns':NOW},
        'last_price':top['best_ask'],'last_price_as_of_utc_ns':NOW,
        'quality':{'symbol':'BTCUSDT','venue':'USD_M','state':'FRESH','excluded':False,'provisional':False,
            'gate_open':True,'book_judged':True,'ntc_codes':[],'as_of_utc_ns':NOW},
        'liquidity':{'symbol':'BTCUSDT','source':'MARKET_VIEW',
            'volume':{'quote_volume_24h':'9000000000','as_of_utc_ns':NOW},
            'top':top,'depth':depth,'impact':None},
        'series':{'symbol':'BTCUSDT','timeframe':'1h','bar_count':720,
            'first_open_ms':1791615600000-719*3600000,'last_open_ms':1791615600000,
            'gap_count':0,'incomplete':False,'as_of_utc_ns':NOW},
        'sessions':None,'sessions_as_of_utc_ns':None,'integrity':None}
    fees={'symbol':'BTCUSDT','venue':'USD_M','maker_rate':'0.0002','taker_rate':'0.0005','as_of_utc_ns':NOW}
    return {'book':'PAPER','now_utc_ns':NOW,'accounts':[account],'operating':operating,
        'venue_operating':[venue_operating],'venue_authorizations':[],
        'global_quality':{'state':'OK','ntc_codes':[],'as_of_utc_ns':NOW},
        'instruments':[instrument],'brackets':[bracket],'fees':[fees],'markets':[market],
        'reservations':[],'outcomes':[],'live_authorization':None,'venue_activations':[],'coin_mappings':[mapping]}

from math import ceil, floor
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

def make_intent():
    return {**entry,'origin':'MANUAL','authority_ref':None,'authority_kind':None,
            'authority_valid_until_utc_ns':None,'authority_scope':None,
            'sizing':{'basis':'RISK_FRACTION','value':'0.00015'}}
def intent_id(value):
    key_names='strategy_version_id book venue symbol action trade_ref target_ref trigger_ref leg'.split()
    key={'v':2,**{k:value[k] for k in key_names}}
    alphabet='0123456789ABCDEFGHJKMNPQRSTVWXYZ'
    bits=int.from_bytes(sha256(canonical(key)).digest(),'big')
    return 'ti_'+''.join(alphabet[(bits>>(256-5*(i+1)))&31] for i in range(26))
def text_fraction(value):
    ratio=Fraction(value)
    if ratio.denominator==1:
        return str(ratio.numerator)
    n=Decimal(ratio.numerator)/Decimal(ratio.denominator)
    assert Fraction(n)==ratio,(value,n)
    return decimal_text(n)
def book_use(code,limit,used):
    assert 0<=used<=limit
    return {'code':code,'binding_scope':'VENUE','limit':text_fraction(limit),
            'used':text_fraction(used),'headroom_after':text_fraction(limit-used)}
def divide_grid(value,quantum,action):
    count=action(Fraction(value)/quantum)
    return count*quantum
def build_record(edition, snapshots, inputs, derived, limit_document):
    assert edition in (1,2,3)
    i=make_intent()
    ident=intent_id(i)
    assert i['book']==inputs['book']=='PAPER' and i['venue']==inputs['instruments'][0]['venue']=='USD_M'
    assert len(inputs['accounts'])==len(inputs['markets'])==1
    assert not inputs['reservations'] and not inputs['outcomes'] and not inputs['accounts'][0]['positions']
    pool=inputs['accounts'][0]['pools'][0]
    equity=min(Fraction(pool['wallet_balance']),Fraction(pool['margin_balance']))
    assumed_policy=snapshots['policy']
    guard=snapshots['guard']['venues']['BINANCE']
    assert not guard['entry_blocked'] and not guard['daily_latch'] and not guard['canary']['active']
    assert assumed_policy['guard_origin']['canary_source']=='UNAVAILABLE' and not assumed_policy['fast']
    assert not assumed_policy['gate_policy']['integrity_enabled']
    assert 'paper_fee_model' not in assumed_policy and 'settlement_limits' not in assumed_policy
    assert inputs['global_quality']['state']=='OK' and inputs['markets'][0]['quality']['state']=='FRESH'
    assert inputs['accounts'][0]['reconciled'] and not inputs['accounts'][0]['durable']
    limits={k.removeprefix('risk.limits.'):v for k,v in limit_document['limits'].items()}
    entry_price=Fraction(i['entry_price'])
    stop=Fraction(i['protection']['stop']['trigger_price'])
    taker=Fraction(inputs['fees'][0]['taker_rate'])
    assert assumed_policy['stop_slippage_bps']=='0' and assumed_policy['funding'][0]['predicted_rate']=='0'
    unit_loss=(entry_price-stop)+(entry_price+stop)*taker
    requested_risk=Fraction(i['sizing']['value'])
    effective=min(requested_risk,Fraction(limits['initial_risk_fraction']),
                  Fraction(guard['steps']['risk_per_trade']),Fraction(limits['max_risk_per_trade_fraction']))
    q_grid=Fraction(inputs['instruments'][0]['step'])
    requested_quantity=divide_grid(effective*equity/unit_loss,q_grid,floor)
    q=requested_quantity
    notional=q*entry_price
    assert notional>=Fraction(inputs['instruments'][0]['min_notional'])
    assert Fraction(pool['available_balance'])>notional*(1+taker)
    assert q==q_grid
    # Flat full-margin first tier has no reachable positive liquidation price at L1.
    # This admissible L1 already accepts the whole grid-quantised request.
    L=1
    assert Fraction(inputs['brackets'][0]['tiers'][0]['maint_margin_ratio'])<1
    assert entry_price==notional/(q*L)
    sigma=Fraction(derived['instruments'][0]['sigma_now'])
    required_liq=max((1+Fraction(limits['min_liq_buffer_ratio']))*(entry_price-stop)/entry_price,
                     Fraction(limits['min_liq_sigma_multiple'])*sigma,Fraction(limits['min_liq_distance_fraction']))
    quantized_loss=divide_grid(q*unit_loss,Fraction(1,10**8),ceil)
    pos_stress=notional*(min(Fraction(derived['stress_moves'][0][2]),Fraction(1,L))+taker)
    initial_margin=notional/L
    pool_use=initial_margin+notional*taker
    count=1 if edition>=2 else q
    def use(code,key,used):
        return book_use('RISK.'+code,Fraction(limits[key])*equity,used)
    util=[
       use('LIMIT_POSITION_NOTIONAL','max_position_notional_fraction',notional),
       use('LIMIT_UNDERLYING','max_underlying_notional_fraction',notional),
       use('LIMIT_FAMILY','family.crypto_perpetual.max_risk_fraction',quantized_loss),
       use('LIMIT_ACCOUNT_EXPOSURE','max_gross_exposure_fraction',notional),
       use('LIMIT_ACCOUNT_EXPOSURE','max_net_exposure_fraction',notional),
       use('LIMIT_OPEN_RISK','max_open_risk_fraction',quantized_loss),
       use('LIMIT_CORRELATION','max_cluster_risk_fraction',quantized_loss),
       use('LIMIT_SECTOR','max_sector_risk_fraction',quantized_loss),
       use('LIMIT_STRESS_LOSS','max_position_stress_fraction',pos_stress),
       use('LIMIT_STRESS_LOSS','max_stress_loss_fraction',pos_stress),
       use('LIMIT_MARGIN_BUDGET','max_margin_fraction',initial_margin),
       book_use('RISK.INSUFFICIENT_MARGIN',Fraction(pool['available_balance']),pool_use),
       book_use('RISK.LIMIT_OPEN_POSITIONS',Fraction(limits['max_open_positions']),count),
    ]
    ratio_grid=Fraction(1,10**12)
    verdict={
      'intent_id':ident,'venue':i['venue'],'book':i['book'],'effect':'RISK_INCREASING',
      'decision':'APPROVED','reason_codes':[],'binding_constraint':None,'binding_scope':'VENUE',
      'gates':{'codes':[],'notes':['guard facts: PAPER','guard facts: PAPER (sbox unavailable)',
                                  'market integrity: INACTIVE (explicit HUMAN policy)']},
      'approved_notional_fraction':text_fraction(notional/equity),
      'approved_notional_usd':text_fraction(notional),'approved_quantity':text_fraction(q),
      'effective_leverage':L,'margin_asset':pool['asset'],'margin_type':'ISOLATED',
      'liq_distance_fraction':None,'liq_price_estimate':None,'liq_required_fraction':text_fraction(required_liq),
      'max_loss_fraction':text_fraction(divide_grid(quantized_loss/equity,ratio_grid,ceil)),
      'worst_case_loss_r':text_fraction(divide_grid(quantized_loss/(equity*effective),ratio_grid,ceil)),
      'cvar_contribution_fraction':None,'risk_reward_net':None,'reservation_id':assumed_policy['reservation_id'],
      'utilization':util,'limit_set_hash':digest(limit_document),'limit_set_status':'REGISTRY_DEFAULT',
      'policy_hash':digest(assumed_policy),'derived_hash':digest(derived),'inputs_hash':digest(inputs),
      'engine_version':assumed_policy['engine_version'],'dry_run':assumed_policy['dry_run'],
      'valid_until_utc_ns':min(i['created_utc_ns']+assumed_policy['intent_ttl_ns'],
                              inputs['now_utc_ns']+assumed_policy['verdict_max_age_ns']),
    }
    body={'at_utc_ns':NOW+123,'book':i['book'],'intent':i,'intent_id':ident,
          'prev_hash':'0'*64,'record_kind':'RISK_CHECK','verdict':verdict}
    raw=canonical({**body,'record_hash':digest(body)})
    return raw


import argparse
from decimal import localcontext

V1_INTRO = "d5e604200d661ddb1e243bf1ebc7f2e0d1460bb1"
V2_INTRO = "0395ba44bc714afe686541a25afe57e249d49c7e"
CURRENT = "369d01161cd2a7743e6251191512f7e0f754c3f8"
INPUTS = {
    "independent-values-old.json": "94eed86861a630b209b4cf04dbe0d287f2dac57e1f99d337b63af45df8d44b1f",
    "independent-values-user20261127.json": "ca40844597d253ae2b9f4b425e477c4862ce28c872c2687b316af5c383424389",
}
GOLDENS = {
    1: ("34ed528f803e08d1fd8a6e9f12e24bdcb2d567d35dcfda3dd8c65a80b0aa89cc",
        "ef77487eaaf090086a6c84c8b73aa83dbd24f47130cbd475152637b07f1ba011", 4015),
    2: ("46e57203392f854ee0a9fecec241f3a376ab040d15500190f4803d39581634ec",
        "0a0fc932e75c7e5adedd2993f593bcae22397a0efa8b5ab4c908a961da264e9d", 4007),
}


def declared_default(node, families):
    """Read closed literal forms from the original key declarations without executing them."""
    if isinstance(node, ast.Call):
        assert isinstance(node.func, ast.Name)
        assert node.func.id in {"Decimal", "with_default"} and len(node.args) == 1
        return declared_default(node.args[0], families)
    if isinstance(node, ast.Attribute):
        assert isinstance(node.value, ast.Name)
        assert node.value.id in {"MarginType", "DrawdownAction"}
        return node.attr
    if isinstance(node, ast.Name):
        assert node.id == "RISK_FAMILIES"
        return families
    if isinstance(node, ast.Tuple):
        return [declared_default(member, families) for member in node.elts]
    value = ast.literal_eval(node)
    assert type(value) in {str, int, bool}
    return value


def read_registry_limits(source, family_source, prior_document):
    family_type = next(node for node in ast.parse(family_source).body
                       if isinstance(node, ast.ClassDef) and node.name == "ContractFamily")
    families = [ast.literal_eval(node.value) for node in family_type.body
                if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name)
                and node.targets[0].id != "UNKNOWN"]
    table = ast.parse(source)
    declarations = {}
    for node in ast.walk(table):
        if not isinstance(node, ast.Call):
            continue
        options = {keyword.arg: keyword.value for keyword in node.keywords}
        name = node.args[0] if node.args else options.get("name")
        if isinstance(name, ast.Constant) and type(name.value) is str and name.value.startswith("risk.limits."):
            assert name.value not in declarations
            declarations[name.value] = declared_default(options["default"], families)
    for field, variable in (
        ("max_risk_fraction", "_FAMILY_RISK"),
        ("max_leverage", "_FAMILY_LEVERAGE"),
        ("max_spread_bps", "_FAMILY_SPREAD_BPS"),
    ):
        assignment = next(node for node in table.body if isinstance(node, ast.AnnAssign)
                          and isinstance(node.target, ast.Name) and node.target.id == variable)
        assert isinstance(assignment.value, ast.Call)
        mapping = assignment.value.args[0]
        assert isinstance(mapping, ast.Dict)
        assert [key.attr for key in mapping.keys] == families
        for key, value in zip(mapping.keys, mapping.values, strict=True):
            default = value.elts[0] if isinstance(value, ast.Tuple) else value
            declarations[f"risk.limits.family.{key.attr.lower()}.{field}"] = declared_default(default, families)
    reviewed = prior_document["limits"]
    matched = {}
    for key, expected in reviewed.items():
        default = declarations[key]
        if type(expected) is str and expected not in {"FLATTEN", "BLOCK_ONLY"}:
            default = decimal_text(default)
        assert default == expected and type(default) is type(expected), (key, default, expected)
        matched[key] = default
    unmatched = sorted(set(declarations) - set(reviewed))
    assert all(key.startswith("risk.limits.aggregate.") or key.startswith("risk.limits.settlement.")
               for key in unmatched), unmatched
    return {"v": 1, "limits": matched}


def read_exact_limit_documents(directory):
    documents = []
    for file_name, expected in INPUTS.items():
        raw = (directory / file_name).read_bytes()
        assert sha256(raw).hexdigest() == expected, file_name
        documents.append(json.loads(raw))
    return documents


def layer(value):
    body = canonical(value)
    return {"canonical_bytes": len(body), "sha256": sha256(body).hexdigest()}


def report_record(raw):
    body = json.loads(raw)
    return {"canonical_bytes": len(raw), "sha256": sha256(raw).hexdigest(),
            "body_sha256": body["record_hash"], "verdict_policy_sha256": body["verdict"]["policy_hash"],
            "verdict_limits_sha256": body["verdict"]["limit_set_hash"]}


def changed_leaves(before, after, where=""):
    if type(before) is dict and type(after) is dict:
        assert set(before) == set(after), where
        return {path: pair for name in sorted(before)
                for path, pair in changed_leaves(before[name], after[name], f"{where}/{name}").items()}
    if type(before) is list and type(after) is list:
        assert len(before) == len(after), where
        return {path: pair for index, (old, new) in enumerate(zip(before, after, strict=True))
                for path, pair in changed_leaves(old, new, f"{where}/{index}").items()}
    return {where: [before, after]} if type(before) is not type(after) or before != after else {}


def calculate(prior_dir):
    old_document, current_document = read_exact_limit_documents(prior_dir)
    processed = {}
    for name, head, approved_limits in (("legacy", V2_INTRO, old_document),
                                         ("current", CURRENT, current_document)):
        registry = exact("src/trader/config/keys.py", head)
        contract = exact("src/trader_domain/risk_limits.py", head)
        methods = method_values(registry, contract)
        family = exact("src/trader_domain/contract_family.py", head)
        limits = read_registry_limits(registry, family, approved_limits)
        scenarios, derived = derived_body(methods)
        snapshots = build_policy(methods, name == "current")
        inputs = build_inputs(snapshots["bracket"])
        processed[name] = (snapshots, inputs, derived, limits)
        assert len(methods) == 45
        assert digest(derived) == "36709db7a9d468e2cc233a6239497344c68ec5bd6d19bb3bbfe6ec0dadb9ce22"
        assert digest(inputs) == "2caa842c1222a61c3f0fd1fa8d00e54a84876b30a518616be6edddb157617754"
        snapshot_layers = {key: layer(value) for key, value in snapshots.items()}
        processed[f"{name}_layers"] = {**snapshot_layers, "risk_inputs": layer(inputs),
                                          "derived": layer(derived), "scenarios": layer(scenarios),
                                          "limits": layer(limits), "intent": layer(make_intent())}
    records = {1: build_record(1, *processed["legacy"]), 2: build_record(2, *processed["legacy"]),
               3: build_record(3, *processed["current"])}
    # Comparison only. All three complete records already exist before any literal is read.
    historical = {}
    for mode, (file_sha, body_sha, size) in GOLDENS.items():
        path = f"tests/fixtures/risk/r10-approved-check-v{mode}.json"
        raw = exact(path, V2_INTRO)
        assert sha256(raw).hexdigest() == file_sha and len(raw) == size
        assert json.loads(raw)["record_hash"] == body_sha
        assert raw == records[mode], (mode, "independent reconstruction differs")
        if mode == 1:
            assert exact(path, V1_INTRO) == raw
        assert exact(path, CURRENT) == raw
        historical[f"v{mode}"] = {**report_record(records[mode]), "literal_byte_match": True}
    before, after = json.loads(records[2]), json.loads(records[3])
    changes = changed_leaves(before, after)
    assert set(changes) == {"/record_hash", "/verdict/limit_set_hash", "/verdict/policy_hash",
                            "/verdict/utilization/12/limit", "/verdict/utilization/12/headroom_after"}
    assert changes["/verdict/utilization/12/limit"] == ["6", "10"]
    assert changes["/verdict/utilization/12/headroom_after"] == ["5", "9"]
    current = report_record(records[3])
    verdict = after["verdict"]
    return {
        "historical": historical, "current_source_static": current,
        "legacy_layers": processed["legacy_layers"], "current_layers": processed["current_layers"],
        "changed_record_leaves": changes,
        "approved_economics": {name: verdict[name] for name in
            ("approved_quantity", "approved_notional_usd", "effective_leverage",
             "max_loss_fraction", "worst_case_loss_r", "decision", "binding_scope",
             "valid_until_utc_ns")},
        "open_positions_utilization": verdict["utilization"][12],
        "independent_dependency": "Python standard library and Git reads only",
    }


def main():
    options = argparse.ArgumentParser(description=__doc__)
    options.add_argument("--source", type=pathlib.Path, required=True, help="Git object store")
    options.add_argument("--prior-inputs", type=pathlib.Path, required=True,
                         help="directory containing the two frozen earlier CTL value documents")
    arguments = options.parse_args()
    global REPO
    REPO = arguments.source.resolve(strict=True)
    with localcontext() as context:
        context.prec = 100
        result = calculate(arguments.prior_inputs.resolve(strict=True))
    print(json.dumps(result, sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
