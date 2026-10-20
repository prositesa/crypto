from pathlib import Path
from datetime import datetime, timezone
import hashlib,json
root=Path(__file__).resolve().parents[4];here=Path(__file__).resolve().parent
stamp=datetime.now(timezone.utc).isoformat();marker='ACTIVE SAME R11 gate hygiene claim'
note=f'''- {marker} {stamp}; win-naji/main/Codex01a15a21.
  WIDEN existing maintenance scope BEFORE product edits: two already-claimed R11
  typing tests PLUS src/trader/adapters/binance/market_client.py,
  src/trader/admin/ctl/market_source.py and src/trader_domain/market_source.py.
  R11-GATE-ARCH-DIAG/run-0001 A:502PASS/2FAIL; vault boundary is existing ledger,
  NEW HYG4 tripwire lists3 PLR2004 suppressions in those3source files. Replace
  ONLY structural pair/tuple-annotation arity2 by private Final constants; keep
  all SLF rules, economic formulas/limits and old behavior. Candidate2e4e3e12
  already has whole3module AST equivalence after exact declared constant inline.
  Type candidate81b51bfc preserves all old assertions and actual invalid bytearray.
  Actual5paths remain UNEDITED. Claim commit+normalSYNC+rootadoption still required
  before applying either reviewed cache-only patch. No other active owner found.
  Scanner source2 c6e2b6d7 passed174 complete Linux A and16 new unique Windows;
  full gate remains INFRA unexpectedEOF,9typing and HYG4 still unresolved.
  Initial filter3 normalSYNC PID21796 still RUNNING, revalidating prior85263
  cache entries/~2.02GB; no claim that new evidence publication is complete.
  Existing CRYPTO sync task restarted2oldwatchers->1 PID24900 with verified
  foreground lock held by21796; task definition unchanged, new filter3 loaded.
  NEXT finish that rescan, sync this widened claim and rootadopt, apply only
  reviewed5path repairs, focused checks +authoritative full Linux gate retry,
  then exact selective publication proof. No ledger edits or router/LIVE grant.
  Fee-config ownership proposalv2 is cache-only reviewed/unadopted; no FeeSource
  bridge/fee-age policy/new current InstrumentSource/fullR11 acceptance.

'''
backup=here/('gate-hygiene-claim-before-'+stamp.replace(':','').replace('.',''));backup.mkdir()
records=[]
def change(p,data):
 old=p.read_bytes();(backup/(('memory-' if p.parent.name=='memory' else '')+p.name)).write_bytes(old);p.write_bytes(data)
 records.append({'path':str(p),'before':hashlib.sha256(old).hexdigest(),'after':hashlib.sha256(data).hexdigest()})
p=root/'docs/HANDOFF.md';raw=p.read_bytes();assert marker.encode() not in raw
pos=raw.index(b'- ACTIVE SAME sync gate-debt repair ');raw=raw[:pos]+note.encode()+raw[pos:]
lines=raw.splitlines(keepends=True)
for i,line in enumerate(lines):
 if line.startswith(b'| three-way sync, handoff docs, merge check |'):
  lines[i]=line.replace(b'9R11typing repairs claimed in existing2test modules, claim/sync before edits.',b'9R11typing existing2tests +3source structural-arity HYG4 repair claimed; no ledger changes; claim/sync before edits.',1)
change(p,b''.join(lines))
m=Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory')
for n in ('MEMORY.md','project_ai-trader-desktop.md'):
 p=m/n;raw=p.read_bytes();assert marker.encode() not in raw
 pos=raw.index(b'CURRENT 2026-10-20T16:52:22.058925+00:00 ACTIVE SAME')
 change(p,raw[:pos]+f'CURRENT {stamp} ACTIVE SAME5path gate-hygiene claim, before edits.\n'.encode()+note.encode()+raw[pos:])
(here/'gate-hygiene-claim.json').write_text(json.dumps({'at':stamp,'files':records},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'claimed':True,'at':stamp}))
