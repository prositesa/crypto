from pathlib import Path
from datetime import datetime, timezone
import hashlib,json
root=Path(__file__).resolve().parents[4]
here=Path(__file__).resolve().parent
stamp=datetime.now(timezone.utc).isoformat()
marker='ACTIVE SAME sync gate-debt repair'
note=f'''- {marker} {stamp}; win-naji/main/Codex01a15a21.
  Sync boundary2-file source remains d622a2ed/fb0191a6; all16 NEW unique Windows
  cases PASS (14 first+2 short-path correction); original whole Windows attempt
  remains99PASS3FAIL1SKIP+interrupted/71 named cases incomplete. Original logs
  retained;2old POSIX-specific failures and long-memory-path firstFAIL explicit.
  Full authoritative SYNC-OPENAI-BOUNDARY/run-0001 is INFRA, NOT GREEN: Docker
  unexpectedEOF at52percent prevented both final pytest reports. First pre-run
  image failure was daemon-off; host daemon was29.8.2 before /29.9.1 afterward.
  Tools Ruff/format/imports20/locks PASS; mypy15 includes6known ledger+9R11 test
  typing debt in test_r11_context_v2.py and test_reservation_factory.py. No ledger
  edits or relaxed assertions. All941 tracked before/after EXACT at readback.
  Claim NOW extends only to those2 existing test files for minimal truthful type
  repairs (Optional narrowing / runtime-invalid bytearray cast). Other source
  owners are this same sequential R11 claim; independent review found no logic
  defect. This claim commit+normalSYNC+rootadoption MUST precede their edits.
  Next: repair9types, focused2module checks and authoritative full Linux retry;
  then normalSYNC+explicit63path publication of prior native risk evidence/SAME2.
  Docker runtime ready again; no native291/296 test reruns or router/LIVE authority.
  Config/fee proposalv1 is CACHE ONLY/unadopted; full R11/ENTRY still incomplete.

'''
backup=here/('sync-gate-debt-before-'+stamp.replace(':','').replace('.',''))
backup.mkdir()
records=[]
def change(path,data):
 original=path.read_bytes()
 target=backup/(('memory-' if path.parent.name=='memory' else '')+path.name)
 target.write_bytes(original)
 path.write_bytes(data)
 records.append({'path':str(path),'before':hashlib.sha256(original).hexdigest(),'after':hashlib.sha256(data).hexdigest()})
hf=root/'docs/HANDOFF.md'
raw=hf.read_bytes(); assert marker.encode() not in raw
first=b'- ACTIVE SAME-TASK RESUME '
pos=raw.index(first)
raw=raw[:pos]+note.encode()+raw[pos:]
lines=raw.splitlines(keepends=True)
for i,line in enumerate(lines):
 if line.startswith(b'| three-way sync, handoff docs, merge check |'):
  lines[i]=line.replace(b'ACTIVE SAME-task continuity prerequisite',b'ACTIVE SAME-task continuity + R11 test typing prerequisite',1).replace(b'claim/sync before source edits.',b'Windows new16PASS; full gate INFRA/DockerEOF;9R11typing repairs claimed in existing2test modules, claim/sync before edits.',1)
change(hf,b''.join(lines))
memory=Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory')
for name in ('MEMORY.md','project_ai-trader-desktop.md'):
 path=memory/name; raw=path.read_bytes(); assert marker.encode() not in raw
 pos=raw.index(b'CURRENT 2026-10-20T16:30:34.831300+00:00 ACTIVE SAME')
 change(path,raw[:pos]+f'CURRENT {stamp} ACTIVE SAME gate-debt repair; full gate INFRA not accepted.\n'.encode()+note.encode()+raw[pos:])
(here/'sync-gate-debt-claim.json').write_text(json.dumps({'at':stamp,'files':records},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'claimed':True,'at':stamp}))
