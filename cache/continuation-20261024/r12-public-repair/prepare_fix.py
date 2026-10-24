"""Cache-only exact minimal source proposal while root classifies the immutable native baseline."""
import ast
import difflib
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
WT = ROOT / '.claude/worktrees/codex-phase4-integration'
REL = 'src/trader/admin/ctl/risk_wiring.py'
original = (WT / REL).read_bytes()
assert hashlib.sha256(original).hexdigest() == '9799ca8b87f3c2cef01e573977073d759ac56f240dffcd35ecf9b6157f8cb67b'
text = original.decode('utf-8')


def replace(old, new):
    global text
    assert text.count(old) == 1, old
    text = text.replace(old, new)


replace('from collections.abc import AsyncIterator, Callable, Mapping', 'from collections.abc import AsyncIterator, Awaitable, Callable, Mapping')
replace('from trader_domain.market_ports import Waiter', 'from trader_domain.market_ports import MarketRestError, MarketRestFault, Waiter')
replace('        self.depths: dict[InstrumentKey, DepthSample | None] = {}', '        self.depths: dict[InstrumentKey, DepthSample | None] = {}\n        self.public_read_gaps: list[str] = []')
replace('\n\nasync def _bootstrap_market(', '''

async def _optional_public[T](
    inputs: HubRiskInputs, operation: str, read: Awaitable[T]
) -> T | None:
    """Keep declared public failures unknown; never manufacture a verdict or input."""
    try:
        return await read
    except MarketRestError as error:
        # A native local argument refusal is a programming/precondition fault, not an
        # exchange outage. Keep that and unrelated ValueError/TypeError on the exit4 path.
        if error.fault is MarketRestFault.REJECTED and error.http_status is None:
            raise
        inputs.public_read_gaps.append(f"{operation}: {error.fault.value}")
        return None


async def _bootstrap_market(''')
replace('            listing = await rest.fetch_instrument_risk(venue)', '''            listing = await _optional_public(
                inputs, "risk_listing", rest.fetch_instrument_risk(venue)
            )
            if listing is None:
                break''')
replace('    inputs.schedule = await rest.fetch_trading_schedule()', '''    inputs.schedule = await _optional_public(
        inputs, "schedule", rest.fetch_trading_schedule()
    )''')
replace('''            bars = await rest.fetch_klines(
                key.segment,
                key.symbol,
                Timeframe.D1,
                resources.market.history.min_days,
                end_ms=inputs.now() // NS_PER_MS - 1,
            )
            store.add_history(
                key.symbol,
                Timeframe.D1,
                tuple(
                    Candle.from_bar(
                        symbol=key.symbol,
                        timeframe=Timeframe.D1,
                        bar=bar,
                        kind=CandleKind.TRADE,
                        source=CandleSource.REST,
                        closed=True,
                    )
                    for bar in bars.bars
                ),
            )''', '''            bars = await _optional_public(
                inputs,
                "klines",
                rest.fetch_klines(
                    key.segment,
                    key.symbol,
                    Timeframe.D1,
                    resources.market.history.min_days,
                    end_ms=inputs.now() // NS_PER_MS - 1,
                ),
            )
            if bars is not None:
                store.add_history(
                    key.symbol,
                    Timeframe.D1,
                    tuple(
                        Candle.from_bar(
                            symbol=key.symbol,
                            timeframe=Timeframe.D1,
                            bar=bar,
                            kind=CandleKind.TRADE,
                            source=CandleSource.REST,
                            closed=True,
                        )
                        for bar in bars.bars
                    ),
                )''')
replace('''        if snapshot is not None:
            read = await hub.depth_snapshot(key.symbol, 1000)
            inputs.depths[key] = depth_sample(''', '''        if snapshot is not None and snapshot.record.is_trading:
            read = await _optional_public(inputs, "depth", hub.depth_snapshot(key.symbol, 1000))
            if read is None:
                continue
            inputs.depths[key] = depth_sample(''')
replace('            public_data_gaps=inputs.public_data_gaps,', '            public_data_gaps=(*inputs.public_data_gaps, *inputs.public_read_gaps),')
candidate = text.encode('utf-8')
compile(candidate, REL, 'exec')
proposal = HERE / 'minimal-fix-proposal'
proposal.mkdir(exist_ok=False)
(proposal / 'risk_wiring.py').write_bytes(candidate)
patch = ''.join(difflib.unified_diff(original.decode().splitlines(keepends=True), text.splitlines(keepends=True), fromfile='a/' + REL, tofile='b/' + REL))
(proposal / 'minimal.patch').write_text(patch, encoding='utf-8', newline='')


def functions(raw):
    tree = ast.parse(raw)
    return {node.name: ast.dump(node, include_attributes=False) for node in tree.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}


old_nodes, new_nodes = functions(original), functions(candidate)
changed = [name for name in old_nodes if old_nodes[name] != new_nodes[name]]
assert changed == ['HubRiskInputs', '_bootstrap_market', 'R12CheckWiring']
review = {'status': 'CACHE_ONLY_PROPOSAL_AWAITING_NATIVE_BASELINE_CLASSIFICATION', 'path': REL, 'base_sha256': hashlib.sha256(original).hexdigest(), 'candidate_sha256': hashlib.sha256(candidate).hexdigest(), 'patch_sha256': hashlib.sha256((proposal / 'minimal.patch').read_bytes()).hexdigest(), 'changed_top_level': changed, 'added_top_level': sorted(set(new_nodes) - set(old_nodes)), 'unchanged_other_top_level_AST': True, 'runtime_or_network_executions': 0, 'tracked_source_changes': 0, 'no_verdict_ABI_exit_clock_default_limit_renderer_or_financial_changes': True, 'local_REJECTED_without_HTTP_remains_fatal': True, 'safe_fixed_operation_and_native_fault_only_no_body_or_URL': True, 'native_baseline_status': 'Root immutable native9 running; no product edit before classification', 'original_operator_ValueError_cause_still_unknown': True}
(proposal / 'review.json').write_text(json.dumps(review, indent=2, sort_keys=True) + '\n', encoding='ascii')
print(json.dumps(review))
