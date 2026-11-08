from __future__ import annotations

import ast
import hashlib
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

Q = Path(__file__).parent
W = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-reconciliation-runtime')


def git(*args: str) -> bytes:
    return subprocess.check_output(['git', *args], cwd=W)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


head = git('rev-parse', 'HEAD').decode().strip()
path = 'tests/unit/service/test_native_system_query_receiver.py'
source = git('show', head + ':' + path)
assert sha(source) == '7994572d27d0d95f4ca50fe03f425d1eed77efc0df46eaf1f2f91914747ee6cc'
tree = ast.parse(source.decode('utf-8'))
baseline = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'test_actual_source_system_trade_fill_close_physical_custody')
selector = path + '::test_actual_source_close_adopts_system_fills_from_two_physical_full_intervals_once'
packet = {
    'grade': 'PRE_SOURCE_TEST_ONLY_CAUSAL_PROPOSAL_NO_IMPLEMENTATION_OR_NATIVE',
    'utc': datetime.now(timezone.utc).isoformat(), 'source_head': head,
    'owner': 'recon_takeover / SAME PR156', 'file': path,
    'whole_existing_test_module_sha256': sha(source),
    'existing_genuine_custody_node_AST_sha256': sha(ast.dump(baseline, include_attributes=False).encode('utf-8')),
    'requested_test_scope': 'APPEND exactly one new top-level test and only needed imports; all existing test/helper bodies and old whole module AST prefix remain exact after import inverse. No production changes, helper moves or new fixture authority.',
    'selector': selector, 'cases': 1, 'reserved_request_parameter': False,
    'reuse': [
        'Original _historical_system_receiver and genuine _seed_native_primary_history/_reopen_native_source_history from already qualified NONE, same SQLite/Clock/kernel boot and real native MarketPlans/Engine TX1/TX2.',
        'Same actual owner.start/bind, original owned Clock probe and inputs.start_execution; actual Source and original concrete Binance/SafeBox read/parser/OMS/financial/FULL route.',
        'Same original first PRIMARY QUERY/FILL and second first-Cover pass; actual Desk.emergency(CloseRole.KILL) emits original reducing SYSTEM close request.',
        'Existing exact SignedVenueClient.write observation-loss seam occurs only after original physical TX2, leaving genuine SENT/UNKNOWN rather than relabelled NOT_SENT.',
    ],
    'declared_external_peer_facts_only': [
        'Reuse actual original SYSTEM request quantity Q, side, opaque order ID/client ID, Scope/key/family/price and genuine native original reception; no fabricated request/dispatch/owner/PlanOrigin/TradeRow/cover.',
        'First reducing packet: quantity Q/2 strictly between zero and Q, SYSTEM PARTIALLY_FILLED with cumulative Q/2, origQty Q, coherent ALL_ORDERS and OPEN_ORDERS containing that original SYSTEM row, genuine original USER_TRADES fill identity2002 and nonflat signed position of remaining Q/2.',
        'Second reducing packet: same original SYSTEM row FILLED cumulative Q, OPEN_ORDERS empty, user trades retain original fill2002 plus distinct actual second fill2003 with remaining Q/2, explicit position zero. Preserve original PRIMARY row/fill in the complete packet.',
        'Use declared nonzero realized-PnL and commission facts on the two genuine fills; retain each original timestamp/reception/scope and do not restamp the first fill in the later packet.',
    ],
    'actual_physical_sequence_and_oracles': [
        'Call original recon.full for the partial/nonflat packet. It must complete through original actual Writer/FULL and return a real pass. No claim of closure on a nonflat position.',
        'Read actual native FillRow/audit event/order QUERY/V2 snapshot and first subsequent original five-field FULL marker inside the original Writer; retain first fill audit sequence/hash, financial root/ledger and original actual Cover.fill_ids/reduced_quantity as observed data.',
        'Only after that first physical FULL has exited, supply final complete peer packet and call original recon.full again. No outer transaction around both, direct SQL mutation, audit forgery, reducer invocation or historical membership donation.',
        'Functional oracle requires genuine original Cover eventually CLOSED by original policy/FSM with reduced_quantity Q, both original reducing fill identities adopted exactly once, original first-fill/protection deadline unchanged and no current parent/lock/job debt silently cleared.',
        'First fill physical/audit identity remains unchanged, exactly two unique reducing fills exist and their exact original financial causes are applied once; verify real financial/account/book/root linkage across both actual FULL intervals rather than equating row count to money or permission.',
        'Retain both actual distinct first-subsequent FULL markers and ordering oldfill<oldQUERY<oldFULL<laterQUERY/current-source/newfill-close/finalFULL as actually emitted; do not invent chronology if original source differs. Failure preserves actual rows, exact first guard/exception and ordinary resource retirement.',
    ],
    'accepts_legitimate_alternative': 'If the unchanged original policy already adopts first partial fill into the actual Cover in the first FULL, record it rather than insisting on zero reduction; final once-only identity/money/closure oracles remain. No preselected historical-code remedy.',
    'diagnostic_rule': 'No guessed error string. Actual positive setup/first FULL must pass before attributing later failure. If original safe hold yields no closed trade, retain actual status and original guards; assert functional requirement without weakening the current refusal.',
    'budgets_and_resources': 'Original 30s publication/physical budget and shared functional journal wait stay unchanged; ordinary owner/recon/Writer cleanup. Root-only official one-case router/native dispatch after current static qualification/resource release.',
    'not_authorized_by_this_proposal': [
        'No historical producer, closed codec, audit receipt API, cache, schema, Domain/OMS/Protection or Source/Store guard edit.',
        'No relaxation of existing B2 first-subsequent-FULL checks or original five-field marker.',
        'No old Source ReadSet membership from a pass hash, report subset, detached before-row, class shape or generic callback.',
        'No replay of already qualified NONE/schema11/fault2 or other completed scopes.',
        'No default/Source-ready/PAPER factory/whole phase claim from the new control.',
    ],
    'known_essential_production_seam_only_after_actual_cause': 'Original _ownership_history/_ownership_order_projection already validates the historical query predecessor while folding real audit, but returns no historical before-row receipt. Any future exact historical branch/API requires a separate source release; do not select a cache/scan/donated tuple here.',
    'status': 'TEST_ONLY_PROPOSAL_PENDING_ROOT_RELEASE; no tracked code/test/HANDOFF edit and no native run by author.',
}
out = Q / 'HISTORICAL_TWO_FULL_CAUSAL_TEST_PROPOSAL.json'
out.write_text(json.dumps(packet, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'path': str(out), 'sha256': sha(out.read_bytes())}, indent=2))
