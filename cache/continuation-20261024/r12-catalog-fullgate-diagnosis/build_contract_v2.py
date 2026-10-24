"""Cache-only actual two-file contract-test proposal. Never edits tracked files/imports project."""
import ast
import difflib
import hashlib
import json
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
WT = ROOT / '.claude/worktrees/codex-phase4-integration'
HERE = Path(__file__).resolve().parent
OUT = HERE / 'contract-window-v2'
OUT.mkdir(exist_ok=False)
TEST = 'tests/unit/ctl/test_risk_command.py'
SUPPORT = 'tests/unit/ctl/risk_support.py'
old_test = (WT / TEST).read_text(encoding='utf-8')
old_support = (WT / SUPPORT).read_text(encoding='utf-8')
assert hashlib.sha256(old_test.encode()).hexdigest() == '92f01d32bcb5c23c8f1f755ba246d150180e1132f71c08d3f965ebcc804df48e'
assert hashlib.sha256(old_support.encode()).hexdigest() == '22c35d6868995514c640c56b6336788f5592ea1e81df0461bc68cba28a039d8a'
support = old_support
imports = [
    ('from trader.adapters.binance.adapter import default_budgets\n', 'from trader.adapters.binance.adapter import default_budgets\nfrom trader.adapters.binance.endpoints import HostKind\nfrom trader.adapters.binance.parse_stream import BinanceStreamDecoder\nfrom trader.adapters.binance.stream_names import BinanceStreamCatalog\n'),
    ('from trader.admin.ctl.market_real_wiring import AsyncioWaiter\n', 'from trader.admin.ctl.market_real_wiring import AsyncioWaiter, BudgetRateSink, rest_pool_probe\nfrom trader.admin.ctl.market_source import build_binance_market_source\n'),
    ('from trader.admin.ctl.virtual_account import VirtualAccountRuntime\n', 'from trader.admin.ctl.virtual_account import VirtualAccountRuntime, build_virtual_account_runtime\n'),
    ('from trader.marketdata.session import MarketHub\n', 'from trader.marketdata.session import HubConfig, HubParts, MarketHub\n'),
    ('from trader_domain.risk_intent import TradeIntent, parse_intent_json\n', 'from trader_domain.risk_intent import RiskBook, TradeIntent, parse_intent_json\n'),
    ('from trader_domain.venues import InstrumentKey, VenueId\n', 'from trader_domain.venues import ContractVenue, InstrumentKey, VenueId\n'),
]
for old, new in imports:
    assert support.count(old) == 1
    support = support.replace(old, new, 1)
addition = '''    @asynccontextmanager
    async def catalog_contract(
        self,
    ) -> AsyncIterator[tuple[CheckResources, VirtualAccountRuntime, HubRiskInputs]]:
        """Prepare the native graph without running the command's readiness loop.

        Two real ordinary listings prepare the normal host universe before the unit-test
        retry window starts. No risk listing, spec, clock sample or verdict is donated.
        The hub is constructed and bound, but no background readiness jobs are started.
        """
        async with self.resources() as resources:
            runtime = await build_virtual_account_runtime(
                bootstrap=resources.bootstrap,
                rows=(),
                transport=resources.http,
                clock=resources.clock,
                budgets=resources.budgets,
                book=RiskBook.PAPER,
            )
            bundle = runtime.clock_bundle
            source = build_binance_market_source(bundle)
            pool = resources.budgets[HostKind.FUTURES]
            hub = MarketHub(
                HubParts(
                    transport=resources.streams,
                    catalog=BinanceStreamCatalog(),
                    decoder=BinanceStreamDecoder(),
                    rest=bundle.metered_rest,
                    clock_service=bundle.service,
                    source_writer=source.writer,
                    clock=resources.clock,
                    waiter=resources.waiter,
                    jitter=resources.jitter,
                    rate_sink=BudgetRateSink(pool),
                    rest_pool=rest_pool_probe(pool, resources.clock),
                ),
                HubConfig(
                    settings=resources.market.settings,
                    policy=resources.market.policy,
                    origins=resources.stream_origins,
                    history=resources.market.history,
                ),
            )
            source.bind(hub)
            inputs = self.inputs(runtime, hub, resources.clock)
            try:
                await bundle.market.fetch_listing(ContractVenue.USD_M)
                await bundle.market.fetch_listing(ContractVenue.COIN_M)
                assert self.http is not None
                assert self.http.catalog_reads == 2
                yield resources, runtime, inputs
            finally:
                await hub.stop()

'''
anchor = '    def observe_catalog_bootstrap(self, original: RiskListingBootstrap) -> RiskListingBootstrap:\n'
assert support.count(anchor) == 1
support = support.replace(anchor, addition + anchor, 1)

replacement = '''@pytest.mark.parametrize(
    ("conflicts", "missing", "approved"), [(1, False, True), (3, False, False), (0, True, False)]
)
def test_r12_catalog_read_recovery_requires_a_fresh_native_publication(
    conflicts: int, missing: bool, approved: bool
) -> None:
    from tests.unit.ctl.risk_support import ScenarioRiskWiring  # noqa: PLC0415
    from trader.admin.ctl.risk_wiring import _bootstrap_risk_listings  # noqa: PLC0415
    from trader.risk.inputs import OwnedInstruments  # noqa: PLC0415
    from trader_domain.clock import NS_PER_S  # noqa: PLC0415
    from trader_domain.venues import ContractVenue, InstrumentKey  # noqa: PLC0415

    wiring = ScenarioRiskWiring(catalog_conflicts=conflicts, missing_risk_symbol=missing)

    async def check_contract() -> None:
        async with wiring.catalog_contract() as (resources, runtime, inputs):
            key = InstrumentKey(ContractVenue.USD_M, "BTCUSDT")
            repository = runtime.clock_bundle.repository
            before = repository.read(RiskBook.PAPER)
            assert before is not None
            # This is the explicit helper contract's input, not a command deadline override.
            deadline = resources.clock.monotonic_ns() + 10 * NS_PER_S
            await wiring.observe_catalog_bootstrap(_bootstrap_risk_listings)(
                {key}, deadline, resources, runtime, inputs
            )
            assert wiring.http is not None
            reads = wiring.http.catalog_reads - 2
            evidence = {
                "window": wiring.catalog_window,
                "reads": wiring.http.catalog_events,
                "publications": wiring.catalog_publications,
                "interleavings": wiring.catalog_interleavings,
            }
            owned = OwnedInstruments(repository.market_source()).instrument(key)
            if approved:
                assert owned is not None, evidence
                assert reads == 2, evidence
                assert wiring.catalog_interleavings == [True], evidence
            else:
                assert owned is None, evidence
                if missing:
                    assert reads == 1, evidence
                    assert wiring.catalog_interleavings == [], evidence
                else:
                    assert reads == 3, evidence
                    assert wiring.catalog_interleavings == [True] * reads, evidence
            assert repository.read(RiskBook.PAPER) == before
            assert before.ledger.items == ()
            assert repository._capture_root().records == ()

    asyncio.run(check_contract())
    assert wiring.http is not None
    assert wiring.http.closed
    assert wiring.streams is not None
    assert wiring.streams.closed


@pytest.mark.parametrize(("conflicts", "missing"), [(3, False), (0, True)])
def test_r12_full_command_missing_or_conflicted_listing_remains_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, conflicts: int, missing: bool
) -> None:
    from tests.unit.ctl.risk_support import (  # noqa: PLC0415
        ScenarioRiskWiring,
        run_risk_check,
        scenario_intent,
    )
    from trader.admin.ctl import risk_wiring  # noqa: PLC0415

    path = tmp_path / "intent.json"
    path.write_text(scenario_intent().model_dump_json(), encoding="utf-8")
    wiring = ScenarioRiskWiring(catalog_conflicts=conflicts, missing_risk_symbol=missing)
    monkeypatch.setattr(
        risk_wiring,
        "_bootstrap_risk_listings",
        wiring.observe_catalog_bootstrap(risk_wiring._bootstrap_risk_listings),
    )
    code, _stdout, stderr = run_risk_check(
        wiring, ["check", "--intent", str(path), "--wait-s", "10"]
    )
    assert stderr == ""
    assert wiring.http is not None
    reads = wiring.http.catalog_reads - 2
    evidence = {
        "window": wiring.catalog_window,
        "reads": wiring.http.catalog_events,
        "publications": wiring.catalog_publications,
        "interleavings": wiring.catalog_interleavings,
    }
    assert code == EXIT_CHECK_FAILED, (code, _stdout, stderr, wiring.results, evidence)
    if missing:
        assert reads == 1
        assert wiring.catalog_interleavings == []
    else:
        assert 1 <= reads <= 3
        assert wiring.catalog_interleavings == [True] * reads
    result = wiring.results[0]
    assert RiskCode.INSTRUMENT_UNMAPPED in result.verdict.reason_codes
    assert result.verdict.dry_run
    assert result.verdict.reservation_id is None
    assert wiring.runtime is not None
    repository = wiring.runtime.clock_bundle.repository
    snapshot = repository.read(RiskBook.PAPER)
    assert snapshot is not None
    assert snapshot.ledger.items == ()
    assert repository._capture_root().records == ()
'''
node = next(item for item in ast.parse(old_test).body if isinstance(item, ast.FunctionDef) and item.name == 'test_r12_catalog_read_recovery_requires_a_fresh_native_publication')
start = min(item.lineno for item in node.decorator_list) - 1
lines = old_test.splitlines(keepends=True)
test = ''.join(lines[:start]) + replacement + '\n' + ''.join(lines[node.end_lineno:])
assert 'import asyncio\n' not in test
test = test.replace('import ast\n', 'import ast\nimport asyncio\n', 1)
for path, value in [(TEST, test), (SUPPORT, support)]:
    ast.parse(value)
    compile(value, path, 'exec', dont_inherit=True)  # Syntax only; never imported/executed.
    dest = OUT / path
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(value, encoding='utf-8', newline='')
patch = ''.join(difflib.unified_diff(old_test.splitlines(keepends=True), test.splitlines(keepends=True), fromfile='a/' + TEST, tofile='b/' + TEST))
patch += ''.join(difflib.unified_diff(old_support.splitlines(keepends=True), support.splitlines(keepends=True), fromfile='a/' + SUPPORT, tofile='b/' + SUPPORT))
(OUT / 'direct-helper-contract.patch').write_text(patch, encoding='utf-8', newline='')
old_asserts = [ast.unparse(item.test) for item in ast.walk(node) if isinstance(item, ast.Assert)]
mapping = {}
for assertion in old_asserts:
    if assertion in {'code == EXIT_OK'}:
        target = 'UNCHANGED test_r12_check_computes_a_preview_on_one_native_public_graph[PAPER]/[SIMULATION]: real full-command EXIT_OK and actual APPROVED/APPROVED_CLIPPED. Direct helper positive separately demands actual native OwnedInstruments admission.'
    elif assertion == '1 <= reads <= 3':
        target = 'Same full-command negative predicate retained exactly; direct isolated helper now also requires exactly3 for three deliberately conflicting native publications.'
    elif assertion in {'reads == 2', 'wiring.catalog_interleavings == [True]'}:
        target = 'Same literal predicate retained in direct native helper contract, now with independent fresh test-window input after real native preparation.'
    else:
        target = 'Same literal predicate retained in extracted real full-command negative controls; read/interleaving/effect predicates additionally retained or strengthened in direct helper contract. Positive full-command end-to-end equivalents remain unchanged.'
    mapping[assertion] = target
positive = next(item for item in ast.parse(old_test).body if isinstance(item, ast.FunctionDef) and item.name == 'test_r12_check_computes_a_preview_on_one_native_public_graph')
positive_after = next(item for item in ast.parse(test).body if isinstance(item, ast.FunctionDef) and item.name == positive.name)
assert ast.dump(positive, include_attributes=False) == ast.dump(positive_after, include_attributes=False)
record = {
    'status': 'CACHE_ONLY_ACTUAL_DIRECT_HELPER_CONTRACT_PATCH_PENDING_ROOT_REVIEW_CLAIM',
    'paths': [TEST, SUPPORT],
    'before_pins': {TEST: hashlib.sha256(old_test.encode()).hexdigest(), SUPPORT: hashlib.sha256(old_support.encode()).hexdigest()},
    'proposed_pins': {TEST: hashlib.sha256(test.encode()).hexdigest(), SUPPORT: hashlib.sha256(support.encode()).hexdigest()},
    'patch_sha256': hashlib.sha256(patch.encode()).hexdigest(),
    'direct_contract_fixture': 'Real native supported SystemClock/config factory, bundle, repository, constructed/bound hub; no readiness jobs started. Two actual ordinary native listing reads precede explicit test-window construction. Then original helper invoked once with its own window. No full command gets a new deadline.',
    'original_17_predicate_mapping': mapping,
    'unchanged_full_PAPER_SIM_positive_function_AST': True,
    'retained_full_command_negatives': 'Two extracted original shareddeadline code1/INSTRUMENT_UNMAPPED/effect-free controls; observer forwards the original deadline unchanged.',
    'unit_contract_positive': 'actual OwnedInstruments row reopens only through a fresh real native completion, exactly2 reads/one genuine clock winner; no synthetic verdict',
    'unit_contract_negatives': '3real clock-winner conflicts=>exactly3reads/closed owned row; actual missing vendor row=>1read/closed owned row',
    'no_production_deadline_clock_or_fact_change': True,
    'native_or_project_import_or_tracked_execution': 0,
    'syntax_only_compile': 'PASS both proposed files',
    'not_claimed': ['not proof of exact historical A70 cause', 'not a product retry policy repair', 'not authoritative full-command acceptance from helper-only unit results'],
    'affected_native_selection_if_claimed': ['tests/unit/ctl/test_risk_command.py::test_r12_catalog_read_recovery_requires_a_fresh_native_publication', 'tests/unit/ctl/test_risk_command.py::test_r12_full_command_missing_or_conflicted_listing_remains_refused'],
}
out = OUT / 'review.json'
out.write_text(json.dumps(record, indent=2, sort_keys=True) + '\n', encoding='ascii')
print(json.dumps({'review': str(out), 'sha256': hashlib.sha256(out.read_bytes()).hexdigest(), 'patch_sha256': record['patch_sha256'], 'proposed_pins': record['proposed_pins'], 'mapped_predicates': len(old_asserts)}))
