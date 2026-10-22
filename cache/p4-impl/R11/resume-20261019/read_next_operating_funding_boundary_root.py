"""Read-only next native input gap, using actual source, no product execution."""
import ast
import hashlib
import json
from pathlib import Path
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
here = Path(__file__).resolve().parent
sha = lambda raw: hashlib.sha256(raw).hexdigest()
paths = ['src/trader_domain/risk_inputs.py', 'src/trader_domain/risk_evaluate.py',
    'src/trader_domain/market_models.py', 'src/trader/adapters/binance/parse_market_rest.py',
    'src/trader/adapters/binance/parse_stream.py', 'src/trader/admin/ctl/market_source.py']
pins, anchors = {}, {}
selected = {'OperatingFacts', 'VenueOperatingFacts', 'MarkSample', 'FundingSample',
    'LiquidityFacts', 'MarkPriceTick', '_mark_tick', 'parse_mark_prices', '_cost_context'}
for name in paths:
    raw = (root / name).read_bytes()
    pins[name] = {'sha256': sha(raw), 'bytes': len(raw)}
    tree = ast.parse(raw)
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.ClassDef)) and node.name in selected:
            anchors[name + '::' + node.name] = {'line': node.lineno, 'end_line': node.end_lineno,
                'AST_sha256': sha(ast.dump(node, include_attributes=False).encode())}
head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=root).decode().strip()
assert head == '57f7c99cee7425ad0397b92484672bc0c7a89b58'
assert subprocess.check_output(['git', 'status', '--porcelain=v1'], cwd=root) == b''
out = here / 'post-quality-operating-funding-source-read-root-v1.json'
assert not out.exists()
out.write_text(json.dumps({'status': 'READ_ONLY_NEXT_INPUT_BOUNDARY_NO_IMPLEMENTATION_GRANT',
    'head': head, 'source_pins': pins, 'AST_anchors': anchors,
    'reason': 'Latest user stronger EvidencePack and Risk request. After original native quality chronology, complete executable evaluate/recheck still needs original operating/venue/funding/liquidity facts; inspect actual consumers before selecting any next source scope.',
    'observed_funding': [
        'Actual REST _mark_tick copies lastFundingRate into one optional funding_rate; parse_stream copies one r. Actual MarkPriceTick holds one optional funding_rate, next_funding_ms and event_ms.',
        'Existing RiskInputs FundingSample requires separately explicit predicted_rate AND last_rate plus as_of_utc_ns and actual instrument. Its docstring forbids substituting the single historical mark field for a missing prediction.',
        'Actual risk_evaluate._cost_context for non-delivery requires explicit policy funding and mark funding, bounded same-axis age, then sign-aware max of0,predicted,last and mark. Preserve original arithmetic and genuine missing-input refusal.',
        'A bounded literal search in src/trader, src/trader_harness and src/trader_safebox found no FundingSample/OperatingFacts/VenueOperatingFacts constructor spellings or predicted_rate/last_rate references. This is not a claim about arbitrary dynamic aliases or external exchange capabilities.',
        'No proposed duplication of one observed field into both rates, zero/uniform guess, delivery inference from nextfunding0 or current clock restamp. Future original funding collector semantics/provenance/time binding require source evidence before construction.'
    ],
    'observed_operating': [
        'OperatingFacts uses explicit ai_available/db_ok/audit_ok/malformed_ai_response at a named UTC observation. Existing system gate requires first3 isTrue and malformed isFalse, plus freshness. Typed defaults or a clean unit test are not original service health observations.',
        'VenueOperatingFacts requires explicit same-venue network/degraded/inconsistent/reconciliation/clock/withdrawal/unknown-position facts. Existing account gate requires named false/true/CLEAN semantics and current account reconciliation, never a blanket healthy constant.',
        'AI B1 OK or B2 Parsed does not prove observed availability over a cohort or current independent risk service readiness. Existing audit-only cohort74 does not manufacture operating facts.',
        'Actual original listing/schedule source still marks HOST_UTC_UNMAPPED. New quality judgment bracket does not retrospectively give old listing/funding/account operands an original UTC observation.'
    ],
    'liquidity_boundary': 'Actual LiquidityFacts parts may beNone; original PAPER/LIVE refuse LIQUIDITY_PROXY. Volume/top/depth/impact acquisition and original observation time need their own source-backed producer; nativequality alone does not grant them.',
    'next': 'Keep quality5+2 and pre-call2 work disjoint; after their bounded gates, select one actual missing producer only with exact original-source semantics and separately reviewed source claim. This read is not an API/clock/limit/field/grant amendment.',
    'tests_product_imports_model_calls_actual_source_docs_memory_or_router_mutation': False}, indent=2) + '\n')
print(json.dumps({'receipt': str(out), 'sha256': sha(out.read_bytes()), 'source_files': len(pins)}))
