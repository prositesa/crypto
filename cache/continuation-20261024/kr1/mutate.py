"""KR1 listed mutations plus context regressions, isolated from every active checkout."""

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path('C:/Users/NSDAA/CRYPTO')
BRANCH = ROOT / '.claude/worktrees/codex-kr1-risk'
EVIDENCE = ROOT / '.cache/continuation-20261024/kr1'
SCRATCH = EVIDENCE / 'mutation-copy'
PYTHON = ROOT / '.venv/Scripts/python.exe'
SET = 'src/trader_domain/settlement.py'
MONEY = 'src/trader_domain/risk_money.py'
INPUTS = 'src/trader_domain/risk_inputs.py'
ARCH = 'tests/architecture/test_risk_static.py'
ST = 'tests/unit/risk/test_settlement.py::'
KT = 'tests/unit/risk/test_kraken_rows.py::'
CT = 'tests/unit/config/test_kraken_keys.py::'

# Every mutation replaces an exact fragment in a single function or file. No shared source edits.
CASES = [
 ('K1-1', SET, None, 'min(_ONE, inverse)', 'max(_ONE, inverse)', ST+'test_factors_match_fraction_oracle_across_the_full_basis_range'),
 ('K1-2', SET, None, 'else max(_ONE, inverse)', 'else min(_ONE, inverse)', ST+'test_factors_match_fraction_oracle_across_the_full_basis_range'),
 ('K1-3', SET, 'quote_is_fresh', 'return known is not None and 0 <= now - known.as_of_ms <= maximum', 'return known is not None', ST+'test_quote_age_boundaries_and_worse_last_price'),
 ('K1-4', SET, 'basis_state', 'return BasisReading(level, level, None)', 'return BasisReading(BasisState.OK, BasisState.OK, None)', ST+'test_manual_clock_hysteresis_clears_one_level_and_restarts_at_each_boundary'),
 ('K1-5', 'src/trader_domain/venue_liquidation.py', 'kraken_isolated_line', 'Fraction(tier.maint_margin_ratio) + Fraction(terms.taker_fee_rate)', 'Fraction(tier.maint_margin_ratio)', KT+'test_liquidation_is_the_exact_notional_tier_line_with_the_closing_fee'),
 ('K1-6', MONEY, None, 'MarginModel.KRAKEN_PF: BracketBasis.NOTIONAL', 'MarginModel.KRAKEN_PF: BracketBasis.QUANTITY', KT+'test_liquidation_is_the_exact_notional_tier_line_with_the_closing_fee'),
 ('K1-7', INPUTS, None, '{SettlementAsset.USD.value, SettlementAsset.USDT.value}', '{SettlementAsset.USD.value, SettlementAsset.USDT.value, "BTC"}', KT+'test_collateral_wallet_modes_have_the_full_fail_closed_truth_table'),
 ('K1-8', MONEY, 'funding_estimate', 'return _up(sign * paid * notional * payments)', 'return _up(sign * paid * notional * (payments / 8 if hourly else payments))', KT+'test_continuous_funding_prorates_partial_hours_without_a_payment_timestamp'),
 ('K1-9', ARCH, None, 'if name in self.functions and name not in stack:', 'if False:', ARCH+'::test_set_1_catches_a_mixed_sum_including_through_a_helper'),
 ('K1-10', INPUTS, 'modes_supported', 'modes.unified_wallet is False and ', '', KT+'test_the_actual_entry_gate_consumes_wallet_and_per_symbol_pnl_modes'),
 ('K1-11', MONEY, 'hourly_cost_terms', '_integer(horizon_h, 0, "the hourly funding horizon")', '3', KT+'test_hourly_loss_uses_the_larger_adverse_relative_prediction_for_twenty_four_hours'),
 ('K1-12', INPUTS, None, '{SettlementAsset.USD.value, SettlementAsset.USDT.value}', '{SettlementAsset.USD.value, SettlementAsset.USDT.value, "USDC"}', KT+'test_collateral_wallet_modes_have_the_full_fail_closed_truth_table'),
 ('K1-13', SET, 'fx_factor', 'return worst if last is None else max(worst, _ONE, _ONE / last)', 'return worst', ST+'test_quote_age_boundaries_and_worse_last_price'),
 ('K1-14', SET, None, 'frozenset({FxRole.EQUITY, FxRole.REFERENCE, FxRole.FLOW})', 'frozenset({FxRole.EQUITY, FxRole.REFERENCE})', ST+'test_flow_and_reference_have_the_equity_factor_not_the_loss_factor'),
 ('K1-15', MONEY, 'adverse_hourly_rate', 'rates.append(funding.relative_prediction)', 'rates.append(funding.absolute_prediction)', KT+'test_relative_xbt_reserve_ignores_absolute_funding_and_caps_are_per_instrument'),
 ('K1-16', INPUTS, 'modes_supported', ' and key.symbol in symbols', '', KT+'test_the_actual_entry_gate_consumes_wallet_and_per_symbol_pnl_modes'),
 ('CTX-1', MONEY, None, 'self.max_rate.copy_negate()', '-self.max_rate', KT+'test_adverse_rates_and_open_interest_caps_ignore_the_global_decimal_context'),
 ('CTX-2', MONEY, 'adverse_hourly_rate', 'sign * Fraction(capped_hourly_rate(rate, caps))', 'sign * capped_hourly_rate(rate, caps)', KT+'test_adverse_rates_and_open_interest_caps_ignore_the_global_decimal_context'),
 ('CTX-3', MONEY, 'venue_position_cap', 'Fraction(caps.max_open_interest_share) * Fraction(caps.open_interest)', 'caps.max_open_interest_share * caps.open_interest', KT+'test_adverse_rates_and_open_interest_caps_ignore_the_global_decimal_context'),
 ('CTX-4', 'src/trader/config/consistency.py', 'ceiling_issues', 'Fraction(fee_cap) > Fraction(ceiling) * Fraction(BPS_PER_UNIT)', 'fee_cap > ceiling * BPS_PER_UNIT', CT+'test_fee_comparison_is_exact_even_with_a_tiny_global_decimal_context'),
]

def mutate(source, function, before, after):
    start, end = 0, len(source)
    if function:
        start = source.index('def ' + function + '(')
        # Function-specific replacements can inspect the following body only; declarations after
        # it are excluded even when a method is nested in a class.
        end = source.find('\ndef ', start + 1)
        if end < 0:
            end = len(source)
    piece = source[start:end]
    assert piece.count(before) == 1, (function, before, piece.count(before))
    return source[:start] + piece.replace(before, after, 1) + source[end:]

assert not SCRATCH.exists(), 'Never overwrite a previous campaign; inspect its saved results.'
for directory in ('src', 'tests', 'config'):
    shutil.copytree(BRANCH / directory, SCRATCH / directory,
                    ignore=shutil.ignore_patterns('__pycache__'))
shutil.copy2(BRANCH / 'pyproject.toml', SCRATCH / 'pyproject.toml')
env = dict(os.environ, PYTHONPATH=str(SCRATCH / 'src') + os.pathsep + str(SCRATCH),
           PYTHONDONTWRITEBYTECODE='1',
           HYPOTHESIS_STORAGE_DIRECTORY=str(EVIDENCE / 'hypothesis-mutants'))
probe = subprocess.run([str(PYTHON), '-B', '-c',
    'import trader_domain.risk_money as m; print(m.__file__)'],
    cwd=SCRATCH, env=env, text=True, capture_output=True, check=True)
assert str(SCRATCH).lower() in probe.stdout.lower()
(EVIDENCE / 'mutation-import-path.log').write_text(probe.stdout, encoding='utf-8')
results = []
for name, path, function, before, after, test in CASES:
    target = SCRATCH / path
    original = target.read_bytes()
    branch_pin = hashlib.sha256((BRANCH / path).read_bytes()).hexdigest()
    try:
        target.write_text(mutate(original.decode('utf-8'), function, before, after), encoding='utf-8', newline='')
        result = subprocess.run([str(PYTHON), '-B', '-m', 'pytest', '-q', '-p', 'no:cacheprovider',
            '--basetemp=' + str(EVIDENCE / 'mutant-temp' / name), test],
            cwd=SCRATCH, env=env, text=True, capture_output=True, timeout=90)
        output = result.stdout + result.stderr
        (EVIDENCE / (name + '.log')).write_text(output, encoding='utf-8')
        killed = result.returncode == 1 and ('FAILED ' + test) in output and 'ERROR collecting' not in output
        row = dict(id=name, status='KILLED' if killed else 'SURVIVED_OR_INFRA',
                   exit_code=result.returncode, test=test, branch_sha256=branch_pin)
    finally:
        target.write_bytes(original)
        assert hashlib.sha256((BRANCH / path).read_bytes()).hexdigest() == branch_pin
        assert target.read_bytes() == original
    results.append(row)
    (EVIDENCE / 'mutations.json').write_text(json.dumps(results, indent=2)+'\n', encoding='utf-8')
    print(name, row['status'], flush=True)
    if not killed:
        print(output[-4000:], flush=True)
        sys.exit(1)
print('All', len(results), 'mutations killed; scratch restored and branch pins unchanged.', flush=True)
