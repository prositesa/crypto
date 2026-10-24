import ast
import hashlib
import json
from pathlib import Path

tree = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/codex-p5-e0-guardrails')
paths = ('src/trader/adapters/base/transport/signing.py',
         'src/trader/adapters/base/transport/hmac_key.py', 'src/trader/admin/vault/keypairs.py',
         'src/trader/adapters/binance/client.py')
print(json.dumps({path: hashlib.sha256(ast.dump(ast.parse((tree / path).read_bytes()),
                                                    include_attributes=False).encode('utf-8')).hexdigest()
                  for path in paths}, indent=2))
