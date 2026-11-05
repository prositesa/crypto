"""Read-only B2 design preflight; no source proposal or executable product code."""
import hashlib
import json
import subprocess
from pathlib import Path

root = Path('C:/Users/NSDAA/CRYPTO')
worktree = root / '.claude/worktrees/bybit-margin-facts'
cache = root / '.cache/p6-full-closure/p5-bybit-position-margin-20261104'
def git(*args, where=root):
    return subprocess.check_output(['git', *args], cwd=where)
def sha(data):
    return hashlib.sha256(data).hexdigest()
inputs = ['.cache/p5-design/PLAN.md', '.cache/mv-design/PLAN.md', '.cache/si-design/PLAN.md', '.cache/fv-design/PLAN.md', 'docs/spec/RULES-PRECEDENCE.md', 'docs/spec/readme-answers.md']
paths = ['src/trader/adapters/bybit/user_stream.py', 'src/trader/adapters/bybit/key_reads.py', 'src/trader/adapters/bybit/recon_reads.py', 'src/trader/adapters/base/gate_read.py', 'src/trader/adapters/base/sbox_verbs.py', 'src/trader/sys/service/app.py', 'src/trader_domain/user_events.py', 'tests/unit/adapters/bybit/test_user_stream.py', 'tests/unit/adapters/bybit/test_signed_reads.py']
report = {
    'status': 'READ_ONLY_PREFLIGHT_COMPLETE; COMPONENT_DESIGN_AVAILABLE; COMPLETE_RUNTIME_GOAL_HELD_ON_REAL_PREREQUISITES',
    'reviewer': '/root/p6_parent_failure_cleanup; no source lease requested or exercised',
    'main': git('rev-parse', 'HEAD').decode().strip(),
    'B2_worktree_head': git('rev-parse', 'HEAD', where=worktree).decode().strip(),
    'plan_hashes': {p: sha((root / p).read_bytes()) for p in inputs},
    'actual_B2_source_and_old_test_pins': {p: sha((worktree / p).read_bytes()) for p in paths},
    'packets': {p: sha((cache / p).read_bytes()) for p in ['SOURCE_READY.json', 'lifecycle-delivery-v2-successor-20261105/SOURCE_READY.json']},
    'timeout_dependency': {'ref': '11923', 'gate_timeouts_sha256': sha(git('show', '11923:src/trader/sys/service/gate_timeouts.py')), 'truth': 'Real Settings/Clock producer with registered HUMAN read_timeout_ms default6000; per-call fresh monotonic deadline. Own bounded evidence not whole RED11923 acceptance; three normalized journal failures remain unresolved.'},
    'effective_scope': ['P5 E9/AM3/AM4 and AM5 sections1/6 own keyless stream/data reads; MV19 uses sbox relay and buffers until start-sequence REST; MV21/E17 owns per-venue actual registry/start/recon composition.', 'MV SafeBox addendum supersedes direct authenticated private sessions. SI4/5/P0 own authenticated transport; SI8 owns approval/UI; SI9 custody migration remains separate. Q-SI3-1/A3 interim vault custody does not permit direct Core exchange signing or fabricated account provenance.', 'FV product grants remain unchanged: this exact existing BYBIT_LINEAR producer does not open new products, permission rows, paid calls or LIVE.'],
    'observed_actual_path': {
        'entry': 'sys/service/__main__.py -> app.production_ports(settings,descriptor,log)',
        'production_ports': 'Creates SystemClock, ExecutionStoreRuntime, BinanceMarketWiring.production, NativeVault and AdminServerFactory. ServicePorts explicitly says no exchange-account composition yet.',
        'Bybit_constructors': 'src production search finds BybitUserStream/BybitKeyReads/BybitReconReads definitions only; construction is in tests. No Bybit service factory or VenueRegistry exists in current source.',
        'transport': 'sbox_verbs.LinkOpener is Protocol, StreamLink only frames supplied asyncio streams. No actual source implementation of LinkOpener.open found. sbox_client.SignedVenueClient is gate.write-specific, not an authenticated generic read/stream opener; cannot reuse by relabeling.',
        'same_account_gap': 'ReadRequest/stream.attach carry venue/segment, not account identity. Sharing an arbitrary injected GateReader and StreamHub is not proof they use the same activated account/key. Need actual sbox account generation/routing owner and key/account-change invalidation; do not add favourable caller account string.'
    },
    'one_concrete_goal': 'Publish a BYBIT_LINEAR position AccountEvent only after native factory-bound same-account account/info read made after dequeue with fresh GateTimeouts deadline; validate original delivery token after await, then normalize actual mode while preserving EventStamp/order/dedupe and genuine separate wallet events. Deliver through an actual service-owned per-venue consumer, with account generation/close/cancellation ownership. This is one composed DATA producer, not trading permission.',
    'design_constraints': [
        'Wrap actual RelayedUserStream.events iteration, capture delivery_token immediately after anext returns BEFORE any await or deadline/read work. Capture no token after await; do not relabel an old buffered event.',
        'Read only for position AccountEvent via actual BybitKeyReads.margin_facts using factory-bound reader. No constructor mode/facts cache. Native factory must bind same Clock to GateTimeouts, hub, relay and SboxGateReader; generate read deadline each call from actual Settings. Do not hardcode6000 or substitute account_max_age/report age.',
        'After read completes validate original token and deadline against same Clock immediately before yield. Late result must never acquire positive margin mode; do not yield stale event with fabricated favourable replacement. Preserve existing stream state transitions/queued event order; deciding stale suppression/hold needs actual consuming recon semantics, not a silent adapter drop.',
        'Preserve cancellation propagation and close ownership; generator finally must close/reap owned inner generator/task without swallowing CancelledError. Reconnect/GAP/overflow/hub-close/sub-close invalidate before boundary dequeue using lifecycle381.',
        'Known UTA marginMode maps cross/isolated only on accepted current account-info. Missing/unknown/classic/portfolio/malformed/read-refused stays UNKNOWN/refused, never defaults cross.',
        'Existing _wallet_rows genuinely normalizes wallet-topic coin.walletBalance into AccountBalanceUpdate. Keep its separate asset-wallet meaning, original stamp and None unknowns; do not copy asset wallet or positionIM into AccountPositionUpdate.isolated_wallet.',
        'Current official contract does not supply a proven per-position isolated_wallet equivalent. Keep None until an actual authoritative source+semantic mapping exists. Positive isolated margin type can coexist honestly with unknown wallet; that alone is not full B2 isolated-wallet acceptance.'
    ],
    'proposed_lease_only_after_Root_claim': {
        'component_minimum': ['src/trader/adapters/bybit/user_stream.py', 'NEW src/trader/sys/service/bybit_runtime.py', 'NEW tests/unit/service/test_bybit_runtime.py'],
        'read_only_reuse': ['src/trader/adapters/bybit/key_reads.py::BybitKeyReads.margin_facts', 'common lifecycle381', 'GateTimeouts@11923', 'existing _wallet_rows and all old decoder/wire types'],
        'no_key_reads_edit_needed': 'Existing margin_facts already performs fresh signed account/info; do not duplicate parser or SignedReads sequence.',
        'runtime_required_beyond_minimum': ['src/trader/sys/service/app.py (actual factory/lifecycle invocation)', 'genuine authenticated LinkOpener producer and image/account generation binding under existing SI owner', 'actual per-venue registry/start-sequence/account consumer owner (MV21/E17); exact source path must be chosen from that owner, not invented unused module'],
        'blocked_claim': 'Do not code or claim complete runtime using minimum3 files alone. Root must resolve ownership and qualify real prerequisites before granting source lease. No active Root files edited.'
    },
    'test_oracles_after_real_factory_available': [
        'Construct from real Settings+ManualClock and actual factory with native loopback authenticated sbox endpoint (not a facts callback); emit position, suspend actual account/info reply after request observed, assert no event delivered until reply.',
        'Inspect actual gate request deadline equals SAMEClock dequeue-time now+6000ms default; advance SAMEClock and Settings to prove new call refreshes both; expired/late/backward/refused budget never delivers positive mode.',
        'While read suspended enqueue explicit GAP, disconnect/reconnect, implicit overflow, close user/hub/subscription and account/key generation change; complete old reply and prove no stale positive delivery or false fresh recapture.',
        'Queue ordinary events under cap during read: no invalidation/starvation; preserves order and original EventStamp and execution dedupe. Multiple position rows share one event read, no N per-row fan-out.',
        'Accepted actual account/info cross and isolated modes, repeated mode changes, unsupported/missing/classic/portfolio/malformed and gate failures. No stored forever mode, no caller-supplied favourable facts.',
        'Feed real documented wallet-topic coin rows (walletBalance distinct from positionIM/deprecated positionBalance), verify AccountBalanceUpdate carries exact native value/stamp and position isolated_wallet remains unknown; empty/malformed wallet never fabricated.',
        'Original B2 tests and all original Bybit signed/user-stream assertions retained and dispositioned explicitly; common lifecycle old3 AST retained; affected Binance/OKX/common regression only when inputs change. No new original-source missing-API result labeled causal unsafe acceptance.'
    ],
    'size_feasibility': 'No source authored, so exact <=400 cannot honestly be certified. Minimum component estimate source80-140+tests200-260+coordination already280-400 BEFORE missing native opener/account/runtime wiring and any inherited dependency stack. Complete composed runtime likely SIZE_HELD on current prerequisites; must actually count all adds/deletes and retain full tests. Do not partition one incomplete producer to pretend fit. Genuine independent lifecycle/GateTimeout/B2 dependencies can merge first under their own valid gates, then remeasure actual complete goal.',
    'primary_sources': [
        {'url': 'https://bybit-exchange.github.io/docs/v5/websocket/private/position', 'fact': 'tradeMode and positionBalance deprecated; account/info gives mode; positionIM is initial margin, no proven wallet equivalence.'},
        {'url': 'https://bybit-exchange.github.io/docs/v5/account/account-info', 'fact': 'Actual account marginMode source.'},
        {'url': 'https://bybit-exchange.github.io/docs/v5/websocket/private/wallet', 'fact': 'wallet topic reports coin.walletBalance; no subscription snapshot; not per-position wallet.'},
        {'url': 'https://bybit-exchange.github.io/docs/v5/account/wallet-balance', 'fact': 'Coin/account wallet balances and aggregate margin fields, not per-position isolated-wallet proof.'}
    ],
    'execution': 'Read-only project source, git object reads and official public Bybit docs only. No source proposal/code, project imports/tests, Docker/router, API/account/LIVE/paid/credential access. Only this cache preflight and report written.'
}
out = cache / 'POSITIVE_WS_PREFLIGHT_PARENT_CLEANUP_20261105.json'
out.write_text(json.dumps(report, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
print(json.dumps({'report': str(out), 'sha256': sha(out.read_bytes()), 'status': report['status']}))
