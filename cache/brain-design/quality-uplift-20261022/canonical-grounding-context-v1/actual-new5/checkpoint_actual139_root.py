"""Update existing handoff/shared memory only after both actual139 audits closed."""
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
here = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
load = lambda p: json.loads(p.read_bytes())
git = lambda *a: subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *a], cwd=root).decode().strip()
reviews = {'actual139-root-completed-audit.json': '6beeea46293d119fc77860a066cd898004c587f8467cc323eccf15c2fca11a70',
    'actual139-independent-completed-peer-r11-v2.json': '2b40366305b5f83000b9d0ad008d7adf6085b58746b7eb5aaa6ea39dd6c79117'}
for n, d in reviews.items():
    assert sha(here / n) == d and load(here / n)['actual139_pass']
a = load(here / 'actual5-adoption.json')
pins = a['actual_expected976_pins']
assert len(pins) == 976 and all(sha(root / n) == d for n, d in pins.items())
assert all(sha(Path(n)) == d for n, d in a['shared_memory_pins'].items())
assert git('rev-parse', 'HEAD') == git('rev-parse', 'origin/main') == a['published_claim_head']
assert git('status', '--porcelain') == a['status_porcelain']
stamp = datetime.now(timezone.utc).astimezone(timezone(timedelta(hours=3))).strftime('%Y-%m-%d %H:%M')
hf = root / 'docs/HANDOFF.md'
old = hf.read_bytes()
marker = b'## Now (2026-10-19; Codex laptop sequential continuation; earlier context preserved below)'
at = old.index(b'\n', old.index(marker)) + 1
note = f'''
- {stamp} Riyadh SAME win-naji/Codex01a16039 ACTIVE. Exact canonical NEW5
  adopted under published982023ed claim627fb5bc; no other971 tracked byte changed.
  src/trader_domain/brain_grounding.py and brain_context.py are the canonical
  L0 source pair; full tests/unit/brain/test_brain_grounding.py/context.py use
  rawexact dispatch8fa028aa as tests/unit/brain/provider_dispatch_fixture.py only.
  Original reviewed logic/46testfunctions146asserts/importbindings retained;
  no harness production module/API duplicate, provider delivery or B6-B8 owner.
  Actual normal LinuxCLI R11-CANONICAL-GROUNDING-CONTEXT139/run0001 GREEN:
  full BOTH modules plus original importhygiene1 =139PASS,0FAIL/error/skip/deselect,
  Python3.14.8/imageb04f/B uid1000/HOME tester/snapshot9770skipped. Actual module
  sum138 observed;75/63 individual parameterized counts are AST forecast only,
  since gate does not record successful nodeids. Host6721a061; root6beeea46 +
  peer2b403663 CLOSED all976/SAME2/hashonly977/head/status BEFORE checkpoint.
  Peer hostraw suffix LF-vs-actualCRLF metadata stop preserved/corrected only;
  no source/test/runtime rerun or raw normalization. Preparation statics5GREEN3
  and fresh0test productionimport retained root8e5e061e/peer085872a9.
  NEXT commit5+existingHF and normal sync. Canonical component whole acceptance
  waits for combined authoritative whole AFTER nativequality architecture repair;
  old R11-NATIVE-QUALITY whole0001 RED/new4 remains immutable root5d0a+peer5b71.
  CACHE downward native operation metadata binding design uses existing guard
  empty-cell/runtime original-composition precedent; independent source review
  pending. No actual repair yet, no new waiver/dynamic-import disguise.
  Funding CMhistory9 remains draft556087fd, independent13a86fc4 found CFH-01:
  original BX-DC-18 requires tolerate-new-fields. Correct known factual projection
  must ignore unknown values after native keyshape validation, no semantic
  completeness claim; direct DTO exacttypes/original adjusted Decimal bounds.
  No funding implementation/tests/network/nativeauthority/prediction yet.
  FullR11/69/18P/ENTRY/economics INCOMPLETE; same main/project/SAME2, no model/
  account/mail/routerdeploy/retry/tuning/reset/paid action or new userdecision.
'''.encode()
backup = here / 'actual139-checkpoint-preimages'
backup.mkdir(exist_ok=False)
(backup / 'HANDOFF.md').write_bytes(old)
new = old[:at] + note + old[at:]
lines = new.split(b'\n')
hits = [i for i, s in enumerate(lines) if s.startswith(b'| P4 chunk B (R8-R14')]
assert len(hits) == 1
i = hits[0]
parts = lines[i].split(b' | ')
assert len(parts) == 3
ending = b'\r' if lines[i].endswith(b'\r') else b''
lines[i] = b' | '.join(parts[:2]) + b' | ACTIVE SAME R11 root01a16039/win-naji. Canonical NEW5 actual139GREEN root6beeea46+peer2b403663 CLOSED; commit/sync next. Nativequality whole0001 RED24241/9FAIL/3collect EACH/new4; architecture cache repair NEXT. Guardwhole0002 historicalaccepted. Combinedwhole/fullR11/69/18P/ENTRY/economics INCOMPLETE. |' + ending
new = b'\n'.join(lines)
assert hf.read_bytes() == old
hf.write_bytes(new)
memory = Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory')
index = memory / 'MEMORY.md'
old_index = index.read_bytes()
(backup / index.name).write_bytes(old_index)
end = old_index.index(b'\n')
ending = old_index[:end][len(old_index[:end].rstrip(b'\r')):] + b'\n'
new_index = b'- [AI trader desktop app](project_ai-trader-desktop.md) - SAME R11 canonicalNEW5 actual139GREEN root+peer; nativequality WHOLE RED/new4 architecture-docs repair next; combinedwhole/fullR11 incomplete; v6FAILED/causeUNKNOWN (2026-10-22)' + ending + old_index[end+1:]
assert index.read_bytes() == old_index
index.write_bytes(new_index)
topic = memory / 'project_ai-trader-desktop.md'
old_topic = topic.read_bytes()
(backup / topic.name).write_bytes(old_topic)
memory_note = f'\nSAME {stamp} root01a16039 ACTIVE: canonicalNEW5 installed exact under982claim; fullactual139GREEN(host6721/root6bee/peer2b40),976/SAME2/977freezeclosed. Full138module-sum+HYG1 observed; individual75/63ASTforecast only. Nextcommit5+HF/sync; combinedwhole waits nativequality reverse-import/doc repair. OriginalqualitywholeRED immutable. Fundingdraft9 CFH01requires unknownfield tolerance; no implementation/nativepair. FullR11/69/18P/ENTRY/economics INCOMPLETE; sameproject/main/memory.\n'.encode()
assert topic.read_bytes() == old_topic
topic.write_bytes(old_topic + memory_note)
assert all(sha(root / n) == d for n, d in pins.items() if n != 'docs/HANDOFF.md')
out = here / 'actual139-checkpoint.json'
assert not out.exists()
out.write_text(json.dumps({'status': 'ACTUAL139_CLOSED_CHECKPOINT', 'reviews': reviews,
    'other975_actual_bytes_unchanged': True, 'handoff_sha256': sha(hf),
    'shared_memory_pins': {str(memory / n): sha(memory / n) for n in ['MEMORY.md', 'project_ai-trader-desktop.md']},
    'next': 'Commit exact5+existingHF then sync; architecture cache repair and combined gate remain.'}, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'receipt': str(out), 'sha256': sha(out)}))
