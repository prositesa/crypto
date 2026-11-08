"""READONLY proposal artifact; none of the proposed APIs are delivered source."""
import ast
import hashlib
import json
from pathlib import Path

q = Path(__file__).parent
sources = json.loads((q / 'SOURCE_PINS.json').read_text(encoding='utf-8'))
extra = json.loads((q / 'ENTRY_ADDITIONAL_SOURCE_PINS.json').read_text(encoding='utf-8'))
pins = {}
for source, entry in {**sources, **extra}.items():
    if entry.get('exists'):
        path = Path(entry['snapshot'])
        if not path.is_absolute():
            path = q / path
        raw = path.read_bytes()
        assert hashlib.sha256(raw).hexdigest() == entry['sha256'], source
        pins[source] = {'head': entry['head'], 'sha256': entry['sha256'], 'snapshot': str(path)}

def anchor(filename, name):
    tree = ast.parse(Path(pins[filename]['snapshot']).read_text(encoding='utf-8'))
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.name == name:
            return {'file': filename, 'node': name, 'line': node.lineno, 'end_line': node.end_lineno}
    raise AssertionError((filename, name))

r = {
 'grade': 'READONLY_CLOSED_CONTRACT_PROPOSAL_NOT_SOURCE_OR_NATIVE_ACCEPTANCE',
 'claim': 'ROOT_NATIVE_PAPER_ENTRY_PREFLIGHT_CLAIM.json /15a385f852954957a089c733e014752a3250523a2da17700bba80953f37f6f1d',
 'owner': 'UID read-only boundary3; Root owns final producer design/lease; E11 owns initial S9 implementation',
 'scope': 'PAPER prepared/admission and same-paper ENTRY/TX1 dispatch/initial E2/final original plan only. No remapping venue context/waiter, S9 implementation, financial math or default factory.',
 'deadline_contract': 'Existing NativePaperRuntime original registered journal observation horizon is captured ONCE before first await. ENTRY also retains the original Engine handoff deadline; execution cannot outlive either existing bound. Do not overwrite/renew a horizon from later poll/config/read/start, increase500, or use functional30s test wait as product authority. Exact combination/binding must be explicit in the eventual producer lease; this proposal does not introduce a new timeout policy.',
 'pins': pins,
 'actual_source_facts': [
  {'anchor': anchor('src/trader/risk/engine.py', 'prepare_entry'),
   'fact': 'Original exact DurableRiskRepository guard; admission lock, actual lookup/recheck chain, original decision calculation or retained-root revalidation, private PreparedEntry issue/retire. PAPER is not currently admitted by this method.'},
  {'anchor': anchor('src/trader/risk/engine.py', '_retained_entry_root'),
   'fact': 'Original actual prior/recheck/context +source reread/root identity/known.after/due/moved validation. This helper is already repository-view based; reuse its ORIGINAL algorithm, never substitute approval seal/hash for retained receipt.'},
  {'anchor': anchor('src/trader/risk/prepared.py', 'PreparedEntry'),
   'fact': 'Actual LIVE/core backend and Writer pins, original Task/thread, lease registry, fingerprint. It cannot be aliased/constructed over PAPER or accepted as a generic DTO.'},
  {'anchor': anchor('src/trader/sys/service/entry_admission.py', 'NativeEntryAdmission'),
   'fact': 'Concrete original LIVE publication/core Writer/RuntimeInputs fence and PreparedEntry checks. Keep body/guard exact; add a separate genuine PAPER admission, not a Durable alias.'},
  {'anchor': anchor('src/trader/store/repos/paper_risk.py', 'PaperRiskEvent'),
   'fact': 'Existing closed18-key v2 already encodes ENTRY, exact PAPER dispatch, original CREATED E2, canonical evidence, and required actual final plan models for EVERY newly created PRIMARY. Decoding remains DATA, not native issuance.'},
  {'anchor': anchor('src/trader/store/repos/paper_risk.py', '_next_machine'),
   'fact': 'Original dispatch/order predecessor hashes and immutable fields; PRIMARY requires original CREATED seed; original Evidence reducer controls later journal state. Reuse this existing verified machine, not another ledger/table/cache.'},
  {'anchor': anchor('src/trader/store/repos/paper.py', '_publish_native_decision'),
   'fact': 'Actual original paper.db FULL/custody/config/current source/root/CAS/physical registry/replay path exists, but emits operationRISK/LIFECYCLE with dispatch/order/origin=None. ENTRY is not implemented by returned risk answer.'},
  {'anchor': anchor('src/trader/risk/durable_repository.py', 'commit_entry'),
   'fact': 'Original unknown-unit entry produces decision STEP and separate dispatch lifecycle STEP; retained-known path needs only dispatch STEP. This arithmetic/policy is reference algorithm, not a reason to call LIVE backend from PAPER.'},
 ],
 'minimum_executable_path': {
  'decision_before_admission': 'Original Engine _preconditions uses actual original Intake.latest/recheck before _admission.admit. RiskEngine.evaluate explicitly commits its original decision/context/cash/reservation BEFORE returning. Thus genuine normal Engine entry already has an actual retained committed receipt.',
  'recommended_first_closed_contract': 'PAPER prepared entry pins ONLY that actual current retained evaluation/recheck receipt and original _retained_entry_root result. No known receipt => explicit refusal, not fabricated PreparedDecision/approval. This is a proposed minimal actual Engine producer, not a claim that the original general unknown-unit PreparedEntry API is implemented for PAPER.',
  'decision_math': 'Original RiskEngine evaluate/recheck remains owner of calculation and original native PAPER DECISION FULL. TX1 applies original ReservationEvent(DISPATCH)/Dispatch/_transition/_lifecycle_unit to actual current known receipt/ledger; no new financial numbers, reserve/release policy or state reducer.',
  'one_entry_event': 'One original dispatch-lifecycle STEP from current root to successor; same actual economic cut/policy references unchanged, operationENTRY, actual current publication parent, strict original dispatch/E2/final origin, empty risk-record append when original lifecycle produces none. SAME paper.db original FULL persists all these ENTRY effects together.',
 },
 'proposed_apis_not_existing': [
  {'api': 'RiskEngine.prepare_paper_entry(intent: TradeIntent) -> AsyncIterator[NativePaperPreparedEntry]',
   'owner': 'risk engine, additive method only',
   'contract': 'Exact installed NativePaperRiskRepository/PAPER entry; same actual admission lock. Follow original retained chain and await unchanged _retained_entry_root; revalidate actual root/clock/config/source after await. Issue/retire closed native PAPER lease around actual retained receipt. No duplicated decision math, no modification of original LIVE prepare_entry guard/body.'},
  {'api': 'NativePaperPreparedEntry (new risk/paper_prepared.py): intent, answer, reservation_spec read properties +private issued lease check/retire',
   'owner': 'actual native PAPER repository and original RiskEngine preparation context',
   'contract': 'Exact owner/backend/original Writer/Clock/config/controller/root/digest/current receipt/context and actual Task/thread; actual owner-issued identity registry and immutable captured canonical decision/request; no seal-only shell/DTO/copy. Retained approval.verify remains original independent verification, not native issuance. Captured cleanup registry survives owner withdrawal; no new data/ledger cache.'},
  {'api': 'NativePaperEntryAdmission.admit(intent) -> AsyncIterator[NativePaperAdmittedEntry]',
   'owner': 'new service paper_entry.py over same observed NativePaperRuntime result/RiskEngine/repository',
   'contract': 'Separate concrete PAPER owner. Approval/refusal are actual prepared receipt data. Single attempted publication; same actual lease/Task. Original synchronous AdmittedEntry publication must refuse if reached; genuine Engine uses its EXISTING optional async native machine seam. No fake None result or LIVE startup fence.'},
  {'api': 'NativePaperRiskRepository.commit_entry_async(prepared, record, order, origin, *, deadline_ns) -> EntryCommitted | Stale | CashBudgetRejected',
   'owner': 'same native PAPER work/publisher/backend/physical registry pipeline',
   'contract': 'Proposed typed closed ENTRY work captures actual prepared lease and original actor/final-plan producer identity, record/order/origin canonical originals, same current root/publication/economic/config association BEFORE queue. Parameters are DATA; actual native issuer/registry must authenticate each. No generic callback/private seal alone grants issuance. Store recalculates original dispatch lifecycle and checks complete current SQL/CAS before effects.'},
  {'api': 'Complete actual PAPER native machine: commit_async(admitted: AdmittedEntry, record: DispatchRecord, *, deadline_ns: int) -> RiskCode | None',
   'owner': 'new concrete PAPER machine/journal receiver (proposed paper_order_records.py)',
   'contract': 'EXISTING generic AsyncNativeOrderMachinePort signature, no Engine protocol change. Exact genuine PAPER admission/actor/Task/SAME Writer/root/plan producer. Capture original CREATED E2 with registered exec.settle_window_ms and actual available read context, never invented zero. Internally await actual ENTRY FULL then consume exact one-use CURRENT receipt on SAME original Task before None. Engine never calls commit again.'},
 ],
 'closed_issuance_roles': {
  'prepared': 'Original RiskEngine/native PAPER admission owns intent/retained answer/receipt/lease; a data hash is not prepared custody.',
  'plan': 'Actual original Engine final plan invocation/retained plan producer owns exact approval/spec/facts/request/record under same Task/fullScope. Use original planner/models and canonical native-plan-origin.v1. PaperRiskEvent parser verifies DATA only. NativeMarketPlans is concrete Durable and cannot be aliased; a genuine PAPER plan owner is required.',
  'work': 'Actual native PAPER repository issues distinct ENTRY work in its existing registry, immutable captured owner/root/config/Clock/controller/lease/record/order/origin. Same original retained worker/publisher; no new pool, caller Boolean or work-shaped shell.',
  'full': 'Original trusted PaperRepository/backend verifies exact owner/work/backend/Writer joins before any SQL, current verified risk/economic/config predecessor and all original reducers/complete event bindings inside original transaction. Never core.db or cross-DB atomicity.',
  'physical': 'Immutable actual Store-issued successful FULL receipt registered immediately AFTER original transaction exit, authenticated independently of observer/close/deadline. Financial/risk memory/digest finalization always accounts genuine FULL and retains latest restrictive clock/market siblings. No mutable result-pointer proof.',
  'current_return': 'Original Task one-use logical receipt consumption requires actual completed work/registered FULL/actual accounted root/current configuration generation/Clock/deadline/actor/plan identities. Canceled/expired/closed/changed result is never ENTRY/send success, even when physically committed.',
  'machine': 'Existing PaperRiskPublication.machine is verified replay DATA, not a complete native service port. A complete genuine journal/machine receiver must implement original read/recovery/TX2/O2/outcome contracts before an actual Engine/default claim. No partial fake machine or Memory fallback.',
 },
 'explicit_unknown_unit_gap': {
  'cause': 'Existing PaperRiskEvent carries one risk_json STEP. Original _prepare_book_step enforces revision+1; unknown decision plus DISPATCH is TWO original successors, not one rewritable delta.',
  'second_append_guard': 'publish_pending checks SQL current parent equals original verified self._publication; blindly appending a second event in same transaction without a closed pending batch fails PAPER_NATIVE_VERIFIED_HEAD_REQUIRED. Do not mutate installed graph before FULL or serialize a ROOT per event.',
  'if_required': 'A separately claimed closed original Writer-owned pending-entry batch must validate/append two existing18-key events using a private local provisional cursor and original strict step/machine/evidence algorithms; actual installed replay/root updated only after true FULL. No generic supplied predecessor/cache, no weakening publish_pending, no copied algorithm. Any helper extraction must satisfy actual H1-H5/move preconditions before source.',
  'disposition': 'Root decides whether general unknown-unit public preparation must ship with first Engine retained-known path. It is NOT silently implemented or accepted by this proposal.',
 },
 'named_node_lease_proposal_before_code': {
  'new': ['src/trader/risk/paper_prepared.py', 'src/trader/sys/service/paper_entry.py', 'src/trader/sys/service/paper_order_records.py only genuinely implemented ports; no shell'],
  'existing_additive': ['risk/engine.py new prepare_paper_entry using unchanged _retained_entry_root; existing LIVE prepare_entry body remains exact', 'risk/native_paper.py ENTRY WorkKind/capture/calculation/commit_entry_async and typed physical/result registry additions', 'store/repos/paper.py _publish_native_decision ENTRY branch or additive fixed native publisher helper within same trusted backend, original callback/origin registration preserved', 'risk/paper_config.py exact current native executable check adaptation for actual retained entry (must not fabricate PreparedDecision to satisfy current check_executable)', 'sys/service/paper_runtime.py existing retained publish/result/physical retirement dispatch for exact new closed ENTRY kind', 'store/repos/paper_risk.py existing18-key event/machine/replay unchanged for retained one-step path; unknown-unit batch only after separate exact Root scope'],
  'not_this_batch': ['S9 producer/state-events (E11)', 'runtime_inputs/default factory (Root)', 'venue context/waiter remap or post-GR1 financial math (Root separate ownership)', 'LIVE PreparedEntry/NativeEntryAdmission guards, Domain engine protocol, CORE financial ledger, SafeBox/signing'],
  'sequence': 'Current read-only only. E11 actual S9/native_paper checkpoint must be preserved/ordinary-integrated and overlapping named nodes released before any writer; current source2ef SYSTEM remains frozen/unchanged.',
 },
 'positive_recipe_and_required_controls': [
  'Real original paper.db/Core owners, actual observed NativePaperRuntime, original governed ACTIVE config/fees, actual calibrated clock/current source and E11 true S9/state publication. No invented RESTORED/ledger/approval/context.',
  'Actual original Intake/RiskEngine evaluate+recheck -> genuine native retained receipt/context/H1 PENDING; new native PAPER prepare reuses original retained-root revalidation under actual admission Task. Assert exact backend/Writer/current root/config/Clock and original seal/answer, not DTO shape.',
  'Actual original Engine planner invocation and real PAPER capability/spec/facts -> final real PRIMARY request/record and same Task issued origin. Real complete PAPER machine supplies original CREATED E2 and internally publishes ENTRY FULL/consumes current receipt. Assert same paper.db audit/outbox lineage, original H1 DISPATCHED, exact dispatch/E2/origin, no core dispatch/reservation borrow.',
  'Cancel/expiry/config change AFTER actual FULL: deny logical success/send; actual risk root/digest and persisted ENTRY accounted after physical retirement with latest restrictive clock/market preserved. Cancel before effect: no fake FULL/receipt. Keep original deadlines and functional30s setup/writes.',
  'Unissued/copied/foreign Task/prepared/actor/backend/Writer/Clock/root/plan/origin/changed request/changed approved quantity; substituted descriptor getter0 before binding; no Writer/effect before exact custody. Match every prior/context/source/config association, not only hashes.',
  'Actual duplicate/restart replays exact existing ENTRY and original CREATED/SENT/UNKNOWN/O2 policy; no reissue/restamp/send renewal. Every newly created PRIMARY including future TWAP slice carries own original final origin. Full TWAP/native JOURNAL/TX2/O2 adapters remain separate obligations until actually implemented/tested.',
  'A full ExecEngine positive is NOT yet runnable solely from existing published risk DATA: complete genuine PAPER machine/journal/final-plan owner is an actual prerequisite. Do not replace them with fake Engine/Memory adapters merely to produce a test pass.',
 ],
 'status': 'READONLY proposal complete; no tracked source/test/HANDOFF/native changes, no authority/API delivered, all actual implementation and acceptance OPEN.',
}
path = q / 'PAPER_ENTRY_TX1_CLOSED_CONTRACT_PROPOSAL.json'
path.write_text(json.dumps(r, indent=2) + '\n', encoding='utf-8')
print(hashlib.sha256(path.read_bytes()).hexdigest())
