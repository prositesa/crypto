import ast,hashlib,json
from pathlib import Path
W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-reconciliation-runtime')
CANON=Path('C:/Users/NSDAA/CRYPTO')
Q=Path(__file__).parent
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def save(name,data):
 p=Q/name;p.write_text(json.dumps(data,indent=2,ensure_ascii=False)+'\n',encoding='utf-8',newline='\n');return sha(p)
plan=CANON/'.cache/p5-design/PLAN.md'
clauses={
 'protected_default':(935,938),
 'early_tool_intake':(139,141),
 'controlled_p4_to_execution_and_scripted_agent':(1716,1739),
 'final_verifier':(1816,1830),
 'handoff_ownership':(1835,1841),
 'deployment_acceptance':(2022,2028),
 'early_brain_seams':(2078,2078),
}
lines=plan.read_text(encoding='utf-8').splitlines()
cl=[{'clause':name,'path':str(plan),'first_line':a,'last_line':b,'text':'\n'.join(lines[a-1:b])} for name,(a,b) in clauses.items()]
assert 'AAL itself is Phase 9' in lines[1840]
scope={'grade':'READONLY_EFFECTIVE_PHASE_SCOPE_NOT_ACCEPTANCE','plan_sha256':sha(plan),'effective_owner':{'production_AAL':'Phase9; HO9-05','P5':'Protected default, HO9/E18 intake/decision linkage, controlled genuine P4→Exec→native FULL/order/fill/record proof; authoritative gates/container/deployment remain required'},'finding':'No P5 acceptance clause requiring production AAL-backed approved ENTRY found. Do not relabel Phase9 production AAL as a P5 blocker. No favorable production AI flag/health/approval fabricated; no existing source guard or phase acceptance changed.','clauses':cl,'all_later_debts_and_actual_P5_integration_remain_open':True}
scope_sha=save('P5_AAL_EFFECTIVE_SCOPE_READONLY.json',scope)

declared={
 'src/trader_domain/risk_inputs.py':{
  'RiskInputs':['now_utc_ns'],
  'AccountState':['as_of_utc_ns'],
  'OperatingFacts':['as_of_utc_ns'],
  'VenueOperatingFacts':['as_of_utc_ns'],
  'VenueActivationFacts':['as_of_utc_ns'],
  'LiveAuthorization':['confirmed_utc_ns'],
  'VenueAuthorization':['recon_clean_utc_ns','issued_utc_ns'],
  'InstrumentRiskSpec':['as_of_utc_ns'],
  'FeeRates':['as_of_utc_ns'],
  'GlobalQuality':['as_of_utc_ns'],
  'SymbolQuality':['as_of_utc_ns'],
  'MarkSample':['as_of_utc_ns','next_funding_ms'],
  'MarketFacts':['last_price_as_of_utc_ns','sessions_as_of_utc_ns'],
  'TopSample':['as_of_utc_ns'],
  'DepthSample':['as_of_utc_ns'],
  'VolumeSample':['as_of_utc_ns'],
  'SeriesCompleteness':['as_of_utc_ns','first_open_ms','last_open_ms'],
  'FundingSample':['as_of_utc_ns'],
  'GuardLeverageBound':['as_of_utc_ns'],
 },
 'src/trader_domain/risk_intent.py':{'TradeIntent':['created_utc_ns','authority_valid_until_utc_ns']},
 'src/trader_domain/guard_wire.py':{
  'CeilingView':['as_of_ns'],
  'GuardFacts':['as_of_ns'],
  'VenueGuardFacts':['permission_read_at_ns','drawdown_rest_until_ns'],
  'VenueSteps':['last_up_ns'],
  'GlobalSteps':['last_up_ns'],
 },
}
pins=[]
for rel,classes in declared.items():
 p=W/rel;tree=ast.parse(p.read_text(encoding='utf-8'));found={n.name:n for n in tree.body if isinstance(n,ast.ClassDef)}
 for name,keys in classes.items():
  assert name in found,(rel,name)
  node=found[name];fields={n.target.id:n for n in node.body if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name)}
  for key in keys:
   assert key in fields,(name,key)
   n=fields[key]
   pins.append({'file':rel,'file_sha256':sha(p),'class':name,'field':key,'line':n.lineno,'annotation':ast.unparse(n.annotation),'unit':'milliseconds' if key.endswith('_ms') else 'nanoseconds','source':'Actual typed declaration; newly constructed fixture DATA only'})
packet={'grade':'TYPED_PRE_CODE_CENSUS_NO_RUNTIME_IMPORT_NO_PERMISSION',
 'lease_sha256':sha(Q/'ROOT_SYSTEMCLOCK_N1_TEST_SOURCE_LEASE.json'),
 'fields':pins,
 'construction_phases':[
 {'phase':'initial_store','clock':'Original zeroarg SystemClock, same instance to actual ExecutionStoreRuntime from first Writer open','state':'Original RiskState.start initial declared flat risk state at actual UTC; original native_machine_risk initial restore transition once only, not replay after reopen','time_source':'NEW concrete SystemClockTimeData returns same actual Clock.now_utc_ns()//NS_PER_MS for each original OwnedClock probe; no immutable legacy FixtureTime and no supplied arbitrary callback'},
 {'phase':'after_native_listing_registry_setup_before_admission','facts':'New explicit declared TradeIntent/Inputs/Guard/market/account objects timestamped from actual current Clock. Never mutate a previously admitted context or persisted record. Same numeric inputs, risk limits, economic values and age budgets; initial stored state/root retained','constructors':'Original make_* factory keyword inputs where available; otherwise original strict model constructors with shallow native fields or original dataclass replace. Explicit typed targets above only; no generic recursive timestamp walker or recursive native dataclass model_dump','hashes':'Build original on_book LIVE fixture after fresh declarations so its original bracket hash/limit/Guard link calculation remains unchanged; original native risk listing replaces declared instrument as in passed seed'},
 {'phase':'genuine_entry','deadline':'Actual mono sampled immediately before submit plus original DEADLINE-START_MONO1s; Source full30s unchanged; no larger fixture horizon','authority':'Controlled original P4/RiskEngine/Intake/NativeMarketPlans/Engine/TX1/TX2 actual object/Task proof; declared safe-box facts are explicit DATA, no production AAL/AI flag/default health invented'},
 {'phase':'reopen_source','custody':'Same SystemClock object, original SQLite, actual current kernel boot; original restore/prefix checks/Source/retained jobs/Guard/private parser/financial/FULL. Original historical fills/receptions/monotonic/UTC/before+after rows remain untouched'},
 ],
 'nullable_or_empty_inputs':'Assert original flat input collections positions/working/reservations/outcomes/sessions/integrity/human-resumes/registered-authorities and optional rest/last_up/authority deadline retain actual empty/None where original template has none; no unknown fact filled as favorable. Any unexpected nonempty optional input refuses fixture construction rather than silently omits its time.',
 'alignment':'New SeriesCompleteness first/last bars use actual closed H1 boundaries preserving original720 count/period. Funding next timestamp is declared from same real phase in original unit; preserve original funding rates/intervals/limits.',
 'native_still_unrun':'SystemClock N1 first; four source-backed field guards only after actual N1. N16/N128 not released.',
 'remaining_before_source':'Confirm actual leverage bracket-table annotation location/typed as_of and complete quiet Guard Canary optional-time census; record final closed field list before claim/code. Current packet is partial and cannot be called source-ready.',
}
census_sha=save('HISTORICAL_SYSTEMCLOCK_TYPED_DATA_CENSUS_PARTIAL.json',packet)
print(json.dumps({'scope_sha256':scope_sha,'census_sha256':census_sha,'typed_fields':len(pins),'remaining':packet['remaining_before_source']},indent=2))
