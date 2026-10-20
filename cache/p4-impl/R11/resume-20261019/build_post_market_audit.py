from pathlib import Path
import ast,json,hashlib
from datetime import datetime,timezone

base=Path('.cache/p4-impl/R11/resume-20261019')
paths=[
 'docs/HANDOFF.md','docs/spec/RULES-PRECEDENCE.md',
 'src/trader_domain/risk_ports.py','src/trader_domain/risk_inputs.py',
 'src/trader_domain/risk_ceilings.py','src/trader_domain/risk_state.py',
 'src/trader_domain/risk_book.py','src/trader_domain/risk_sizing.py',
 'src/trader_domain/risk_evaluate.py','src/trader_domain/risk_replay.py',
 'src/trader_domain/clock_plan.py','src/trader_domain/market_source.py',
 'src/trader/risk/memory_store.py','src/trader/risk/market_source.py',
 'src/trader/risk/stage_a.py','src/trader/adapters/paper/__init__.py',
 'src/trader/adapters/binance/market_client.py','src/trader/adapters/binance/adapter.py',
 'src/trader/config/settings.py','src/trader/config/registry.py',
]
designs=['source-read-contract.json','source-read-contract.md','state-producer-seams-review.json',
 'temporal-compiler-concrete-api.json','temporal-compiler-prerequisites-review.json',
 'source-temporal-inventory.json','application-design.md',
 'market-source-runner-identity-repair/receipt.json']
pins={p:hashlib.sha256(Path(p).read_bytes()).hexdigest() for p in paths}
design_pins={p:hashlib.sha256((base/p).read_bytes()).hexdigest() for p in designs}
def refs(path,names):
    text=Path(path).read_text(encoding='utf-8');tree=ast.parse(text)
    return [{'symbol':n.name,'path':path,'line':n.lineno,'end_line':n.end_lineno}
            for n in ast.walk(tree) if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)) and n.name in names]
references=[]
for p,names in {
 'src/trader_domain/risk_ports.py':{'AccountReader','GuardFactsSource','CeilingSource','OutcomeReader','InstrumentSource','RiskGate'},
 'src/trader_domain/risk_inputs.py':{'AccountState','VenueOperatingFacts','SymbolQuality','GlobalQuality','RiskInputs','InstrumentRiskSpec'},
 'src/trader_domain/risk_ceilings.py':{'PaperAccount','PaperVenueAccount','paper_guard_snapshot'},
 'src/trader_domain/risk_state.py':{'RiskObservation','evaluate_trips','mirror_guard','resume','restore_state'},
 'src/trader_domain/risk_book.py':{'equity_marked'},'src/trader_domain/risk_sizing.py':{'kelly_cap'},
 'src/trader/risk/memory_store.py':{'_Root','_prepare','_check_context'},
 'src/trader/risk/stage_a.py':{'StageACapture','capture_stage_a_from_context'},
 'src/trader_domain/clock_plan.py':{'compile_clock_plan','check_clock_plan'},
 'src/trader/adapters/binance/market_client.py':{'fetch_instrument_risk'},
 'src/trader/config/settings.py':{'Settings','build_settings'},
}.items():references+=refs(p,names)

families=[
 {'family':'native market/clock originals','actual':'Same existing repository owns clock plus historical native market rows and per-scope closure state; current source/test runtime is parent-owned and pending, not accepted by this audit.','missing':'No complete risk-input projection, corrected original quality judgment UTC, temporal/publication evidence or ENTRY consumer.','refs':['src/trader/risk/memory_store.py:_Root','src/trader_domain/market_source.py:MarketSourceFrame']},
 {'family':'common non-live account and guard producer','actual':'AccountState and PaperAccount are distinct validated models; paper_guard_snapshot computes facts+matching origin from PaperAccount. AccountReader is a protocol. Paper adapter is a stub. No src caller of PaperAccount/paper_guard_snapshot exists.','missing':'One real private ledger and event ownership producing BOTH projections, original flows/outcomes/closed equity and independent E_v versus E_mark histories. H1/cash holds are not that account ledger.','refs':['src/trader_domain/risk_inputs.py:AccountState','src/trader_domain/risk_ceilings.py:PaperVenueAccount','src/trader_domain/risk_ceilings.py:paper_guard_snapshot','src/trader/adapters/paper/__init__.py']},
 {'family':'state/prelude originals','actual':'evaluate_trips, mirror_guard, resume, restore_state and kelly_cap are pure available kernels. evaluate_trips already includes day release and SYSTEM automatic resume. Static source search finds definitions but no application calls for evaluate_trips/mirror_guard/kelly_cap.','missing':'Actual owned before/arguments/result transcript and event IDs from real account/outcome/fault/control producers; no caller P-coverage flags or duplicate day/resume calls.','refs':['src/trader_domain/risk_state.py:RiskObservation','src/trader_domain/risk_state.py:evaluate_trips','src/trader_domain/risk_sizing.py:kelly_cap']},
 {'family':'limits/settings/consent/activation/mapping/operating','actual':'Settings/build_settings validate concrete config rows; RiskInputs requires explicit activation/mapping and original operating/authorization models.','missing':'Actual runtime writers and same-Root value association for config/working policy, AI/db/audit health, consent, activation and mapping. Public DTO/update receipt alone is not producer authority. None stays unknown.','refs':['src/trader/config/settings.py:Settings','src/trader_domain/risk_inputs.py:RiskInputs']},
 {'family':'instrument risk filters/fees/brackets','actual':'BinanceMarketClient.fetch_instrument_risk actually parses a separate exchangeInfo risk view. Native MarketSourceFrame currently retains ContractRecord listings, not all InstrumentRiskSpec/fee/bracket values.','missing':'Actual owner-bound risk-view producer/capture and original-time association; do not synthesize full risk filters from ContractRecord or silently add duplicate HTTP/weight. Synthetic paper tables retain existing book-specific admissibility.','refs':['src/trader/adapters/binance/market_client.py:fetch_instrument_risk','src/trader_domain/risk_inputs.py:InstrumentRiskSpec']},
 {'family':'quality original corrected UTC','actual':'Legacy structural full pass retains original mono judgment and later raw UTC observations with corrected judgment UTC unavailable. SymbolQuality.of/GlobalQuality.of require supplied corrected UTC.','missing':'Actual prospective transaction must own raw facts/hysteresis/proof side effects and establish honest corrected-time association, or keep increase closed. Current capture time/clock offset cannot restamp old M0.','refs':['src/trader_domain/risk_inputs.py:SymbolQuality','src/trader_domain/risk_inputs.py:GlobalQuality']},
 {'family':'LIVE/P5 durable and guard sources','actual':'Read-only GuardFactsSource/CeilingSource exist; native Binance adapter has signed read methods, not reconciled account/source authority. Memory repository is nondurable.','missing':'Actual safe-box/consent/permission/reconciliation/working-order producers, durable recovery and per-order coverage. No LIVE baseline may become RESTORED because memory or a DTO validates.','refs':['src/trader_domain/risk_ports.py:GuardFactsSource','src/trader_domain/risk_ports.py:CeilingSource','src/trader_domain/risk_inputs.py:AccountState']},
]
recommendation={
 'component':'Common Phase4 non-live ledger/projection owner, not a generic source-frame/token layer and not PaperBroker execution.',
 'why':'It creates genuinely missing original financial values and paired virtual guard provenance consumed by the already-implemented evaluator, rather than another arithmetic permission surrogate. This is an implementation proposal, not adopted ownership or a full ENTRY slice.',
 'bounded_first_shape':['Use the SAME existing repository root/book identity; own explicit nondurable opening ledger and original immutable event/history rows. Do not construct a parallel financial repository.','Produce AccountState, PaperAccount and matching paper_guard_snapshot facts/origin from that single owned ledger. Keep native pools, isolated margin, fees/funding and E_v histories distinct from RiskState E_mark NAV.','Preserve reserve-only H1 and full cash-through-positive commitment. Raw account available balances remain raw; undispatched H1 cash is retained once by the existing cash fence, never also silently subtracted from AccountState.','No fill, dispatch ACK, settlement, release/recheck replacement, live reconciliation or durability API is implied by the first source component. Existing genuine safety reductions remain independent of entry collection.','Before any application ENTRY use, mandatory SAME commit must bind actual captured account/control originals plus complete temporal/prelude evidence; an optional source-aware method or flag leaves the old bypass.'],
 'root_choices_before_claim':['Choose actual non-live seed/event owner and initial supported operations; raw public AccountState/PaperAccount cannot establish lineage. Empty seed may be a truthful initial state, but an empty-only component cannot claim open-position/event producers.','Fix original event identity/order and separate E_v/E_mark update semantics using existing kernels; do not invent balances, losses, funding, win history or human resume evidence.','Choose the exact composition-owned corrected observation for account events and quality; missing/unmapped timestamps remain unavailable.'],
 'likely_source_cut_not_claimed':['one new native virtual-ledger/projection module','existing memory_store.py for same-Root owned child/capture and preservation at every Root site','existing L0 read port/value seam only if required by actual callers; preserve old protocol signatures','focused new projection/source-race tests plus genuine fixture migration under a separately committed/synced claim'],
 'not_ready_shortcuts':['Wrapping arbitrary AccountReader/GuardFactsSource results in hashes/generations is not the missing owner.','Seeding a complete PaperAccount independently from AccountState can hide incompatible HWM/flows or double-count commitments.','A partial temporal compiler or empty P transcript is not an alternative ENTRY implementation.'],
}
temporal={'available':'StageACapture rederives full stored StageA against actual original bars/method/clock; compiled clock plan proves its chosen arithmetic projection over supplied bracket; native owned clock history exists.','remaining':'The 69 inventory IDs already include P01-P18 and expand over real keys/rows. Actual producer/prelude transcript, corrected original quality/account times, full governing values, actual consumer clock-health rule and mandatory final same-Lock scalar checks/evidence association are missing.','math_work_possible':'Pure per-row interval intersection can be tested as arithmetic, but no public COMPLETE/ENTRY flag or source authority follows. Prefer actual missing financial producer work next if root wants application progress, not a StageB-only profile.','governing_design_unchanged':'source-read-contract revision4 remains controlling; this audit does not amend it or select new thresholds, budgets, money codecs or runtime permissions.'}

report={'status':'READ_ONLY_NEXT_COMPONENT_PROPOSAL_NOT_ADOPTED','utc':datetime.now(timezone.utc).isoformat(),'scope':'Same R11 continuation. Product sources remain frozen. No imports/product calls/tests/Git/sync/deploy.','source_pins':pins,'accepted_or_historical_design_pins':design_pins,'references':references,'source_families':families,'smallest_next_component_proposal':recommendation,'temporal_compiler_comparison':temporal,'limitations':['HANDOFF/read source locations pinned as observed; subsequent parent checkpoint/runtime updates are separate.','Historical application-design contains already-closed debts; current code and governing revision4 override those dated descriptions.','No code assignment, API adoption, acceptance or performance claim is created.']}
out=base/'post-market-next-component-audit.json'
with out.open('x',encoding='utf-8') as stream:json.dump(report,stream,indent=2)
md='''# Next R11 component after native market originals

Read-only proposal, not adopted code/ownership or ENTRY acceptance. Current product paths remain frozen; no product calls/tests/Git/sync/deploy were run. Exact observed source/design pins and line references are in the JSON.

The smallest useful financial-source step is one common Phase4 non-live ledger/projection owner on the SAME existing repository root. It should produce both `AccountState` and `PaperAccount`, then the existing `paper_guard_snapshot` facts/origin from the latter. These are not interchangeable models: `PaperVenueAccount` owns E_v-based flow-adjusted HWM/day history, while `RiskState` owns E_mark NAV. `AccountReader` is only a protocol, the paper adapter is a stub, and source searches find no application caller of `paper_guard_snapshot`, `evaluate_trips`, `mirror_guard` or `kelly_cap`.

The next claim must choose a genuine seed/event owner and its exact supported operations first. A private owner cannot merely accept arbitrary public account/guard DTOs. Its first nondurable state can honestly be empty, but that does not implement open positions, fills, outcomes or settlement. Preserve reserve-only H1 and full retained cash; raw account A must not already subtract undispatched H a second time. No fabricated dispatch/ACK, recheck replacement, durable restoration or LIVE authority belongs in this source slice.

Native market/clock storage now supplies actual historical originals and closure state, but not the complete `RiskInputs` universe. In particular, ContractRecord is not the complete risk filters: `BinanceMarketClient.fetch_instrument_risk` is an existing separate real exchangeInfo parser/read. Capturing that source will need a deliberate single-read/budget decision rather than reconstructing filters or adding hidden HTTP. Fees/brackets, config/working limits, activation/mapping/consent and operating health also lack actual same-root producers.

Original quality corrected UTC remains a hard independent blocker. The legacy producer's M0 judgment cannot acquire a later current UTC stamp. A prospective producer must own its actual raw facts, hysteresis and proof side effects and establish a truthful original time association. Otherwise `SymbolQuality.of` and `GlobalQuality.of` cannot be fed an invented corrected timestamp. Owning the market values is useful; it does not solve this clock/source contract.

The complete temporal compiler is not a shortcut around these missing originals. StageACapture and the compiled clock plan are available prerequisites. The69 categories already INCLUDE P01–P18 and expand over actual keys; actual state-prelude invocation arguments/results and source ownership are still absent. `evaluate_trips` already includes day reset and SYSTEM automatic resume, so a future coordinator must not layer duplicate loops or supply caller coverage booleans. Pure interval algebra can be built as arithmetic only, with no partial-profile ENTRY grant.

Before any real application ENTRY, the existing SAME commit path must require the actual captured account/control/market association and complete temporal evidence, perform the adopted bounded final clock checks/evidence binding under its publication lock, and preserve duplicate-first historical recovery and minimal safety reductions. An optional alternate commit or source flag would retain a bypass. Revision4 remains unchanged; no new threshold, retry budget, money codec or runtime permission is proposed here.
'''
mdpath=base/'post-market-next-component-audit.md'
with mdpath.open('x',encoding='utf-8') as stream:stream.write(md)
print('json',hashlib.sha256(out.read_bytes()).hexdigest());print('md',hashlib.sha256(mdpath.read_bytes()).hexdigest())
