import json
from pathlib import Path

Q = Path(__file__).parent
head = 'f33e96c5c9f07e0016d08ab28f9f8ff066e08a24'
old_head = '96538f3c0780fa56543802e923533cb10c9c98d0'
pg = (Q / 'PG_SUP9.py').read_text(encoding='utf-8')
assert pg.count(old_head) == 1
(Q / 'PG_SUP10.py').write_text(pg.replace('SUP9', 'SUP10').replace(old_head, head), encoding='utf-8', newline='\n')
scope = json.loads((Q / 'ABSENCE6B_SCOPE.json').read_text(encoding='utf-8'))
scope.update({'grade': 'ROOT_RELEASED_MEASURED_CAPTURED_CUT_REMEDY_FAILED1_PLUS_UNRUN5_ONLY', 'head': head, 'preserved': 'Actual965 originalconsumer correctedcut RED1/0 retained; one-node/import remedyf33, originalsixselectors/IDs/order/time/Count/oracles/testbytes exact. Source/RootREADY authority not granted.'})
(Q / 'ABSENCE6C_SCOPE.json').write_text(json.dumps(scope, indent=2) + '\n', encoding='utf-8', newline='\n')
helper = (Q / 'QUALIFY_ABSENCE6B.py').read_text(encoding='utf-8')
(Q / 'QUALIFY_ABSENCE6C.py').write_text(helper.replace('ABSENCE6B', 'ABSENCE6C'), encoding='utf-8', newline='\n')
native = (Q / 'RUN_ABSENCE6B.py').read_text(encoding='utf-8')
native = native.replace(old_head, head).replace('ABSENCE6B', 'ABSENCE6C').replace('SOURCE-ABSENCE6C-96538', 'SOURCE-ABSENCE6C-f33e9').replace('SUP9', 'SUP10')
native = native.replace('Raw-host fence product cause UNMEASURED.', 'Actual965 consumer raw-host domain mismatch cause MEASURED; after one-node/import remedyf33. No Source authority from primitive DATA.')
(Q / 'RUN_ABSENCE6C.py').write_text(native, encoding='utf-8', newline='\n')
print(head)
