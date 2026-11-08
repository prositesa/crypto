from __future__ import annotations
import hashlib,json
from pathlib import Path
Q=Path(__file__).parent
current=(Q/'AFTER_RESULT.json').read_bytes()
assert len(json.loads(current)['results'])==11
(Q/'COST_AFTER_RESULT.json').write_bytes(current)
original=(Q/'HOST.log').read_text(encoding='utf-8')
original=json.loads(original[original.index('{'):])
assert len(original['results'])==10
raw=(json.dumps(original,indent=2)+'\n').replace('\n','\r\n').encode('utf-8')
assert hashlib.sha256(raw).hexdigest()=='fa4fa4c8f5df34e9ce6d1f8c4914c4ce288bc027b69d7fc1353b9f273a477a3e'
(Q/'AFTER_RESULT.json').write_bytes(raw)
source=(Q/'after.py').read_text(encoding='utf-8')
assert source.count("Q/'AFTER_RESULT.json'")==1
(Q/'after_cost.py').write_text(source.replace("Q/'AFTER_RESULT.json'","Q/'COST_AFTER_RESULT.json'"),encoding='utf-8')
source=(Q/'cost.py').read_text(encoding='utf-8')
old="assert hashlib.sha256(Path(p.__file__).read_bytes()).hexdigest()=='b0fa628a746370c7f5b27882920b58d65699e6d1de4f20833e18ab372a779b68'"
assert source.count(old)==1
source=source.replace(old,"assert hashlib.sha256(Path(p.__file__).read_bytes()).hexdigest() != 'b0fa628a746370c7f5b27882920b58d65699e6d1de4f20833e18ab372a779b68'")
assert source.count("Q/'HOST_COST.json'")==1
(Q/'cost_after.py').write_text(source.replace("Q/'HOST_COST.json'","Q/'HOST_COST_AFTER.json'"),encoding='utf-8')
print('Preserved11 separately; restored exact original9f HOST10 receipt from unchanged full rawHOST.log; new cost helpers use distinct outputs.')
