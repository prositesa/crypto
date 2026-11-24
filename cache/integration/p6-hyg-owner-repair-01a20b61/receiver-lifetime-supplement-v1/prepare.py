"""Build only a separate CACHE test supplement; never import product code."""
from pathlib import Path
import ast
import hashlib
import json

area = Path(__file__).resolve().parent
base = area.parent / 'assembly-v1'
relative = 'tests/unit/service/test_native_paper_receiver_reads.py'
before = (base / 'root/tree' / relative).read_bytes()
assert hashlib.sha256(before).hexdigest() == '965bde09e626917b0530a986fb8ee4c307bef4e0c65b688a718af43793899e0d'
assert (base / 'p5/tree' / relative).read_bytes() == before
text = before.decode().replace('from hashlib import sha256\n', 'from hashlib import sha256\nfrom threading import Event as ThreadEvent\n', 1)
text += (area / 'ADDITIONS.py.txt').read_text(encoding='utf-8')
ast.parse(text, filename=relative)
target = area / 'tree' / relative
target.parent.mkdir(parents=True, exist_ok=True)
target.write_text(text, encoding='utf-8', newline='\n')
print(json.dumps({'target': str(target), 'AST': 'GREEN', 'runtime': 'UNRUN'}))
