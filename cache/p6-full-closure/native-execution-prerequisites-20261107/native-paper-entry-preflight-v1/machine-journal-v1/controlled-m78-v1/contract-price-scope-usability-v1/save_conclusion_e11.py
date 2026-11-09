from __future__ import annotations

import ast
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
Q = Path(__file__).parent
SOURCE = '773b8c329743dedbcea861eb483c9149f09c4fe3'

def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()

def anchor(path: str, start: int, end: int, *, source: bool = False) -> dict[str, object]:
    data = (
        subprocess.run(['git', 'show', f'{SOURCE}:{path}'], cwd=ROOT, check=True, capture_output=True).stdout
        if source else (ROOT / path).read_bytes()
    )
    lines = data.decode('utf-8-sig').splitlines()
    if not (1 <= start <= end <= len(lines)):
        raise ValueError((path, start, end, len(lines)))
    return {
        'path': str(ROOT / path) if not source else path,
        'source_commit': SOURCE if source else None,
        'sha256': digest(data),
        'start_line': start,
        'end_line': end,
        'lines': [{'line': n, 'text': lines[n-1]} for n in range(start, end+1)],
    }

def node_anchor(path: str, name: str) -> dict[str, object]:
    data = subprocess.run(['git', 'show', f'{SOURCE}:{path}'], cwd=ROOT, check=True, capture_output=True).stdout
    tree = ast.parse(data.decode('utf-8-sig'))
    matches = [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and n.name == name]
    if len(matches) != 1:
        raise ValueError((path, name, len(matches)))
    node = matches[0]
    assert node.end_lineno is not None
    return anchor(path, node.lineno, node.end_lineno, source=True)

proposal = Q.parent / 'CLOSED_1M_NATIVE_CONTRACT_PRICE_LEAF_PROPOSAL.json'
primary = {
    'precedence': anchor('docs/spec/RULES-PRECEDENCE.md', 1, 6),
    'master_actual_data': anchor('docs/spec/master-prompt.md', 222, 223),
    'master_no_lookahead': anchor('docs/spec/master-prompt.md', 228, 232),
    'p4_stage_a': anchor('.cache/p4-design/PLAN.md', 245, 253),
    'p4_series_gates': anchor('.cache/p4-design/PLAN.md', 759, 780),
    'user_forming_pattern': anchor('docs/spec/readme-answers.md', 161, 161),
    'p5_live_structure': anchor('.cache/p5-design/PLAN.md', 956, 964),
    'p5_matching': anchor('.cache/p5-design/PLAN.md', 966, 985),
    'p5_gap_replay': anchor('.cache/p5-design/PLAN.md', 987, 994),
    'p5_phase13_boundary': anchor('.cache/p5-design/PLAN.md', 1863, 1868),
}
source_anchors = {
    'default_mark_age': anchor('src/trader/config/keys.py', 819, 827, source=True),
    'paper_age_mapping': anchor('src/trader/sys/service/paper_financial_source.py', 294, 299, source=True),
    'paper_settings_age_consumption': anchor('src/trader/adapters/paper/venue.py', 596, 612, source=True),
    'paper_market': node_anchor('src/trader/adapters/paper/market.py', 'observation'),
    'paper_contract_data': anchor('src/trader_domain/paper_ports.py', 398, 408, source=True),
    'raw_kline_model': node_anchor('src/trader_domain/market_ports.py', 'KlineEvent'),
    'raw_kline_parser': node_anchor('src/trader/adapters/binance/parse_stream.py', '_kline_event'),
    'original_receipt': node_anchor('src/trader/marketdata/state.py', 'Receipt'),
    'original_kline_handler': node_anchor('src/trader/marketdata/state.py', 'apply_kline'),
    'candle_contract': anchor('src/trader/marketdata/candle_store.py', 1, 24, source=True),
    'forming_accessor_warning': node_anchor('src/trader/marketdata/candle_store.py', 'forming'),
    'raw_kline_application': node_anchor('src/trader/marketdata/candle_store.py', 'on_kline'),
    'forming_is_separate': node_anchor('src/trader/marketdata/candle_store.py', '_note_forming'),
    'closed_only_series_operation': node_anchor('src/trader/marketdata/candle_store.py', '_take_closed'),
    'closed_series_projection': node_anchor('src/trader/admin/ctl/market_source.py', '_series'),
    'original_price_protect': anchor('src/trader_domain/venue_core.py', 1195, 1201, source=True),
}
evidence = {'primary': primary, 'source': source_anchors}
(Q / 'PRIMARY_LOCAL_ANCHORS.json').write_text(json.dumps(evidence, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
result = {
    'status': 'READONLY_SCOPE_AND_USABILITY_CONCLUSION; source lease candidate only; no product/test/plan/native changes',
    'reviewer': '/root/e11_takeover',
    'source_pin': SOURCE,
    'proposal_path': str(proposal),
    'proposal_sha256': digest(proposal.read_bytes()),
    'evidence_path': str(Q / 'PRIMARY_LOCAL_ANCHORS.json'),
    'evidence_sha256': digest((Q / 'PRIMARY_LOCAL_ANCHORS.json').read_bytes()),
    'effective_plan_hashes': {
        'p5': primary['p5_live_structure']['sha256'],
        'p4': primary['p4_stage_a']['sha256'],
        'master': primary['master_actual_data']['sha256'],
    },
    'conclusion': {
        'disposition': 'PROPOSE_BOUNDED_EXISTING_KLINE_CLOSE_SCALAR; no binding blanket prohibition found',
        'explicit_rules': [
            'Master M73 requires actual supplied market data. M75 prohibits look-ahead; M76 requires Paper as close as possible to live execution.',
            'P4 StageA and its Series gates explicitly consume closed bars only. Forming bars must never enter decision/indicator/ATR/volatility/pattern series.',
            'readme161 forbids entry on a forming pattern. It does not say that an existing raw kline event price scalar cannot be observed by the Paper execution model.',
            'P5:961 literally lists closed1m klines in Paper composition; P5:988 uses1m contract-price klines for outage replay. Neither passage explicitly declares all live contract-price scalar publications must await a bar close.',
            'P5:975 and HO13-03 reserve aggTrade/trade-tape/queue-model additions for Phase13. Those remain excluded.',
        ],
        'interpretation_clearly_labelled': 'Using the reported close-so-far price from the ALREADY decoded original1m KlineEvent as a separately owned current contract-price DATA scalar is a bounded completion of the existing PaperContractPrint/priceProtect input. It is not using a forming bar as a closed decision input, deriving a strategy/pattern, subscribing a trade tape, or claiming an individual trade/queue position. This is an implementation-scope inference from the exact clauses, not a new quoted user decision or an existing source/native acceptance.',
        'root_provisional_scope': 'The prior proposal forming exclusion and Root prior lease limitation were provisional implementation scope, expressly not a user policy. A new precise source lease must replace that proposal restriction before implementation. No plan was edited here.',
        'not_allowed_shortcuts': [
            'Do not call CandleStore.forming as a strategy/StageA/indicator input or insert/update it in closed/aggregate series; its existing accessor warns no decision may read it.',
            'Do not call an x=False bar closed, reuse its high/low/volume/OHLC in any closed decision path, or use its future scheduled bar close_time_ms as the price event time.',
            'Do not substitute mark, midpoint, historical/REST candle, locally stamped now, changed age budget, or a caller-donated DTO/handler as a live contract print.',
            'Do not add aggTrade, new subscription/feed/API, queue matching, different fill/stop/fee/risk math, or any ENTRY/readiness/authority grant.',
        ],
    },
    'usability': {
        'registered_default_max_age_ms': 4000,
        'same_original_limit_checks_mark_top_and_contract': True,
        'closed_minute_only_ideal_upper_fresh_window_seconds': 4,
        'closed_minute_only_ideal_unavailable_seconds_per_minute': 56,
        'calculation': 'One newly accepted close per60s, retained ORIGINAL reception timestamp, max age4s: at most4/60 fresh, approximately56/60 stale. This is source/arithmetic, not measured exchange cadence or availability/performance acceptance. Actual delays, repairs, silence or other guard failures can make availability worse.',
        'effect': 'PaperMarket.observation unconditionally requires a current original contract publication before building MarketFrame, even when an individual priceProtect flag is false. Closed-only is therefore a real live Paper matching usability/acceptance debt, not merely optional chart freshness.',
        'if_closed_only_is_selected': 'It may remain an honestly labelled closed1m-only degraded producer/reference step, but cannot be called a generally usable current-price implementation. Preserve refusal between closes; do not widen max_age or renew timestamps.',
        'forming_scalar_limits': 'An existing raw event close can improve live granularity only when genuine updates arrive. Quiet/missing/regressed/foreign/source-invalid updates still fail the unchanged4s freshness and source lineage checks. No guaranteed250ms/native availability claim is made.',
    },
    'minimum_next_source_lease_scope': [
        'Keep the existing original raw1m decoder, listing/key validation, actual StreamFrame->Receipt capture, and closed/forming Candle validation. Only a genuinely accepted bound producer invocation may publish the scalar.',
        'Retain separately the scalar price, original KlineEvent.event_ms and exact original received_mono_ns/received_utc_ns, scoped to the same native Source/Hub/stream lifetime/Clock/key. Preserve original event flag for provenance; do not use bar close time as event time.',
        'Publish both accepted live x=False and x=True close scalars with correct event/reception ordering; do not require a new closed-series insertion to refresh this separate scalar. Existing closed/aggregate/history/StageA paths stay exact.',
        'Do not treat StateStore.apply_kline APPLIED as handler acceptance: it also returns APPLIED when the handler is absent. Likewise _note_forming and _series currently carry no raw receipt/native scalar completion. Name the actual producer/custody/root join before code.',
        'Expose the scalar through a separately labelled original native publication/consumer, not as another closed Candle/OwnedSeries.candles element or a new decision permission. Current source/canonical-original/lifetime/foreign owner checks must precede all trusted calls.',
        'Keep original PaperMarket observation freshness/future/regression/key/book/top/verdict checks, original VenueCore priceProtect calculation, fill matching and gap replay unchanged.',
    ],
    'minimum_required_actual_controls': [
        'Genuine existing1m peer x=False frame -> original parser/Receipt/handler -> native owned scalar -> original PaperMarket; scalar equals original raw close/event/reception, while closed-series count/hash/StageA inputs remain unchanged.',
        'Later genuine x=True updates scalar and original closed-series operation normally; no duplicate/late/regressed/wrong key/wrong interval/raw foreign DTO/historical repair may mint a fresh current print.',
        'Age beyond original4s, future chronology, source invalidation/foreign bundle/stream lifetime and defining-original/property/Code tampering refuse without donor execution/restamp/fallback.',
        'Original priceProtect spread negative/positive and book matching controls remain unchanged; no forming-OHLC/ATR/trigger-pattern read is introduced. Actual whole acceptance/deployment remain open.',
    ],
    'limits': [
        'READONLY local primary text and frozen source/AST audit only; no module imports, test execution, dynamic foreign source, installs, network acquisition, source edits or native calls.',
        'No new user decision, default, freshness budget or phase-completion claim.',
        'The actual controlled9 quality/setup RED and current native queue remain owned by Root/UID, not diagnosed or repaired by this audit.',
        'No promised performance/availability from existing stream push rate or a favorable peer fixture.',
    ],
    'preparatory_read_limits': [
        'An exploratory .cache/p3-design/PLAN.md path was absent; it is not used as a policy source or inferred empty plan.',
        'A broader ignored-cache filename lookup was stopped by the reviewer without changing files; it is not evidence. Only named actual local files/frozen git objects support this conclusion.',
    ],
}
path = Q / 'SCOPE_AND_USABILITY_CONCLUSION_E11.json'
path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'result': str(path), 'sha256': digest(path.read_bytes()), 'evidence_sha256': result['evidence_sha256'], 'proposal_sha256': result['proposal_sha256']}, indent=2))
