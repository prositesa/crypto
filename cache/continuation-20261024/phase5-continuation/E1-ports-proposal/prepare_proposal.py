"""Concrete pure E1 model/port proposal; no tracked source/import/test operations."""
from pathlib import Path
import hashlib
import json

ROOT=Path(r"C:/Users/NSDAA/CRYPTO")
WT=ROOT/".claude/worktrees/codex-p5-e1-vocabulary"
OUT=Path(__file__).resolve().parent
FROZEN=ROOT/".cache/continuation-20261024/linux-archives/KR6-FOUNDATION-INTEGRATED/source"
def sha(raw):
    return hashlib.sha256(raw).hexdigest()
def pin(path):
    return {"path":str(path),"sha256":sha(path.read_bytes())}
reused=["src/trader_domain/risk_intent.py","src/trader_domain/risk_verdict.py","src/trader_domain/risk_inputs.py","src/trader_domain/risk_records.py","src/trader_domain/guard_wire.py","src/trader_domain/venues.py","src/trader_domain/contract_family.py","src/trader_domain/exchange_models.py"]
assert not (WT/"src/trader_domain/venue_models.py").exists()
assert not (WT/"src/trader_domain/venue_ports.py").exists()
assert not (WT/"src/trader_domain/user_events.py").exists()
models={
 "VenueScope":"frozen(book: existing RiskBook, venue_id: existing VenueId, segment: existing ContractVenue); reject enum/string coercion and mismatched VenueId/segment; exact existing5segment mapping, no FAPI/DAPI enum",
 "OrderRequest":"frozen(scope:VenueScope,key:InstrumentKey,dispatch_key:DispatchKey,client_id:str,side:Side,order_type:risk_intent.OrderKind,quantity:Decimal,price:Decimal|None,tif:exchange_models.TimeInForce|None,stp:StpMode,resp_type:RespType,good_till_date_ms:int|None,envelope:GateEnvelope|None,reduce_only:bool). Required explicit STP and explicit None fields; no price or permission defaults.",
 "AlgoRequest":"frozen(scope,key,dispatch_key,client_id,side,algo_type:existing exchange_models.OrderType restricted to exact5 planned conditional members,quantity:Decimal|None,trigger_price:Decimal|None,limit_price:Decimal|None,tif:TimeInForce|None,working_type:existing risk_intent.WorkingType,stp:StpMode,resp_type:RespType,reduce_only:bool,close_position:bool,price_protect:bool,callback_rate:Decimal|None,activation_price:Decimal|None,envelope:GateEnvelope|None)",
 "CancelRequest":"frozen(scope,key,dispatch_key,client_id:str|None,venue_order_id:str|None,store:existing exchange_models.OrderKind); exactly one lookup id; order/algo IDs are strings, never integers",
 "AmendRequest":"frozen(scope,key,dispatch_key,client_id:str|None,venue_order_id:str|None,quantity:Decimal|None,price:Decimal|None,envelope:GateEnvelope|None); one target, at least one actual amend field; no cancel-all or native parameter map",
 "SettingRequest":"frozen(scope,key,dispatch_key,leverage:existing LeverageCap|None,margin_type:existing MarginPreference|None); exactly one setting; method and setting field agree; no client-order-id for a setting call",
 "VenueOrder":"frozen(scope,key,order_id:str,client_id:str|None,side:existing Side,order_type:existing exchange_models.OrderType,status:existing OrderStatus,quantity:Decimal,executed_quantity:Decimal,price:Decimal|None,average_price:Decimal|None,reduce_only:bool|None,update_time_ms:int|None,ownership:existing Ownership). All native state and ownership comes from adapter normalization, never prefix inference here.",
 "VenueAlgo":"frozen(scope,key,algo_id:str,client_id:str|None,child_order_id:str|None,side:Side,algo_type:existing exchange_models.OrderType,status:existing AlgoStatus,quantity:Decimal|None,trigger_price:Decimal|None,limit_price:Decimal|None,working_type:existing exchange_models.WorkingType,reduce_only:bool|None,close_position:bool|None,update_time_ms:int|None,ownership:Ownership)",
 "VenueFill":"frozen(scope,key,trade_id:str,order_id:str,client_id:str|None,side:Side,quantity:Decimal,price:Decimal,commission:Decimal|None,commission_asset:str|None,realized_pnl:Decimal|None,event_time_ms:int,ownership:Ownership); signed fee/PnL values retained, no inferred USD conversion or positive-fee clamp",
 "VenuePosition":"frozen(scope,key,signed_quantity:Decimal,qty_unit:existing QuantityUnit,entry_price:Decimal|None,mark_price:Decimal|None,liquidation_price:Decimal|None,leverage:int|None,margin_type:existing MarginType,margin_asset:str,unrealized_pnl:Decimal|None,update_time_ms:int|None); zero quantity may be flat, unknown financial values stay None, never manufactured0",
 "VenueBalance":"frozen(scope,asset:str,wallet_balance:Decimal,available_balance:Decimal|None,unrealized_pnl:Decimal|None,update_time_ms:int|None); asset-native exact numbers, no account/durability/reconciliation flags",
 "VenueConfig":"frozen tagged record for SYMBOL_CONFIG/ACCOUNT_CONFIG/POSITION_MODE/ASSET_MODE/TRADING_STATUS/BRACKETS/COMMISSION; known fields only: key optional,leverage optional,margin_type optional,dual_side_position optional,multi_assets_margin optional,symbol_status optional,existing InstrumentRiskListing optional,maker_commission optional,taker_commission optional. Validate tag-specific required fields and reject unrelated populated fields; unknown observed values remain None, no untyped Mapping[str,object].",
 "VenueCapabilities":"frozen(scope,algo_query_by_id=False,algo_push=False,gtd=False,close_position_stop:UNVERIFIED|VERIFIED|REFUSED=UNVERIFIED,algo_params_verified=False,preplaced_stop:Literal[UNPROVEN]=UNPROVEN,dead_man:Literal[False]=False,amend=False,margin_mode_scope:PER_SYMBOL|PER_ORDER|ACCOUNT|None=None,ack_semantics:SYNC_STATE|ASYNC_ACCEPT|None=None,attached_stop=False,conditional_store:SEPARATE_ALGO|SAME_STORE|None=None,qty_unit:existing QuantityUnit|None=None,price_band=False,post_only_tif:existing TimeInForce|None=None). These are capability facts, not actual band quotes or authority. Existing states reused; only genuinely absent capability vocab added.",
 "VenueResult[T]":"frozen(outcome:existing ClassifiedOutcome,snapshot:T|None,EXCH-reason metadata as explicitly settled below). Non-ACCEPTED implies snapshotNone; no constructor promotes HTTP/native parse success or normalizes an unknown into ACCEPTED. Read and write classification ownership remains adapter-specific."
}
read_methods=[
 "order_by_client_id(key,client_id,*,deadline_ns)->VenueResult[VenueOrder]",
 "algo_by_client_id(key,client_id,*,deadline_ns)->VenueResult[VenueAlgo]",
 "working_orders(key|None,*,deadline_ns)->VenueResult[tuple[VenueOrder,...]]",
 "working_algos(key|None,*,deadline_ns)->VenueResult[tuple[VenueAlgo,...]]",
 "positions(key|None,*,deadline_ns)->VenueResult[tuple[VenuePosition,...]]",
 "balances(*,deadline_ns)->VenueResult[tuple[VenueBalance,...]]",
 "fills_since(key,since_ms,*,until_ms|None,deadline_ns)->VenueResult[tuple[VenueFill,...]]",
 "orders_since(key,since_ms,*,until_ms|None,deadline_ns)->VenueResult[tuple[VenueOrder,...]]",
 "algos_since(key,since_ms,*,until_ms|None,deadline_ns)->VenueResult[tuple[VenueAlgo,...]]",
 "liquidations_since(key|None,since_ms,*,until_ms|None,deadline_ns)->VenueResult[tuple[VenueFill,...]]",
 "income_window(start_ms,end_ms,*,deadline_ns)->VenueResult[tuple[existing typed recorded income rows,...]]",
 "symbol_config(key,*,deadline_ns)->VenueResult[VenueConfig]",
 "account_config(*,deadline_ns)->VenueResult[VenueConfig]",
 "position_mode(*,deadline_ns)->VenueResult[VenueConfig]",
 "asset_mode(*,deadline_ns)->VenueResult[VenueConfig]",
 "trading_status(key|None,*,deadline_ns)->VenueResult[VenueConfig]",
 "brackets(key,*,deadline_ns)->VenueResult[existing InstrumentRiskListing]",
 "commission(key,*,deadline_ns)->VenueResult[VenueConfig]"
]
assert len(read_methods)==18
write_methods={"submit_order":"OrderRequest","submit_algo":"AlgoRequest","cancel_order":"CancelRequest ORDER","cancel_algo":"CancelRequest ALGO","amend_order":"AmendRequest","set_leverage":"SettingRequest leverage","set_margin_type":"SettingRequest margin_type"}
tests={
 "test_existing_h5_and_guard_types_are_reused_by_identity":"TradeIntent/RiskVerdict/ApprovedOrderIntent/RiskCode/AccountState/RiskInputs kept untouched; exact GateEnvelope/GateOutcome/GateRefusal aliases, existing enum aliases, no invented Venue enum",
 "test_every_scope_preserves_venue_segment_and_book":"all5 ContractVenue x4book identities; same-symbol crosssegment distinct, explicit mismatch/wrong enum class/string rejected",
 "test_requests_require_explicit_stp_and_real_optional_price_shape":"LIMIT requires finite positiveprice+TIF, MARKET has no defaultprice; badbool/float/NaN/Infinity/negative quantities refused; protected conditional whole-position versus quantity form pinned",
 "test_no_unknown_native_field_or_core_credential_enters_a_request":"closed schemas reject headers/signature/APIKey/listenKey/url/WRITE_TABLE/side-dual/extra native params; core request ids cannot use guard-only roles",
 "test_foreign_and_integer_venue_ids_never_coerce":"strict string native order/algo/trade IDs; preserve leadingzeros; bool/int rejected, cancel targetXOR",
 "test_snapshots_preserve_unknown_and_signed_native_money":"None staysNone, flatquantity0, signedPnL/fee preserved; no inferred reference price/funding/currency conversion or reconciled/durable flag",
 "test_result_preserves_raw_and_stable_reason_separately":"after root exact ABI choice, native int|string code never silently becomes RiskCode; nonaccepted snapshot rejected, gate refusal kind/reason retained through existing wire object",
 "test_capabilities_start_unverified_without_a_dead_man_switch":"all exact names/defaults, no pretend DAPI algo verification or preplaced protection, margin/ack/store unknownNone until suppliedfacts, no runtime gate-readiness claim",
 "test_protocol_has_exact18reads_and7writes_with_first_dispatch_token":"inspect named signatures/type hints, bound scope and required caller deadline; no extra trade verb/route/secret; signatures are real Protocol vocabulary, not a fake Venue implementation",
 "test_dispatch_token_construction_stays_in_the_dispatcher":"existing E0 scanner applied to literal valid-dispatch versus invalid-model/service/adapter/token fixtures; no E0 rule edit or real token issued before durable tx2",
 "test_models_are_frozen_and_revalidated_at_boundary":"immutable containers/copies rather than caller-owned maps; strict identifiers/enums/Decimal/native ints; no ambient time/entropy or adapter/core/safebox imports"
}
proposal={
 "status":"READ_ONLY_CONCRETE_E1_MODELS_PORTS_PROPOSAL_NO_SOURCE_RELEASE", "owner":"/root/kr4_review", "same_worktree":str(WT),
 "authority":[{"path":str(ROOT/".cache/p5-design/PLAN.md"),"sha256":sha((ROOT/".cache/p5-design/PLAN.md").read_bytes()),"lines":"C19:204-207; architecture311-322; DispatchToken561/586; E1:1041-1081; E3:1127-1131; AMD4:2035-2044; AMD5:2107/2138/2165-2187"},{"path":str(ROOT/".cache/p4-design/PLAN.md"),"sha256":sha((ROOT/".cache/p4-design/PLAN.md").read_bytes()),"lines":"H5-01:1456"}],
 "stable_existing_pins":{rel:pin(WT/rel) for rel in reused},
 "moving_outcome_code_owner":"/root/mv14c_review owns outcome/risk_codes/test/OP4 sixpaths; do not import partiallywritten modules. Existing ClassifiedOutcome ABI remains; root must settle subtype/reason API before this implementation.",
 "stable_original_outcome_source":pin(FROZEN/"src/trader_domain/outcomes.py"),"existing_ids":pin(WT/"src/trader_domain/exec_ids.py"),
 "minimal_claim_paths":["src/trader_domain/venue_models.py","src/trader_domain/venue_ports.py","tests/unit/execution/test_venue_models.py","tests/unit/execution/test_venue_ports.py"],
 "reuse_and_no_duplicate_enums":["ContractVenue/VenueId/InstrumentKey/RiskBook/QuantityUnit/Side/OrderStatus/AlgoStatus/MarginType and guard-wire types are imported by identity, never redefined.","OrderSide aliases existing Side; write OrderType aliases existing risk_intent.OrderKind (LIMIT/MARKET). Tif uses existing exchange TimeInForce with writeallowed5 subset; WorkingType uses existing risk intent type. Algo request uses existing raw OrderType with exact5 conditionalallowed subset rather than another semanticallyduplicate enum.","Only genuinely absent STP/response and capability state vocabulary is introduced, with exactliteral plan values; old read enums and UNKNOWN/RPI members are never removed or repurposed.","The six H5-01 types and event payloads remain native input/output contracts. E1 does not rebuild account state, durability, reservations, approval sealing or gate projection (the projection belongs to E2)."],
 "models":models,"ports":{"VenueReads":"Protocol with readonly scope:VenueScope and18 async querymethods below; no signed I/O implementation or default clock.","reads":read_methods,"VenueWrites":"Protocol with readonly scope:VenueScope. Every async method is (self, token:DispatchToken, request:<typed>, *, deadline_ns:int)->VenueResult[typed snapshot|None]. All calls end at an injected sbox gateway in later E7/E8; core never signs or owns authenticated transport.","writes":write_methods,"DispatchToken":"frozen branded record containing existing DispatchKey only; constructor calls remain statically allowed only in execution/dispatch.py, after real durable tx2 in E11. It conveys no cryptographic authentication and no durability is manufactured in this vocabulary task.","VenueEvents":"Explicit unresolved E3 type dependency below; no Any/emptyProtocol/fake event class/nonexistent forward import."},
 "raw_vs_reason_ABI":{"exact_evidence":["E1 PLAN1057 names VenueResult(outcome:ClassifiedOutcome,exch_code,snapshot|None) but does not declare exch_code type.","PLAN683 O8 says EXCH.* goes to caller; AMD5 PLAN2107 maps categorical REFUSED to NOT_SENT with EXCH.GATE_REFUSED plus native GuardCode.","Existing ClassifiedOutcome.exchange_code:int|None is native exchange response code; owner's EXCH_CODE_BY_RULE maps stable RiskCode and new write subtype.reason_code carries that separately."],"proposed_safe_choice":"Use outcome:ClassifiedOutcome (new write subtype allowed), expose stable reason_code:RiskCode|None via owner's single write classification and preserve raw native code in outcome.exchange_code. If root retains legacy VenueResult.exch_code, explicitly document it as compatibility view of that stable reason, not a new independent mutable classifier. Native noninteger venue code must get a separately named raw-native field/adapter outcome metadata, never silent int coercion.","status":"EXPLICIT_ROOT_INTERFACE_DECISION_REQUIRED_BEFORE_SOURCE; no assertion that legacyfieldname is already proven RiskCode"},
 "remaining_exact_typing_choices":["Pin existing recorded-income row type before final signature rather than introduce untyped mapping; it may be a small typed VenueIncome record if current rawread model has no generic reusable shape.","STP values follow C21 exactNONE/EXPIRE_TAKER/EXPIRE_MAKER/EXPIRE_BOTH where documented; response valuesACK/RESULT/FULL follow sourcepinned allowedfields; adapters reject unsupported native variants instead of inventing crossvenue defaults.","VenueConfig is a tagged closed record; no callerclaims of native account readiness. Scope/book/segment are explicit and all monetary values are Decimal without new policy limits or conversion math."],
 "user_event_gap":{"present":False,"intended_owner":"E3: PLAN1127-1131 user_events.py and normalize_event()->UserEvent{OrderEvent,AlgoEvent,AccountEvent,ConfigEvent,MarginCallEvent,TradeLiteHint,ListenKeyExpired,StreamState}","recommended_current_slice":"Implement complete18 VenueReads/7 VenueWrites/models now and explicitly DEFER only VenueEvents.events()->AsyncIterator[UserEvent] until actual E3 type exists. Do not export an empty or Any-based VenueEvents as completed. FormalE1 acceptance remains owed until this exact port and typed tests are added.","alternative_if_root_wants_full_vocabulary_now":"Claim src/trader_domain/user_events.py separately and pull only the genuine eight frozen event data types from E3 into this vocabulary step, with exact native payload/evidence/time fields reviewed first; do not add normalize_event stub or market it E3complete. Current plan pins variant names but this proposal does not invent their unspecified fields."},
 "exact_test_plan":tests,"boundary":["No runtime/adaptor/network/order endpoint implementation or scope/grant/transport/signing change.","No future exchange account feature is marked supported without captured/native facts; P1/P2 completeddata is reused without rerunning checks or turning UNVERIFIED into VERIFIED.","No source/edit/import/native/test/Git operation in this proposal; root claim+sync required before tracked implementation.","No full E1/Phase5 acceptance from type/protocol declarations; complete gate and UserEvent dependency remain."],
 "native_gate_parallel":{"label":"KR6-FOUNDATION-FINAL","source":"b3dd4a80aba49f4da64a8138f1d7149b4fb779fa","session":18911,"status":"STILL_RUNNING_NO_TERMINAL_ACCEPTANCE; ordinary6Windows-mypy baseline preserved"},
 "source_writes":0,"project_imports":0,"test_runs":0,"formal_acceptance":False}
target=OUT/"proposal.json"
with target.open("xb") as stream:
    stream.write((json.dumps(proposal,indent=2,sort_keys=True)+"\n").encode("ascii"))
print(json.dumps({"path":str(target),"sha256":sha(target.read_bytes()),"proposed_paths":proposal["minimal_claim_paths"],"reads":18,"writes":7,"UserEvent_port_debt":True,"exch_code_ABI_decision_open":True}))
