import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
WT = ROOT / '.claude/worktrees/p5-native-reconciliation-runtime'
Q = Path(__file__).parent
head = subprocess.check_output(['git', '-C', str(WT), 'rev-parse', 'HEAD']).decode().strip()
assert head.startswith('84f6c9527')
old_head = 'f33e96c5c9f07e0016d08ab28f9f8ff066e08a24'
pg = (Q / 'PG_SUP10.py').read_text(encoding='utf-8')
assert pg.count(old_head) == 1
(Q / 'PG_SUP11.py').write_text(pg.replace('SUP10', 'SUP11').replace(old_head, head), encoding='utf-8', newline='\n')
scope = json.loads((Q / 'ABSENCE6C_SCOPE.json').read_text(encoding='utf-8'))
scope.update({'grade': 'ROOT_RELEASED_TESTONLY_COUNT_ORACLE_FAILED1_PLUS_UNRUN3_ONLY', 'head': head, 'literal_selectors_in_order': scope['literal_selectors_in_order'][2:], 'scope_cases': 4, 'test_sha256': hashlib.sha256((WT / 'tests/unit/execution/test_position_absence_cut.py').read_bytes()).hexdigest(), 'preserved': 'f33nativecorrectedoffset2PASS preserved/no replay; booloriginalcodec oracleRED1/3UNRUN retained. Only finite exact closedcodec oracle+SQLtotalchanges in existingCountnode changed; allproductf33exact. DATA not Source authority.'})
(Q / 'ABSENCE4_SCOPE.json').write_text(json.dumps(scope, indent=2) + '\n', encoding='utf-8', newline='\n')
helper = (Q / 'QUALIFY_ABSENCE6C.py').read_text(encoding='utf-8')
(Q / 'QUALIFY_ABSENCE4.py').write_text(helper.replace('ABSENCE6C', 'ABSENCE4'), encoding='utf-8', newline='\n')
native = (Q / 'RUN_ABSENCE6C.py').read_text(encoding='utf-8')
native = native.replace(old_head, head).replace('ABSENCE6C', 'ABSENCE4').replace('SOURCE-ABSENCE4-f33e9', 'SOURCE-ABSENCE4-84f6c').replace('SUP10', 'SUP11')
native = native.replace('ROOT_RELEASED_ORIGINAL_ABSENCE_CONSUMER_FAILED1_UNRUN5_ONLY', 'ROOT_RELEASED_COUNT_FINITE_ORACLE_FAILED1_UNRUN3_ONLY')
native = native.replace('Original915 absence positive-offset RED1/0 ROW_AUDIT_BOOK_REFUSED before consumer retained; failed1 plus unrun5 only.', 'Original915 setupRED and965consumerRED retained. Actualf33 correctedoffset2PASS not replayed; boolstrictcodec oracleRED1 plus3UNRUN now only4.')
(Q / 'RUN_ABSENCE4.py').write_text(native, encoding='utf-8', newline='\n')
print(head)
