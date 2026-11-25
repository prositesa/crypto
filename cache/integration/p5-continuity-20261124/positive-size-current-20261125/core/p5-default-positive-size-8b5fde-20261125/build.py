from pathlib import Path
import ast
import hashlib
import json
import re
import subprocess
from decimal import Decimal as D

ROOT = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
OUT = Path(__file__).resolve().parent
BASE = '8b5fde8cabbc0b6d086f7b3a01d29a2e659b8fe8'
NAMES = ['tests/unit/service/test_default_paper_execution.py', 'tests/unit/service/test_default_paper_full_path.py']

def git(*args):
    return subprocess.run(['git', '-C', str(ROOT), *args], capture_output=True, check=True).stdout

rows = []
for name in NAMES:
    raw = git('show', BASE + ':' + name)
    assert (ROOT / name).read_bytes().replace(b'\r\n', b'\n') == raw
    before = raw.decode('utf-8')
    after = before
    if name.endswith('test_default_paper_execution.py'):
        old = 'def _actual_new_intent(owner: NativePaperExecution) -> TradeIntent:\n    document = plain_object(on_book(entry_case(), RiskBook.PAPER)[0])\n'
        new = '''def _actual_new_intent(
    owner: NativePaperExecution, *, risk_fraction: str | None = None
) -> TradeIntent:
    document = plain_object(on_book(entry_case(), RiskBook.PAPER)[0])
    if risk_fraction is not None:
        # Native PAPER costs include stop slippage: 1.50 USD buys less than one BTC lot.
        # Positive callers request 3 USD of risk; the original limits still size the order.
        document["sizing"] = {"basis": "RISK_FRACTION", "value": risk_fraction}
'''
        assert after.count(old) == 1
        after = after.replace(old, new)
        for function in [
            'test_actual_service_primary_submit_has_original_answer_and_unchanged_parent',
            'test_original_settings_preparation_uses_same_retained_intake_parent',
            '_leave_original_restart_row',
        ]:
            tree = ast.parse(after)
            node = next(n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == function)
            lines = after.splitlines(keepends=True)
            block = ''.join(lines[node.lineno - 1:node.end_lineno])
            assert block.count('_actual_new_intent(owner)') == 1
            block = block.replace('_actual_new_intent(owner)', '_actual_new_intent(owner, risk_fraction="0.0003")')
            after = ''.join(lines[:node.lineno - 1]) + block + ''.join(lines[node.end_lineno:])
    else:
        old = '                            document["time_in_force"] = "IOC"\n'
        new = '''                            # 3 USD risk covers the native costs of one 0.001 BTC lot;
                            # the unchanged venue min notional is 50 USD (this lot is 82.76).
                            document["sizing"] = {"basis": "RISK_FRACTION", "value": "0.0003"}
                            document["time_in_force"] = "IOC"
'''
        assert after.count(old) == 1
        after = after.replace(old, new)
    ast.parse(after)
    for folder, data in [('before', raw), ('candidate', after.encode('utf-8'))]:
        dest = OUT / folder / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        assert not dest.exists()
        dest.write_bytes(data)
    rows.append({'path': name, 'before_sha256': hashlib.sha256(raw).hexdigest(), 'candidate_sha256': hashlib.sha256(after.encode()).hexdigest()})

evidence = Path('C:/Users/NSDAA/CRYPTO/.cache/integration/receipts/DIAG-P5-NATIVE-LISTING-8b5fde-FAILED5-B.stdout.txt')
raw = evidence.read_bytes()
text = raw.decode('utf-8')
headers = list(re.finditer(r'^_+ (.+?) _+$', text, re.M))
failures = []
for i, header in enumerate(headers):
    end = headers[i + 1].start() if i + 1 < len(headers) else len(text)
    body = text[header.end():end]
    errors = [line[:280] for line in body.splitlines() if line.startswith(('E ', 'tests/'))]
    failures.append({'id': header[1], 'character_span': [header.start(), end], 'bounded_errors': errors[-10:]})
assert len(failures) == 5
(OUT / 'before-failures.json').write_text(json.dumps({'base': BASE, 'path': str(evidence), 'sha256': hashlib.sha256(raw).hexdigest(), 'bytes': len(raw), 'result': 'DIAG_ONLY_0PASS_5FAIL', 'failures': failures}, indent=2) + '\n', encoding='utf-8')

entry, stop, bps, k, fee, rate, intervals = D('82760'), D('81518.60'), D(20), D(2), D('0.0005'), D('0.0001'), D(3)
exit_price = stop * (1 - bps * k / 10000)
loss = entry - exit_price + fee * entry + fee * exit_price + entry * rate * intervals
equity, step, minimum, min_notional = D(10000), D('0.001'), D('0.001'), D(50)
calculations = []
for fraction in [D('0.00015'), D('0.0003')]:
    budget = equity * fraction
    units = budget / loss
    quantity = (units // step) * step
    calculations.append({'requested_risk_fraction': str(fraction), 'budget_usd': str(budget), 'unbraked_quantity_before_lot': str(units), 'unbraked_quantity_after_lot': str(quantity), 'notional_usd': str(quantity * entry), 'covers_min_qty_and_notional_before_other_unchanged_caps': quantity >= minimum and quantity * entry >= min_notional})
assert calculations[0]['unbraked_quantity_after_lot'] == '0.000'
assert calculations[1]['unbraked_quantity_after_lot'] == '0.001'
(OUT / 'arithmetic.json').write_text(json.dumps({'scope': 'PURE_DECIMAL_CONTRACT_ARITHMETIC_NO_PRODUCT_RUNTIME', 'base': BASE, 'equity_usd': str(equity), 'entry_usd': str(entry), 'declared_stop_usd': str(stop), 'stop_slippage_bps': str(bps), 'slippage_k': str(k), 'slipped_stop_usd': str(exit_price), 'entry_and_exit_taker_rates': str(fee), 'adverse_funding_rate': str(rate), 'funding_intervals': str(intervals), 'loss_per_btc_usd': str(loss), 'lot_step_btc': str(step), 'min_quantity_btc': str(minimum), 'min_notional_usd': str(min_notional), 'initial_kelly_risk_fraction': '0.0025', 'max_per_trade_risk_fraction': '0.005', 'new_request_is_below_existing_caps': True, 'other_caps_and_brakes': 'All original production gates remain applied. Arithmetic is unbraked, not a runtime approval prediction.', 'cases': calculations}, indent=2) + '\n', encoding='utf-8')
(OUT / 'candidates.json').write_text(json.dumps({'base': BASE, 'files': rows, 'runtime': 'UNRUN', 'product_edits': []}, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'candidates': rows, 'loss_per_btc_usd': str(loss), 'cases': calculations}, indent=2))
