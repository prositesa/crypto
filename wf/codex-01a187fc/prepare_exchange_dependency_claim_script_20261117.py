from pathlib import Path
import hashlib

R = Path('C:/Users/NSDAA/CRYPTO')
source = R / '_wf/codex-01a187fc/claim_stream_contract_family_dependency_20261117.py'
target = R / '_wf/codex-01a187fc/claim_stream_exchange_models_dependency_20261117.py'
raw = source.read_text(encoding='utf-8')
changes = [
    ('contract-family-addendum-v1', 'exchange-models-addendum-v1'),
    ('c2d2b98812ca9d2f4d1147e7db0511fa4293beaa', '06c6b15e86d34668452b2197d1d550ee468a8d22'),
    ('src/trader_domain/contract_family.py', 'src/trader_domain/exchange_models.py'),
    ('MARKET_CONTRACT_FAMILY_ORIGINALS', 'MARKET_EXCHANGE_MODELS_ORIGINALS'),
    ('Strict Mypy: Core200 market_models imports MARKET_EXCHANGE_MODELS_ORIGINALS absent in HTTP199 contract_family.',
     'Strict Mypy003: Core200 contract_family imports MARKET_EXCHANGE_MODELS_ORIGINALS absent in HTTP199 exchange_models; its sole first-party clock input is held.'),
    ('exact seventh dependency', 'exact eighth dependency'),
    (".replace('six Core200 dependencies exact', 'seven Core200 dependencies exact; contract_family copy addendum before edit')",
     ".replace('seven Core200 dependencies exact; contract_family copy addendum before edit', 'eight Core200 dependencies exact; both domain witness copy addenda before edit')"),
    ('Claim exact market contract-family dependency before cache join',
     'Claim exact market exchange-model dependency before cache join'),
]
for before, after in changes:
    expected = 2 if before == 'MARKET_CONTRACT_FAMILY_ORIGINALS' else 1
    assert raw.count(before) == expected, (before, raw.count(before))
    raw = raw.replace(before, after)
needle = "assert pins['HTTP199']['sha256'] != pins['Core200']['sha256']"
assert raw.count(needle) == 1
raw = raw.replace(needle, needle + "\nassert pins['Core200']['sha256'] == 'b5aa7b32a8a92d6b4b8bfc1ba3cc75176fa8d5b358120a827373b5a77d765222'\nassert git(W, 'show', OLD + ':src/trader_domain/clock.py') == git(M, 'show', MH + ':src/trader_domain/clock.py')")
with target.open('x', encoding='utf-8', newline='\n') as f:
    f.write(raw)
print('SCRIPT_SHA256', hashlib.sha256(target.read_bytes()).hexdigest())
