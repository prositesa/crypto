from __future__ import annotations
import ast
import hashlib
import json
from pathlib import Path

ROOT=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-architecture-reconcile-01a20b61')
OUT=Path('C:/Users/NSDAA/CRYPTO/.cache/integration/p6-architecture-reconcile-01a20b61/cleanup-mutant-target-v4')
guard=OUT/'SOURCE-GUARD.json';old=hashlib.sha256(guard.read_bytes()).hexdigest()
record=json.loads(guard.read_bytes())
tree=ast.parse((ROOT/'src/trader_dash/server.py').read_bytes())
lines=[node.lineno for node in ast.walk(tree) if isinstance(node,ast.Call) and ast.unparse(node)=='os.close(descriptor)']
assert min(lines)==66 and record['old_first_global_close_line']==77
record['old_first_global_close_line']=min(lines)
guard.write_bytes((json.dumps(record,indent=2,sort_keys=True)+'\n').encode())
digest=hashlib.sha256(guard.read_bytes()).hexdigest()
path=ROOT/'docs/HANDOFF.md';raw=path.read_bytes();assert raw.count(old.encode())==1;path.write_bytes(raw.replace(old.encode(),digest.encode(),1))
print(json.dumps({'guard_sha256':digest,'actual_source_text_first_close_line':min(lines),'note':'AST walk order is breadth-first; source order is minimum lineno. Product/test source unchanged.'}))
