from pathlib import Path
import json

R = Path('C:/Users/NSDAA/CRYPTO')
N = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1/typed-copy-contributor-v1/row-copy-v1/schedule-preinvoke-v1/stack-location-v1/output-preserve-v1/DIAG-PAPER-STACK0EAC-ARM-A/fresh-annotations-v1/schedule-phase-oracle-v1/DIAG-PAPER-FRESH71D-ARM-A'
X = Path('\\\\?\\' + str(N))
actual = json.loads((X / 'ROOT_ACTUAL_RESULT.json').read_bytes())
for failure in actual['failures']:
    print('FAILURE_KEYS', list(failure))
    if failure['kind'] == 'failed':
        for segment in '\n'.join(failure['lines']).split('; '):
            print('SUBJECT', segment[:4000])
    for key, value in failure.items():
        if isinstance(value, list):
            print('ITEM', key, 'COUNT', len(value))
            for line in value[:45]:
                print(str(line)[:650])
            if len(value) > 45:
                print('...')
                for line in value[-20:]:
                    print(str(line)[:650])
        else:
            print(key, str(value)[:1000])
raw = (X / 'actual-results/router-pytest-A.log').read_text(encoding='utf-8')
for line in raw.splitlines():
    if 'Failed: actual native history/quality unavailable;' in line and line.startswith('E '):
        for segment in line.split('; '):
            print('RAW_SUBJECT', segment[:24000])
        break
for line in raw.splitlines():
    if any(tag in line for tag in ['PAPER_PAGE_TRACE', 'PAPER_MARKET', 'PAPER_CALL_COST', 'PAPER_CLOCK', 'NATIVE_', 'BOOTSTRAP', 'RISK_INTAKE', 'P4_']):
        print('METADATA_LINE', line[:9000])
