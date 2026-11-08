from pathlib import Path
import ast
import hashlib
import json
import sys

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p5-paper-market-quantity'
Q=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/paper-native-issuer-v1/native-fresh-startup-preflight-v1/market-lot-fidelity-v1';Q.mkdir(parents=True,exist_ok=True)
files=['src/trader_domain/venue_profile.py','src/trader_domain/venue_core.py','tests/unit/sim/test_venue_profile.py','tests/unit/sim/test_venue_core.py']
for name in files:
 data=(W/name).read_bytes();assert data==(R/name).read_bytes(),name
 (Q/('ORIGINAL_'+Path(name).name)).write_bytes(data)
tree=ast.parse((W/'tests/unit/sim/__init__.py').read_text(encoding='utf-8'));assert any(isinstance(x,ast.FunctionDef) and x.name=='profile' for x in tree.body)
sys.path[:0]=[str(W/'src'),str(W)]
from tests.unit.sim import profile
import tests.unit.sim as fixture
import trader_domain.venue_profile as module
assert Path(fixture.__file__).resolve()==(W/'tests/unit/sim/__init__.py').resolve()
assert Path(module.__file__).resolve()==(W/'src/trader_domain/venue_profile.py').resolve()
hashes={str(inverse):hashlib.sha256(profile(inverse=inverse).model_dump_json().encode('utf-8')).hexdigest() for inverse in (False,True)}
record={'purpose':'HOST_ONLY original immutable profile wire compatibility baseline, not native/gate/performance acceptance','python':sys.version,'legacy_json_sha256':hashes,'source':{name:hashlib.sha256((W/name).read_bytes()).hexdigest() for name in files}}
(Q/'LEGACY_SERIALIZATION_BASELINE.json').write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8');print(json.dumps(record))
