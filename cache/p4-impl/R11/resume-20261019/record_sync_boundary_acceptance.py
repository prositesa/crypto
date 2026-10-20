from pathlib import Path
from datetime import datetime,timezone
import hashlib,json
root=Path(__file__).resolve().parents[4];here=Path(__file__).resolve().parent
proof=json.loads((here/'sync-boundary-final-runtime-review.json').read_bytes())
assert proof['all941TrackedExactBeforeAfter'] and proof['actualGate']['verdict']=='GREEN'
stamp=datetime.now(timezone.utc).isoformat();marker='SYNC BOUNDARY AND R11 GATE HYGIENE ACCEPTED'
counts=proof['actualGate']['counts'];a=counts['pytest-A'];b=counts['pytest-B']
assert a['passed']>21000 and b['passed']>21000
note=f'''- {marker} {stamp}; win-naji/main/Codex01a15a21; SAME active R11.
  Authoritative SYNC-OPENAI-BOUNDARY/run-0002 GREEN, exact existing ledger:
  pytest-A {a}; pytest-B {b}. Ruff/format/imports20/locks PASS;
  mypy now only6known ledger errors,9R11typing errors repaired without ledger edits.
  Minimal5path repair applied AFTER d3f4a21f claim+normalSYNC0+rootadoption:
  structural arity2 privateFinal constants in3sources; Optional narrowing and
  quoted bytes cast in2tests preserve actual invalid bytearray and all assertions.
  Whole3source normalizedAST equivalent; all old sync202source/132test bodies exact.
  Focused Linux sync174PASS; all16new Windows unique synccases PASS; affected
  risk/context/factory/native Windows139PASS. Original full Windows attempt
  remains99PASS3FAIL1SKIP/interrupted71incomplete, plus2PASSshort-path correction.
  First fullgate run-0001 remains INFRA unexpectedEOF; genuine static REDs kept.
  Root final-reader sync-boundary-final-runtime-review.json proves all941tracked
  bytes exact before/after run2 BEFORE this late HF/shared-memory bookkeeping.
  FILTER3 normalSYNC completed: up58/down0/conflicts0 then up0/down0/conflicts0;
  all85263old stat-cache entries revalidated. One old transient changed-reading
  skip cleared on nextsync. Existing CRYPTO sync restarted2oldwatchers->1filter3;
  same task definition, no new service. First scanner false hits6cacheblobs now
  reasonNone; exact selective publication still PENDING after this commit/SYNC.
  NEXT normalSYNC then explicit63path old-risk +54path maintenance publication
  proofs (sync-boundary-*-publication-input.json), including SAME2 Claude notes.
  Only then claim/adopt next finite PAPER/SIM configured-model custody5sources+
  2newtests. Proposals/candidates stay cache-only until claim commit/SYNC/adoption.
  Native risk-source custody remains HISTORICAL HOST_UTC_UNMAPPED. Configured
  rates will mean localmodelcustody only, not authenticated human/store/exchange
  fees/currentENTRY. FeeSource bridge/qualityUTC/guard/lifecycle/full69incl18P/
  compiler/mandatoryENTRY/recheck/durability/fullR11gate+mutations unfinished.
  No router deployment/newLIVE authority; same canonical checkout/branch/memory.

'''
backup=here/('sync-boundary-accepted-before-'+stamp.replace(':','').replace('.',''));backup.mkdir()
records=[]
def write(p,raw,expected_before):
 old=p.read_bytes();assert old==expected_before,"concurrent shared update before write"
 label=('memory-' if p.parent.name=='memory' else '')+p.name
 (backup/label).write_bytes(old)
 assert p.read_bytes()==old,'concurrent shared update'
 p.write_bytes(raw)
 records.append({'path':str(p),'before':hashlib.sha256(old).hexdigest(),'after':hashlib.sha256(raw).hexdigest()})
p=root/'docs/HANDOFF.md';old=p.read_bytes();assert marker.encode() not in old
pos=old.index(b'- ACTIVE SAME R11 gate hygiene claim ');raw=old[:pos]+note.encode()+old[pos:]
lines=raw.splitlines(keepends=True)
assert sum(line.startswith(b'| three-way sync, handoff docs, merge check |') for line in lines)==1
assert sum(line.startswith(b'| P4 chunk B ') for line in lines)==1
for i,line in enumerate(lines):
 if line.startswith(b'| three-way sync, handoff docs, merge check |'):
  lines[i]=b'| three-way sync, handoff docs, merge check | laptop win-naji, Codex successor 01a15a21-a1e7-7a20-af71-fa75846e9445 | SAME-task bounded scanner continuity repair +5path R11 gate hygiene GREEN SYNC-OPENAI-BOUNDARY/run-0002;174Linux sync/16new Windows sync/139affected Windows PASS; filter3 full rescan and normalSYNC0 done; exact63+54 selected publication proof NEXT. Original RED/INFRA preserved; no ledger edits. Earlier three-way work DONE. |\n'
 if line.startswith(b'| P4 chunk B '):
  assert line.count(b'continuity repair first;')==1
  lines[i]=line.replace(b'continuity repair first;',b'continuity repair GREEN; exact publication NEXT then same R11 config custody;',1)
write(p,b''.join(lines),old)
m=Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory')
for n in ('MEMORY.md','project_ai-trader-desktop.md'):
 p=m/n;old=p.read_bytes();assert marker.encode() not in old
 pos=old.index(b'CURRENT 2026-10-20T17:12:02.495852+00:00')
 write(p,old[:pos]+f'CURRENT {stamp} SAME continuity/gate hygiene GREEN; selected publication NEXT.\n'.encode()+note.encode()+old[pos:],old)
(here/'sync-boundary-accepted-handoff.json').write_text(json.dumps({'at':stamp,'files':records,'gateCounts':counts},indent=2)+'\n',encoding='utf8')
print(json.dumps({'updated':True,'files':len(records),'gateCounts':counts}))
