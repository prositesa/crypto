from __future__ import annotations

import ast
import hashlib
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

Q = Path(__file__).parent
W = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-reconciliation-runtime')
HEAD = 'd36a25aae14cc81960b0450bdd8f75679f730cf1'


def data(path: str) -> bytes:
    return subprocess.check_output(['git', 'show', HEAD + ':' + path], cwd=W)


def fields(path: str, name: str) -> list[str]:
    tree = ast.parse(data(path).decode('utf-8'))
    kind = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == name)
    return [n.target.id for n in kind.body if isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name)]


store = 'src/trader/store/repos/recon_runtime.py'
old_b2 = fields(store, 'NativeTradeFillCloseData')
assert old_b2 == ['previous', 'image', 'before', 'after', 'fills', 'evidence', 'effects', 'source', 'parent_algo_key', 'references']
cause = Q / 'HISTORICAL_NATIVE_CAUSE_014B.json'
packet = {
    'grade': 'PRE_SOURCE_CLOSED_API_PROPOSAL_AFTER_ACTUAL_NATIVE_CAUSE_NO_SOURCE_RELEASE_INFERRED',
    'utc': datetime.now(timezone.utc).isoformat(), 'source_carrier': HEAD, 'owner': 'recon_takeover / SAME156',
    'measured_cause': {'path': str(cause), 'sha256': hashlib.sha256(cause.read_bytes()).hexdigest()},
    'goal': 'Adopt an original reducing fill already financially committed in a prior actual FULL into its actual current Cover once, under a genuine complete current Source pass, without applying its money again or weakening Protection.',
    'scope_files_and_exact_nodes': {
        'src/trader/store/repos/execution.py': {
            'modify': ['_OwnershipHistory (append DATA-only system query causes)', '_ownership_history (capture actual prior tuple around existing unchanged SYSTEM projection call, cache construction only)'],
            'add': ['OwnershipSystemQueryCause', 'IntentRepository._system_query_history_pending', 'defining EOF finite original-method/type census for this getter'],
            'preserve_exact': ['_ownership_order_projection and all original PRIMARY/SYSTEM grammar/helper bodies', '_validate_native_system_query_projection_pending and its original11helpers/4codecs/capsule', 'OwnershipSnapshot existing shape/return ABI', '_ownership_history two-item return and all original position/economic validation'],
        },
        store: {
            'modify': ['NativeReconInventory (append default empty historical DATA tuple)', 'NativeReconRepository._inventory_pending actual same-Writer census acquisition', 'existing close-pending/source-boundary dispatch branches for distinct new history format only'],
            'add': ['NativeTradeFillHistoricalReference', 'NativeTradeFillHistoryCloseData', 'NativeReconRepository._trade_fill_history_references_pending', 'NativeReconRepository._trade_fill_history_checkpoint_pending', 'closed manual history reference/data encode/decode and original historical/current FULL binding helpers'],
            'preserve_exact': ['existing NativeTradeFillCloseData B2 ten fields/format', 'existing nil-fill B1', 'existing full-pass five-field format', 'all existing current B2 marker/financial/owner/callback guards'],
        },
        'src/trader/sys/service/recon_runtime.py': {
            'modify': ['_capture_native_system_trade_fills', '_validate_native_system_trade_fills', '_capture_native_close_contexts', '_validate_native_close_context', 'owned current close write/receipt/replay/restore branches only where new history type must be dispatched'],
            'add': ['_NativeHistoricalSystemTradeFill and separate historical tuple on private _NativeCloseContext (defaultempty)', '_capture_native_historical_system_trade_fills', '_validate_native_historical_system_trade_fills', 'exact current-source versus immutable-prior-cause validation and defining original method capture entries'],
            'preserve': ['actual current Task/Source/read/boot/Clock/root/account/all-selected/Guard scope', 'one sorted Cover lock and one retained original completion/FULL/final install/retire', 'original live reducer once and all effects/debt'],
        },
        'tests/unit/store/test_native_system_trade_fill_close_history.py': 'NEW whole typed/native Store protocol controls; no fake Source owner or detached DATA positive',
        'tests/unit/service/test_native_system_query_receiver.py': 'Existing failed historical selector retained as genuine first functional control; only specifically required new guarded variants after Root scope, all old14 bodies preserved',
    },
    'closed_data_types': {
        'OwnershipSystemQueryCause': [
            ['book', 'RiskBook'], ['client_id', 'str'], ['before', 'OrderRow'],
            ['before_sequence', 'int'], ['before_economic_sequence', 'int'], ['after', 'OrderRow'],
            ['query_sequence', 'int'], ['query_row_hash', 'str'],
        ],
        'NativeTradeFillHistoricalReference': [
            ['dispatch_key', 'DispatchKey'], ['fill_key', 'tuple[str,str,str,str]'],
            ['history', 'OwnershipSystemQueryCause'], ['event_sequence', 'int'],
            ['fill_sequence', 'int'], ['snapshot_sequence', 'int'], ['reception_sequence', 'int'],
            ['first_full_marker_sequence', 'int'], ['first_full_marker_row_hash', 'str'],
        ],
        'NativeTradeFillHistoryCloseData': old_b2 + ['historical_references'],
        'old_B2_current_references_type': 'tuple[NativeTradeFillReference,...] exact unchanged',
        'new_historical_references_type': 'tuple[NativeTradeFillHistoricalReference,...], nonempty; no duplicate/ambiguous/native-scope alias',
        'format': 'trader.native-trade-fill-close.history.v1 (distinct closed tag, no v1/v2 field addition)',
        'inventory_field': 'NativeReconInventory.system_query_history: tuple[OwnershipSystemQueryCause,...] = () inside the original actual NativeLocalCensus; DATA only',
    },
    'new_original_getter_signature': 'IntentRepository._system_query_history_pending(self, writer:WriterConnection, book:RiskBook, through_sequence:int) -> tuple[OwnershipSystemQueryCause,...]',
    'strict_codec_and_definition_contract': 'Exact original classes/types and closed field lists only. Strict builtin integer/nonbool finite SQL Count for sequence fields (positive records, authenticated zero cut allowed), lowercase64hex row hashes, original OrderRow/DispatchKey/FillRow/evidence codecs/enum values and Decimal lexemes. No generic dataclass asdict/plain codec or caller callback. Freeze new defining class constructors/field/hash/eq surfaces and function/code/globals before constructor, getter, equality or registry use; no consumer first-import current-class capture.',
    'producer_and_cost_contract': [
        'Capture only after the existing original SYSTEM QUERY grammar succeeds, with exact prior=(row,sequence,economic_sequence) from the original projections map BEFORE it is overwritten; after row/sequence from the resulting projection. Never reconstruct an old before row from current fields or accept a caller prior tuple as authority.',
        'Retain only actual cumulative-increase QUERY causes (at least one original new physical fill). Count is therefore bounded by actual audited reducing fill records, rather than zero-delta polling. Reuse SAME existing verified incremental history cache, pop-before-advance/invalidation and actual audit row hash; no second audit scan/new cache, schema, pool or queryset rewrite.',
        'Getter is actual original Writer/FULL/owner-only. Existing native ownership snapshot must already have qualified the same book/cut; missing/unverified cache is UNKNOWN/refusal, while authenticated no-history tuple is legitimate DATA empty. through_sequence comes from actual census audit head and carries no permission.',
        'Native census reads the getter in the original same Writer turn after ownership_snapshot. Source captures its immutable result under the actual physical observation, not from a caller DTO. Actual defining getter/type/function identities are frozen at producer module completion before binding or field reads.',
        'Production-scale real-clock read/retention cost remains a required affected check. No unmeasured latency/memory acceptance or new timeout/policy default is claimed.',
    ],
    'physical_proof_and_original_reducer_contract': [
        'Source selects only old actual OWN reducing fills in its complete current packet and actual native inventory that are absent from this original TradeRecord.fill_ids, match an actual original selected SYSTEM record and same current Cover/trade_ref/opposite entry side/Scope/key/family/opaque IDs, and possess exactly one qualified old query cause. Unsupported/missing/ambiguous contexts remain held.',
        'Current Source Task, full current read/reception, original owned cut, boot/Clock/root/account, complete order/fill/Guard/working obligations and current actual selected tuple remain the ONLY admission to preparation. No old hash/report subset/history object grants Source permission.',
        'Inside actual publishing Writer FULL, reuse unchanged defining _validate_native_system_query_projection_pending on actual old query payload/after row and original folded before tuple, revalidate all original V2 snapshot/request/dispatch/event/fill/effect/outbox/audit-owner joins. NativeV1 or absent original Engine/boot provenance stays held.',
        'Derive old fill, event, query+1 snapshot, first subsequent old full marker and its exact audit row hash from actual immutable rows. Verify original old financial-before/after linkage through original financial publication records, including legitimate unchanged head for zero-lifecycle SYSTEM. A matching hash alone or marker after a different interval is insufficient.',
        'Authenticate original reception via existing closed reception grammar/note and same genuine boot; historical first time remains its original value. Current evidence is an actual new packet observation, never a restamped old first fill or donated epoch.',
        'Fresh new references keep exact B2 current-FULL equality. Historical references require their separate completed earlier first-FULL. The new source/close record and final image still bind the genuine CURRENT first subsequent FULL and financial/current-query effects; old full5 and current B2 are untouched.',
        'Assemble old+new unapplied original VenueFill identities in their original order once, pass one TradeFillEvidence to the unchanged original live trade_step, then original flat/all-obligation evidence. Protection ledger_quantity remains zero only when original moved.open_quantity is actually zero; its guard stays exact.',
        'Old history is used only for Cover state adoption; never insert old FillRow again or pass it to the new OMS financial fill plan. Preserve actual old monetary row/cause and final current financial root, no duplicate PnL/commission or invented successor.',
        'All read/codec/causal validators run before first effect. Same real sorted parent locks, beforeimage CAS, retained Source completion through actual COMMIT, one composed final installation and honest retirement/cancel/rollback/unknown debt remain unchanged. New history pending replay revalidates original historical and current intervals independently; no restart/newboot authority is invented.',
    ],
    'current_zero_delta_and_multiple_record_limit': 'No new query/GET or terminal-record permission. A zero-delta or different-record path is usable only if the EXISTING original Source comparator/current producer actually issued its complete selected context and every historical/current Cover binding is verified. Genuine extra positive controls are required before claiming those paths accepted; unsupported legacy/foreign-boot/missing-current-context cases stay OPEN/held.',
    'validation_scope': [
        'Actual failed historical014b selector FIRST after coherent source/currentPG and integrated review. Its current positive setup/partial FULL remain the causal base; no guessed refusal oracle or manual prepared context.',
        'Meaningful native Store controls use original actual Writer/query supplier and original finite grammar, with isolated bad before/query/snapshot/old marker/reception/current-source/Scope/trade_ref/side/duplicate/already-adopted defects; exact independent guard or causal oracle, no generic earlier refusal masking.',
        'Actual Source rollback/cancel/stale root/cover CAS/current capture/ambiguous old cause controls at permitted source boundaries; no clearing retained unknown effects or sticky observer debt.',
        'Whole old-node/module inverses, actual primitive/class/codec names and parameter selectors, defining-method guard before getter, architecture/grants, real-clock production-sized history check, focused static/defaultPG, ONE integrated review and Root-only authoritative native dispatch. No blind prior14 replay; explicitly qualify affected callee/input scope.',
    ],
    'excluded': ['Protection/Domain/OMS edits', 'old B1/B2/full5 codec change', 'DB schema/new pool/cache or caller-ready flags', 'invented old Source ReadSet membership/Origin/Task/boot/clock/deadline', 'phase/default/whole historical acceptance from the first mixed-case pass'],
    'status': 'PROPOSAL_ONLY_NO_PRODUCT_OR_NEW_TEST_EDITS; exact Root source lease and own branch claim required before implementation',
}
out = Q / 'HISTORICAL_SOURCE_CLOSED_API_PROPOSAL.json'
out.write_text(json.dumps(packet, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'path': str(out), 'sha256': hashlib.sha256(out.read_bytes()).hexdigest()}, indent=2))
