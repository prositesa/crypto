from pathlib import Path
from datetime import datetime, timezone
import difflib
import hashlib
import json

J = Path('C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/native-core-schema-export-proposal-v1/retained-startup-join-v1')
F = J.parent / 'proposal/freeze-v1'
A = J / 'author-v1'
name = 'src/trader/store/runtime.py'
old = (F/'base'/name).read_bytes().splitlines(keepends=True)
new = (F/'target'/name).read_bytes().splitlines(keepends=True)
current = (A/'base'/name).read_bytes().splitlines(keepends=True)
result = list(current)
def sha(raw): return hashlib.sha256(raw).hexdigest()
hunks = []
for group in reversed(list(difflib.SequenceMatcher(None, old, new, autojunk=False).get_grouped_opcodes(3))):
    a0,a1 = group[0][1],group[-1][2]
    b0,b1 = group[0][3],group[-1][4]
    if a0 < 50:
        continue
    before,after = old[a0:a1],new[b0:b1]
    positions = [at for at in range(len(result)-len(before)+1) if result[at:at+len(before)]==before]
    assert len(positions)==1,(a0,a1,len(positions))
    at=positions[0]
    result[at:at+len(before)] = after
    hunks.append({'old_lines':[a0+1,a1],'target_lines':[b0+1,b1],'current_at':at+1,'before_sha256':sha(b''.join(before)),'after_sha256':sha(b''.join(after))})
raw=b''.join(result)
def once(before,after):
    global raw
    if b'\r\n' not in raw:
        before, after = before.replace(b'\r\n', b'\n'), after.replace(b'\r\n', b'\n')
    assert raw.count(before)==1,before
    raw=raw.replace(before,after,1)
once(b'from types import MethodType\r\n',b'from types import FunctionType, MethodType\r\n')
once(b'from trader.store import Store\r\n',b'from trader.store import Store\r\nfrom trader.store import migrate as schema_migrate\r\n')
once(b'from trader.store.journal_db import DbJournal\r\n',b'from trader.store.journal_db import DbJournal\r\nfrom trader.store.market_schema import MarketSchemaOwner, validate_market_settings\r\nfrom trader.store.market_schema import _Failures as _MarketCloseFailures\r\nfrom trader.store.migrate import SchemaFact, observe_schema\r\nfrom trader.store.reader_thread import ReaderThread\r\n')
once(b'from trader_domain.risk_intent import RiskBook\r\n',b'from trader_domain.clock import NS_PER_MS\r\nfrom trader_domain.risk_intent import RiskBook\r\n')
once(b'    from trader.store.connection import WriterConnection\r\n',b'    from trader.store.connection import ReaderConnection, WriterConnection\r\n')
once(b'    from trader.store.migrate import SchemaFact\r\n',b'')
(A/'target'/name).write_bytes(raw)
patch=''.join(difflib.unified_diff([x.decode('utf-8') for x in current],raw.decode('utf-8').splitlines(keepends=True),fromfile='current-fab734/runtime.py',tofile='contextual-Meta-export/runtime.py'))
(A/'RUNTIME_CONTEXTUAL.patch').write_text(patch,encoding='utf-8')
record={'at':datetime.now(timezone.utc).isoformat(),'status':'CURRENT_RUNTIME_CONTEXTUAL_ONLY_NO_WHOLE_FILE_TRANSPLANT','lease_sha256':'4108908eccf795767644aa916e75bef3aedf805520eb5cfae68c0ce9ae60c518','hunks':list(reversed(hunks)),'imports':'six exact original Meta/schema imports combined with current R16 MethodType; sys and risk parent retained','result_sha256':sha(raw),'preparation_failure':'BEGIN_AUTHOR failed before any Runtime write because import group context had changed by R16; raw failure kept. Minimal contextual import composition here; no fallback whole-file transplant.'}
(A/'BEGIN.json').write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'runtime_sha':sha(raw),'contextual_hunks':len(hunks)},indent=2))
