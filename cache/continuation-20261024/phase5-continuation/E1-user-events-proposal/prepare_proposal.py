"""Cache-only typed event ABI proposal from retained sources; no project imports."""
import hashlib
import json
from pathlib import Path

ROOT=Path('C:/Users/NSDAA/CRYPTO')
HERE=ROOT/'.cache/continuation-20261024/phase5-continuation/E1-user-events-proposal'
CACHE=ROOT/'.cache/continuation-20261024'
WT=ROOT/'.claude/worktrees/codex-p5-e1-vocabulary'

def sha(data):
    return hashlib.sha256(data).hexdigest()

def reference(path, needles=()):
    data=path.read_bytes()
    lines=data.decode('utf-8').splitlines()
    return {'path':str(path),'sha256':sha(data),'anchors':{
        needle:[index+1 for index,line in enumerate(lines) if needle in line]
        for needle in needles}}

authority={
 'PLAN':reference(ROOT/'.cache/p5-design/PLAN.md',[
     'E1  L0 vocabulary','VenueEvents.events()', 'E3  L0 reconciliation model',
     'normalize_event() -> UserEvent', 'Dedupe key: client_id', 'M5-55',
     '| L-F |','| L-G |','| L-H |','E9  Private user-data streams',
     'Secrets: no secret', 'TRADE_LITE is a wake-up hint only']),
 'research':reference(ROOT/'docs/research/binance.md',[
     '| BX-LIF-09 |','| BX-ALG-09 |','| BX-STR-03 |','| BX-STR-04 |',
     '| BX-STR-05 |','| BX-STR-06 |','| BX-STR-07 |']),
 'UM_DOC':reference(ROOT/'.cache/p5-design/binance-orders/src-um-user-data-streams.md',[
     '## Event: Margin Call','## Event: Balance and Position Update',
     'where `s` represents','where `j` represents','## Event: Trade Lite',
     '## Event: User Data Stream Expired','SchemaEmbed']),
 'CM_DOC':reference(ROOT/'.cache/p5-design/binance-orders/src-cm-user-data-streams.md',[
     '## Event: Margin Call','All symbols will be pushed','where `s` represents',
     '## Event: User Data Stream Expired','SchemaEmbed']),
 'UM_order':reference(ROOT/'.cache/p5-design/verify/raw/legacy/um-event-order-update.txt',[
     'SOURCE:', '"E":', '"T":', '"M":','"x":','"X":','"z":','"t":','"er":']),
 'CM_order':reference(ROOT/'.cache/p5-design/verify/raw/legacy/cm-event-order-update.txt',[
     'SOURCE:', '"E":', '"T":', '"M":','"ma":','"n":','"er":']),
 'UM_algo':reference(ROOT/'.cache/p5-design/verify/raw/legacy/um-event-algo-order-update.txt',[
     'SOURCE:', '"caid":','"aid":','"X":','"ai":','"ap":','"aq":','"ia":']),
 'commissionUM':reference(ROOT/'.cache/p5-design/verify/F20a-stream-commission-n-fapi.md',[
     'STILL UNVERIFIED','provisional','An absent']),
 'commissionCM':reference(ROOT/'.cache/p5-design/verify/F20b-stream-commission-n-dapi.md',[
     'VERIFIED (for dapi)','provisional']),
 'exchange_models':reference(WT/'src/trader_domain/exchange_models.py',[
     'Amount =','TimeMs =','class OrderStatus','class AlgoStatus','class ExchangeModel',
     'class Order(','class AccountSnapshot']),
 'stream_seam':reference(WT/'src/trader_domain/stream_seam.py',[
     'class StreamFrame','received_mono_ns:','received_utc_ns:',
     'class StreamFaultReason','class CloseInfo']),
 'frozen_models':reference(CACHE/'phase5-continuation/E1-ports-proposal/final/source/src/trader_domain/venue_models.py',[
     'class VenueScope','Money =','class VenueOrder','class VenueAlgo','class VenuePosition']),
 'models_ready':reference(CACHE/'phase5-continuation/E1-ports-proposal/final/source-ready.json'),
}
assert authority['models_ready']['sha256']=='58f288a4c67c1bbe7d4ba74b43f109c8db864990a6f6a8a8d5f6e80d5c2c6d85'

stamp={
 'scope':'existing VenueScope; explicit adapter/book/account/listing context, not from native symbol alone',
 'received_mono_ns':'existing NonNegativeInt; required receiver-supplied ns, no default/clock read',
 'received_utc_ns':'existing NonNegativeInt; required receiver-supplied ns, no default/clock read',
 'event_time_ms':'existing TimeMs | None; required nullable native E, never derived from T/receiver clock',
 'transaction_time_ms':'existing TimeMs | None; required nullable native T, never derived from E/receiver clock',
}
order_fields={
 'stamp':'EventStamp','key':'InstrumentKey matching stamp.scope.segment',
 'order_id':'existing Text, adapter-normalized native string; preserve leading zeros',
 'client_id':'Text | None; not forced to core ownership',
 'execution_type':'Text (native x); preserve unknown raw enum rather than inventing a success state',
 'status':'existing OrderStatus, including UNKNOWN', 'exchange_status':'Text (native X)',
 'original_quantity':'Nonnegative | None (q)', 'last_quantity':'Nonnegative | None (l)',
 'cumulative_quantity':'Nonnegative | None (z)','last_price':'Nonnegative | None (L)',
 'order_price':'Nonnegative | None (p)','average_price':'Nonnegative | None (ap)',
 'trade_id':'Text | None (t; adapter explicitly converts native integer, never float/coercion)',
 'modification_id':'Text | None (M; absent differs from empty/native zero)',
 'order_trade_time_ms':'TimeMs | None (o.T, distinct from top-level T)',
 'side':'existing Side (UNKNOWN allowed)','order_type':'existing exchange_models.OrderType (UNKNOWN allowed)',
 'tif':'existing TimeInForce | None','position_side':'existing PositionSide (UNKNOWN allowed)',
 'reduce_only':'StrictBool | None (R)','close_position':'StrictBool | None (cp)',
 'maker':'StrictBool | None (m)','working_type':'existing exchange_models.WorkingType | None',
 'stop_price':'Nonnegative | None (sp)','activation_price':'Nonnegative | None (AP)',
 'callback_rate':'Nonnegative | None (cr)','price_protect':'StrictBool | None (pP)',
 'commission':'Money | None (n; native provisional amount only)',
 'commission_asset':'Text | None (N)','margin_asset':'Text | None (CM ma)',
 'realized_pnl':'Money | None (rp)','stp_raw':'Text | None (V)','price_match_raw':'Text | None (pm)',
 'good_till_date_ms':'TimeMs | None (gtd)','expiry_reason_raw':'Text | None (er)',
}
algo_fields={
 'stamp':'EventStamp','key':'InstrumentKey matching stamp.scope.segment',
 'algo_id':'Text (aid)','client_algo_id':'Text | None (caid)',
 'status':'existing AlgoStatus (UNKNOWN allowed)','exchange_status':'Text (X)',
 'algo_type_raw':'Text | None (at)','order_type':'existing exchange_models.OrderType',
 'side':'existing Side','position_side':'existing PositionSide','tif':'existing TimeInForce | None',
 'quantity':'Nonnegative | None (q)','child_order_id':'Text | None (ai empty is explicitly absent)',
 'actual_average_price':'Nonnegative | None (ap)','actual_quantity':'Nonnegative | None (aq)',
 'actual_order_type_raw':'Text | None (act)','trigger_price':'Nonnegative | None (tp)',
 'order_price':'Nonnegative | None (p)','working_type':'existing exchange_models.WorkingType | None',
 'reduce_only':'StrictBool | None (R)','close_position':'StrictBool | None (cp)',
 'price_protect':'StrictBool | None (pP)','activated':'StrictBool | None (ia)',
 'trigger_time_ms':'TimeMs | None (tt)','good_till_date_ms':'TimeMs | None (gtd)',
 'stp_raw':'Text | None (V)','price_match_raw':'Text | None (pm)',
}
account_balance={
 'asset':'Text (a)','wallet_balance':'Money | None (wb)',
 'cross_wallet_balance':'Money | None (cw)','balance_change':'Money | None (bc; does not book a ledger flow)',
}
account_position={
 'key':'InstrumentKey (s)','position_side':'existing PositionSide (ps)',
 'signed_quantity':'Money | None (pa)','entry_price':'Nonnegative | None (ep)',
 'break_even_price':'Nonnegative | None (bep)','cumulative_realized':'Money | None (cr)',
 'unrealized_pnl':'Money | None (up)','margin_type':'existing MarginType including UNKNOWN (mt)',
 'isolated_wallet':'Money | None (iw)',
}
variants={
 'OrderEvent':{'kind':'ORDER_TRADE_UPDATE','fields':order_fields,
    'source':['UM_order','CM_order','research/BX-LIF, BX-STR-08'],
    'meaning':'provisional partial stream facts; not VenueOrder REST snapshot or confirmed fill'},
 'AlgoEvent':{'kind':'ALGO_UPDATE','fields':algo_fields,
    'source':['UM_algo','research/BX-ALG-08/09'],
    'meaning':'provisional algo/child relationship; no guaranteed execution and no invented CM algo delivery'},
 'AccountEvent':{'kind':'ACCOUNT_UPDATE','fields':{
     'stamp':'EventStamp','reason_raw':'Text | None (a.m)',
     'balances':'tuple[AccountBalanceUpdate, ...] | None (a.B)',
     'positions':'tuple[AccountPositionUpdate, ...] | None (a.P)',
     'funding_symbol':'Symbol | None (a.S)'},
    'source':['research/BX-STR-06','UM_DOC account partial rules','CM_DOC account rule'],
    'meaning':'delta message only; missing P is not a flat account; no automatic equity/R/flow bookkeeping'},
 'ConfigEvent':{'kind':'ACCOUNT_CONFIG_UPDATE','fields':{
     'stamp':'EventStamp','symbol_change':'SymbolConfigUpdate | None (ac)',
     'multi_assets_margin':'StrictBool | None (ai.j; normalized boolean fact, no mode write)'},
    'source':['UM_DOC ac.s/ac.l and ai.j prose','CM_DOC ac.s/ac.l prose'],
    'meaning':'partial settings observation; not VenueConfig readiness, capability or permission'},
 'MarginCallEvent':{'kind':'MARGIN_CALL','fields':{'stamp':'EventStamp'},
    'source':['UM_DOC margin call guidance','CM_DOC margin call guidance','PLAN L-H'],
    'meaning':'complete minimal notification projection: wake reconciliation; no claim position is still open/liquidated or account risk ratio known',
    'not_empty_placeholder':'required fixed discriminator plus complete explicit scoped receiver/native-time envelope; absence of financial projection is deliberate'},
 'TradeLiteHint':{'kind':'TRADE_LITE','fields':{
     'stamp':'EventStamp','key':'InstrumentKey','order_id':'Text','client_id':'Text | None',
     'trade_id':'Text | None','side':'existing Side','original_quantity':'Nonnegative | None (q)',
     'order_price':'Nonnegative | None (p)','last_quantity':'Nonnegative | None (l)',
     'last_price':'Nonnegative | None (L)','maker':'StrictBool | None (m)'},
    'source':['research/BX-LIF-09','UM_DOC Trade Lite prose','PLAN S source rule'],
    'meaning':'wake-up hint only; intentionally no cumulative quantity/order state/commission or fill-authority field'},
 'ListenKeyExpired':{'kind':'listenKeyExpired','fields':{'stamp':'EventStamp'},
    'source':['UM_DOC expiry','CM_DOC expiry','research/BX-STR-07','PLAN L-G'],
    'meaning':'expiry notification only; no credential/listenKey payload retained; not proof socket disconnected'},
 'StreamState':{'kind':'STREAM_STATE','fields':{
     'stamp':'EventStamp with native E/T explicitly None for a local observation',
     'connected':'StrictBool; transport connection only, never reconciled/ready',
     'cause':'StreamStateCause {OPENED, DISCONNECTED, SILENCE, ROTATION, IP_CHANGE}',
     'fault_reason':'existing StreamFaultReason | None','close_info':'existing CloseInfo | None (copied)'},
    'source':['PLAN L-F, E9','existing stream_seam typed transport observations'],
    'meaning':'internal typed observation, not a claimed native event or synthetic exchange clock; cause vocabulary is engineering naming of existing required triggers'},
}
assert len(variants)==8
tests=[
 'TypeAdapter discriminated UserEvent union resolves all eight real classes; no object/Any/ForwardRef placeholder.',
 'Each constructor is frozen/closed/keyword-only, all absence nullable fields require explicit supplied None; no monetary/time defaults.',
 'Inline literal DOC-shaped OrderEvent UM and CM vectors retain x/X/z/t/M exactly, leading-zero normalized IDs, CM ma, separate top T and o.T; not labelled LIVE capture.',
 'Literal UM algo vector retains aid/caid/ia, nullable empty child id and exact ap/aq; does not mark CM algo stream verified.',
 'Account funding-only vector absent P remains None, not empty/flat/full; changed rows only and negative signed wallet/position/PnL retained.',
 'Config vectors ac-only, ai-only and unknown nullable values preserve partiality and never create readiness flags.',
 'Margin call and key-expiry notification have real scoped timestamps supplied by fixture; no margin estimate/liquidation verdict or credential fields.',
 'TradeLiteHint has no cumulative/order-status/confirmed-fill field and cannot substitute OrderEvent in the discriminated union.',
 'Local StreamState has E/T=None and explicit observed receiver stamps; connected does not imply readiness/reconciled; no host clock imported.',
 'Wrong scope/InstrumentKey segment, bool/float/nonfinite or coerced financial inputs, malformed IDs/timestamps/unknown keys rejected.',
 'Existing UNKNOWN statuses/sides plus original raw text survive; missing value never becomes zero/NEW/false.',
 'Native event E/T/receipt fields retain differing values without sorting/resolving; M5-55/full ordering is future E3/E9 duty, no claimed mutation kill.',
 'Mutable supplied nested records/containers are detached and tuples remain immutable; no raw arbitrary mapping/exception/body/listenKey is retained.',
 'Static imports only existing L0/stdlib/Pydantic; no adapters, signing, sockets, backend, clock reads, journal/ledger writes or empty normalize_event stub.',
]
proposal={
 'status':'READ_ONLY_COMPLETE_NORMALIZED_EVENT_PROJECTION_ABI_PROPOSAL_ROOT_CLAIM_REQUIRED',
 'purpose':'Pull forward the pure E3 UserEvent data vocabulary to unblock E1 VenueEvents typing; E3 normalize/reconciliation and E9 stream IO remain separate real implementation work.',
 'owner':'/root/mv14c_review','source_edits':0,'test_executions_imports_Git_network':0,
 'proposed_exact_new_paths':['src/trader_domain/user_events.py','tests/unit/execution/test_user_events.py'],
 'existing_path_absence_at_proposal':{name:not (WT/name).exists() for name in ['src/trader_domain/user_events.py','tests/unit/execution/test_user_events.py']},
 'pure_type_scope':'Eight concrete discriminated frozen record classes, shared explicit provenance envelope and typed partial nested balance/position/config records. No normalize_event function until its real implementation; no NotImplementedError, pass-only class, Any or raw JSON payload.',
 'user_event_union':'Annotated[OrderEvent | AlgoEvent | AccountEvent | ConfigEvent | MarginCallEvent | TradeLiteHint | ListenKeyExpired | StreamState, Field(discriminator="kind")]',
 'reuse':{
    'VenueScope':'already frozen E1 model; no duplicate book/account/listing enums',
    'InstrumentKey':'existing native scoped instrument, copied/revalidated',
    'scalar_values':'existing E1 Money/Nonnegative/Text + exchange_models TimeMs/NonNegativeInt/Side/PositionSide/OrderStatus/AlgoStatus/OrderType/TimeInForce/WorkingType/MarginType; no duplicate financial conversion kernel',
    'stream_observation':'existing StreamFrame supplies real received_mono_ns/received_utc_ns; local sequence is not exchange sequence or gap proof',
    'not_whole_REST_snapshots':['Order','Position','Balance','AccountSnapshot','VenueOrder','VenueAlgo','VenuePosition','VenueBalance','VenueConfig'],
 },
 'EventStamp':stamp,'AccountBalanceUpdate':account_balance,'AccountPositionUpdate':account_position,
 'SymbolConfigUpdate':{'key':'InstrumentKey matching stamp.scope.segment (ac.s)','leverage':'existing ObservedLeverage | None (ac.l)'},
 'variants':variants,'independent_test_plan':tests,
 'native_evidence_boundaries':[
    'Retained UM/CM current pages contain SchemaEmbed links, not rendered field schemas. Only actual retained legacy examples/research field lists are credited.',
    'UM ORDER commission n is not proven per-fill vs cumulative; preserve native amount only and retained F20a policy debt. CM n per-trade is documented. No totals/ledger booking here.',
    'CM ALGO_UPDATE and TRADE_LITE delivery are not proven by these captures; declaring a normalized type does not activate those feeds or capabilities.',
    'No exchange sequence/update ID is invented. StreamFrame.sequence is receiver-local only.',
    'Native rm failure text, raw frame text and any listenKey/account alias are excluded from normalized event payload; fixed status/raw enum fields only.',
 ],
 'exact_fact_gaps_not_fabricated':[
    {'item':'MARGIN_CALL financial cw/p nested schema',
     'evidence':'Both retained current pages expose schema references only; no retained raw margin payload was located in the bounded known P2/source paths.',
     'resolution':'Recommended minimal event is a complete notification projection required by L-H. No cw/mark/risk-ratio/position detail fields guessed. Adding financial detail later requires retained official schema/provenance first; not necessary to type the wake-up event.'},
    {'item':'Config ai.j raw scalar encoding and per-segment detailed optionality',
     'evidence':'UM prose specifies mode meaning; current rendered schema is absent. Existing normalized multi-assets field is strict boolean.',
     'resolution':'Internal normalized bool|None is defined; actual raw decoder must verify representation rather than coerce guesses. CM ai broadcasting not assumed.'},
    {'item':'Normalized local StreamState cause names',
     'evidence':'Plan enumerates disconnect/silence/rotation/IP-change triggers but does not prescribe enum spellings.',
     'resolution':'Proposed explicit fixed internal labels only. No new business policy, timer/default or native exchange event claim.'},
 ],
 'followup_existing_owner_delta_after_real_type_freeze':{
    'owner':'ROOT / existing E1 ports owner, separate from these proposed two new paths',
    'paths':['src/trader_domain/venue_ports.py','tests/unit/execution/test_venue_ports.py'],
    'API':'class VenueEvents(Protocol): scope: VenueScope property; def events(self) -> AsyncIterator[UserEvent]: ...',
    'async_typing':'Ordinary def returning AsyncIterator matches async-generator implementations; async def returning AsyncIterator with only ellipsis would instead promise a Coroutine and is wrong for async-for callers.',
    'existing_absence_control':'Replace the currently honest future-E3-absence test with exact concrete union and iterator surface controls; do not weaken other18/7/deadline/ownership tests.',
 },
 'remaining_real_E3_E9_work':['normalize_event and unknown/new-field handling','source ordering/dedupe/partial-update state application','REST reconciliation and provisional/confirmed precedence','private stream lifecycle/credentials/transport/scope/native evidence','actual native tests/mutations/gates'],
 'no_full_E1_E3_or_runtime_acceptance':True,
 'authority':authority,
}
HERE.mkdir(parents=True,exist_ok=True)
out=HERE/'ownership-abi-proposal.json'
assert not out.exists()
out.write_text(json.dumps(proposal,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'proposal':str(out),'sha256':sha(out.read_bytes()),'variants':len(variants),'source_edits':0,'test_executions':0},indent=2))
