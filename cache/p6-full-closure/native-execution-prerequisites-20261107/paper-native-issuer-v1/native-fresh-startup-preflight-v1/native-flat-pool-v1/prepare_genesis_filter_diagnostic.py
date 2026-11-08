from pathlib import Path
import ast
import datetime
import hashlib
import json
import re
import subprocess

W = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-paper-issuer')
Q = Path(__file__).parent / 'genuine-genesis-positive-v1' / 'risk-listing-failure-diagnostic-v1'
P = 'tests/unit/service/test_native_paper_fresh_bootstrap.py'
BASE = 'ba5f48129be48082faf68f4046a74893076edeee'
def git(*args):
    return subprocess.run(['git', *args], cwd=W, check=True, capture_output=True).stdout
def sha(raw):
    return hashlib.sha256(raw).hexdigest()
def save(name, data):
    (Q / name).write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding='utf-8')

assert git('rev-parse', 'HEAD').decode().strip() == BASE
assert not git('status', '--porcelain')
Q.mkdir(parents=True, exist_ok=True)
before = (W / P).read_bytes()
(Q / 'ORIGINAL_test.py').write_bytes(before)
native = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/root-genesis1-ba5/.cache/linux-gate/ROOT-GENESIS1-BA5-ARM')
for source, dest in [('receipt.json', 'ORIGINAL_NATIVE_RECEIPT.json'), ('run-0001/failures.json', 'ORIGINAL_NATIVE_FAILURES.json')]:
    (Q / dest).write_bytes((native / source).read_bytes())
receipt = json.loads((Q / 'ORIGINAL_NATIVE_RECEIPT.json').read_text(encoding='utf-8'))
assert receipt['before']['head'] == BASE and receipt['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED'
assert receipt['exit'] == 1
save('PRECODE_CLAIM.json', {
    'utc': datetime.datetime.now(datetime.UTC).isoformat(), 'base': BASE,
    'owner': 'E11/e11_takeover/win-naji SAME149',
    'lease': 'Existing whole fresh bootstrap test only, failure-only actual RISK_LISTING diagnostics; no product edit',
    'actual': 'Clean native RED1/0PASS before GR1 at PAPER_PROFILE_FUNDED_USDM_FILTERS_UNAVAILABLE',
    'cause': 'UNMEASURED: None current owned spec vs returned margin/quote/status; no CAS or fixture diagnosis inferred',
    'trace': 'native_usdm_paper_profile -> original OwnedInstruments.instrument checks current private RISK_LISTING fence, unlike historical capture_risk_listing. fetch_instrument_risk returns parsed listing even if publication is refused.',
    'diagnostic': 'Retain returned listing; failure-only compare 3 fixed BTC fields/current owned row/historical row and fixed private RISK_LISTING fence. add_note then same original error bare rethrow.',
    'test_before_sha256': sha(before),
    'plans': {'p5': 'd89bdc11cbe75db335600f370718db711addc1f9de7547673d20bbfba7db30b2', 'mv': 'a7f9d9be9bac82a3b80fff0b757ed3ab0b36df4c0b7e94342d1b94588c960a08'},
})
hf = W / 'docs/HANDOFF.md'
raw = hf.read_bytes()
(Q / 'HANDOFF_BEFORE.bin').write_bytes(raw)
text = raw.decode('utf-8')
entry = ('E11 SAME149 actual GENESIS1 ba5 clean nativeARM RED1/0PASS BEFORE GR1: '
         'PAPER_PROFILE_FUNDED_USDM_FILTERS_UNAVAILABLE. Actual returned BTC fields vs current owned '
         'RISK_LISTING publication/fence cause UNMEASURED. CLAIM E11/e11_takeover/win-naji same whole '
         'fresh-bootstrap test ONLY: retain actual fetch result and add bounded failure-only fixed-field '
         'diagnostic, same original exception add_note+bare rethrow. ALL product/guards/oracles/functional '
         'waits unchanged; no guessed filters/default/CAS remedy. Evidence genuine-genesis-positive-v1/'
         'risk-listing-failure-diagnostic-v1; native one diagnostic next after source/static/currentPG '
         'qualification+Root dispatch. Existing22distinctARM andprofile31 retained/no replay. HealthyGR1/'
         'lifetime/current/ENTRY/default/fullfactory/full5/6 remainOPEN.')
old = re.search(r'^E11 SAME149 FIRST genuineGENESISpositive.*?(?=\r?\n\r?\n)', text, re.M | re.S)
assert old
text = text[:old.start()] + entry + text[old.end():]
lines = text.splitlines(keepends=True)
for i, line in enumerate(lines):
    if line.startswith('- E11:'):
        lines[i] = '- E11: نجحت Profile٣١ و٢٢ حالة جديدة على الراوتر؛ اختبار GENESIS الفعلي تعثر قبل الحفظ عند فلاتر BTC. تشخيص نتيجة الجلب وحالة نشرها جارٍ، والربط والقبول الكامل ل٥و٦ باقيان.\n'
    if line.startswith('| P5 MV20 native PAPER profile DATA |'):
        lines[i] = '| P5 MV20 native PAPER profile DATA | E11 / e11_takeover / win-naji; SAME149 | ActualGENESIS1 ba5 cleanRED1/0PASS beforeGR1/FILTERS_UNAVAILABLE. TESTONLY failure diagnostic claimed; actual returned/current/historical BTC+RISK_LISTING fence cause unmeasured. Source/guards unchanged; currentPG+native1 next. Prior22+profile31 boundedPASS retained; healthyGR1/fullfactory/5/6OPEN. |\n'
hf.write_bytes(''.join(lines).encode('utf-8'))
git('diff', '--check')
git('add', '--', 'docs/HANDOFF.md')
git('commit', '-m', 'Record actual genesis filter refusal and claim bounded diagnostic')
claim = git('rev-parse', 'HEAD').decode().strip()
assert git('diff', '--name-only', BASE, claim).decode().splitlines() == ['docs/HANDOFF.md']
git('push', 'origin', 'codex/p5-native-paper-issuer')
save('CLAIM_COMMIT.json', {'head': claim, 'product_and_test': 'Exact ba5', 'claim_sha256': sha((Q / 'PRECODE_CLAIM.json').read_bytes())})
text = before.decode('utf-8')
text = text.replace('from trader.risk.native_paper import NativePaperRiskRepository', 'from trader.risk.inputs import OwnedInstruments\nfrom trader.risk.market_source import _compact_fences\nfrom trader.risk.native_paper import NativePaperRiskRepository\nfrom trader.risk.paper_config import PaperConfigurationUnavailable')
text = text.replace('from trader_domain.paper_ports import PaperSaved', 'from trader_domain.market_source import _SourceFamily\nfrom trader_domain.paper_ports import PaperSaved\nfrom trader_domain.risk_inputs import InstrumentRiskSpec')
old = '                            await source._bundle.market.fetch_instrument_risk(ContractVenue.USD_M)'
new = '                            returned_listing = await source._bundle.market.fetch_instrument_risk(\n                                ContractVenue.USD_M\n                            )'
assert text.count(old) == 1
text = text.replace(old, new)
old = '''                            financial = await asyncio.to_thread(
                                load_native_flat_financial_source,
                                settings,
                                store,
                                source,
                                (BTC,),
                                deadline_ns=rig.clock.monotonic_ns() + FUNCTIONAL_NS,
                            )'''
new = '''                            try:
                                financial = await asyncio.to_thread(
                                    load_native_flat_financial_source,
                                    settings,
                                    store,
                                    source,
                                    (BTC,),
                                    deadline_ns=rig.clock.monotonic_ns() + FUNCTIONAL_NS,
                                )
                            except PaperConfigurationUnavailable as error:
                                # Failure-only DATA, no default or permission. Rethrow
                                # the SAME original refusal after bounded fixed fields.
                                def fields(spec: InstrumentRiskSpec | None) -> dict[str, str] | None:
                                    if spec is None:
                                        return None
                                    return {
                                        "margin_asset": spec.margin_asset,
                                        "quote_asset": spec.quote_asset,
                                        "status_raw": spec.status_raw,
                                    }

                                historical = source.reader.capture_risk_listing(ContractVenue.USD_M)
                                current = OwnedInstruments(source._controller).instrument(BTC)
                                market = source._controller._capture().market
                                point = (
                                    None
                                    if market is None
                                    else _compact_fences(market.fences).states.get(
                                        (_SourceFamily.RISK_LISTING, (ContractVenue.USD_M.value,))
                                    )
                                )
                                diagnostic = {
                                    "returned": fields(returned_listing.spec(BTC.symbol)),
                                    "returned_skipped_btc": BTC.symbol
                                    in returned_listing.skipped_symbols,
                                    "historical": None
                                    if historical is None
                                    else fields(historical.listing.spec(BTC.symbol)),
                                    "current": fields(current),
                                    "risk_listing_fence": None
                                    if point is None
                                    else {
                                        "closed": point.closed,
                                        "sequence": point.sequence,
                                        "cause": None if point.cause is None else point.cause.value,
                                    },
                                }
                                error.add_note(
                                    "GENESIS-RISK-LISTING-DIAGNOSTIC "
                                    + json.dumps(diagnostic, sort_keys=True)
                                )
                                raise'''
assert text.count(old) == 1
text = text.replace(old, new)
(W / P).write_bytes(text.encode('utf-8'))
save('EDIT_CHECKPOINT.json', {'claim': claim, 'test_sha256': sha((W/P).read_bytes()), 'status': 'WIP_TESTONLY_DIAGNOSTIC_STATIC_UNRUN'})
print(json.dumps({'claim': claim, 'path': str(Q), 'test': 'WIP diagnostic; statics next'}, indent=2))
