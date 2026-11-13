"""Copy frozen prior test into a NEW cache repair; never touch physical files."""
from pathlib import Path
import hashlib
import json

E = Path(__file__).parent
name = 'tests/unit/store/test_paper_primary_effect_completion_v2.py'
original = (E / 'delivery' / name).read_bytes()
assert hashlib.sha256(original).hexdigest() == 'dc5dd5104fd9bf2b9c8dbc255426da8f3a096f38810fb4a1b477541179e7c5bd'
repair = E / 'control-gap-repair-v1'
target = repair / 'candidate' / name
target.parent.mkdir(parents=True, exist_ok=True)
assert not target.exists()
target.write_bytes(original)
(repair / 'CLAIM.json').write_text(json.dumps({'owner': '/root/recovery_source', 'scope': 'TEST_ONLY exact independent-review2 DATA-predicate gaps; no product/source/physical/Git/runtime expansion', 'old_test_sha256': hashlib.sha256(original).hexdigest(), 'retained_source_sha256': '91b68cb3aad9fe0c32720aaccbdb942b5964d90584cba81cd4e292f92c57c1de', 'runtime': 'UNRUN-PENDING-LINUX'}, indent=2) + '\n', encoding='utf-8')
print(target)
