from pathlib import Path
import hashlib
import json
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
tree = root / '.claude/worktrees/codex-p4-hardening'
cache = root / '.cache/continuation-20261024/hardening-recovery/shared'
expected = {
    'risk_evaluate.py': '240e32d136c75089b1cf0d696a539deed5d6a603453a09f294d5bd4e7ea4d16e',
    'risk_verify.py': '449fe86a1e16d046b7f7394d9a54c8aeb1ff99f74504cc72582a04a71a514cb6',
}
receipt = {'before': {}, 'patches': [], 'after': {}, 'migration_fixes': [
    'Build effective LIMIT pool terms once for non-management MARKET, preserve native market lot step.',
    'Clear exact unit rows for management after substituting held margin/delta and zero incremental pool cost.',
]}
for name, pin in expected.items():
    source = tree / 'src/trader_domain' / name
    actual = hashlib.sha256(source.read_bytes()).hexdigest()
    assert actual == pin, (name, actual, pin)
    receipt['before'][name] = actual
for label in ('H1', 'H2'):
    patch = cache / (label + '-shared.patch')
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'apply', '--check', str(patch)], cwd=tree, check=True)
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'apply', str(patch)], cwd=tree, check=True)
    receipt['patches'].append({'label': label, 'sha256': hashlib.sha256(patch.read_bytes()).hexdigest()})

path = tree / 'src/trader_domain/risk_evaluate.py'
text = path.read_text(encoding='utf-8')
assert text.count('    pool_cost_per_unit_usd,\n') == 1
text = text.replace('    pool_cost_per_unit_usd,\n', '')
needle = '''    def _caps(self, leverage: int, *, point_quantity: Decimal | None = None) -> _Capped:
        candidate = cap_candidate(
'''
replacement = '''    def _caps(self, leverage: int, *, point_quantity: Decimal | None = None) -> _Capped:
        market_limit = self.intent.order_kind is OrderKind.MARKET and not self.management
        candidate = cap_candidate(
'''
assert text.count(needle) == 1
text = text.replace(needle, replacement)
needle = '            order_kind=self.intent.order_kind or OrderKind.LIMIT,\n'
assert text.count(needle) == 1
text = text.replace(needle, '            order_kind=OrderKind.LIMIT if market_limit else self.intent.order_kind or OrderKind.LIMIT,\n')
start = text.index('        if self.intent.order_kind is OrderKind.MARKET and not self.management:\n', text.index('    def _caps('))
end = text.index('        if candidate.pool_available is not None:\n', start)
text = text[:start] + '''        if market_limit:
            # R9 submits MARKET as LIMIT at the worst entry price: exact and reported pool
            # uses must both price that LIMIT, while sizing retains the MARKET lot step.
            candidate = replace(candidate, step=self.spec.market_step)
''' + text[end:]
assert text.count('                unit_margin_exact=None,\n') == 1
text = text.replace('                unit_margin_exact=None,\n', '''                # The held unit row differs from the entry row; retain conservative rounded
                # management caps rather than mixing it with the entry's exact uses.
                exact=None,
''')
path.write_text(text, encoding='utf-8', newline='\n')

verify = (tree / 'src/trader_domain/risk_verify.py').read_text(encoding='utf-8')
assert 'BracketSource.VENUE_PUBLIC_READ: 1' in verify
assert 'unit_margin_exact' not in text
for name in expected:
    receipt['after'][name] = hashlib.sha256((tree / 'src/trader_domain' / name).read_bytes()).hexdigest()
(cache / 'applied-result.json').write_text(json.dumps(receipt, indent=2) + '\n', encoding='utf-8')
print(json.dumps(receipt, indent=2))
