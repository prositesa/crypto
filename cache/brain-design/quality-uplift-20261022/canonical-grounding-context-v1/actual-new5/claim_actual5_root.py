"""Publish a precise NEW5 substep under the existing SAME R11 claim."""
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
here = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
git = lambda *a: subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *a], cwd=root).decode().strip()
assert not git('status', '--porcelain')
assert git('rev-parse', 'HEAD') == git('rev-parse', 'origin/main')
reviews = {'completed-preparation-root-review.json': '8e5e061e5232b71a16b7fb4a26c75d652fd5eaf55af4817a076d927a506c3650',
    'completed-preparation-independent-peer-r11-v1.json': '085872a9399a88dadf2e5722db747865e709d5be4832d37ac1cefddf3583406b'}
assert all(sha(here / n) == d for n, d in reviews.items())
packet = json.loads((here / 'packet.json').read_bytes())
paths = {row['path']: row['sha256'] for row in packet['candidate5_for_future_root_claim']}
assert len(paths) == 5 and all(not (root / name).exists() for name in paths)
tracked = git('ls-files').splitlines()
assert len(tracked) == 971
pins = {name: sha(root / name) for name in tracked}
stamp = datetime.now(timezone.utc).astimezone(timezone(timedelta(hours=3))).strftime('%Y-%m-%d %H:%M')
hf = root / 'docs/HANDOFF.md'
old = hf.read_bytes()
marker = b'## Now (2026-10-19; Codex laptop sequential continuation; earlier context preserved below)'
at = old.index(b'\n', old.index(marker)) + 1
text = f'''
- {stamp} Riyadh SAME win-naji/Codex01a16039 exact NEW5 adoption claim,
  still the SAME R11 work: canonical EvidencePack grounding/context installation
  proceeds independently while CACHE nativequality architecture repair is designed.
  All FIVE currently absent, no other session owns them. Exact final paths/SHA256:
'''
for name, digest in paths.items():
    text += f'  {name} {digest}\n'
text += '''  Root8e5e061e+peer085872a9 CLOSED preparation31/base26/151+37pins,
  inverseAST46functions146asserts, original fixture8fa028aa in TESTS only,
  statics3/originalHYGscope0 and fresh production import ZEROtests. Rootauditor
  rawfilename/label metadata stops preserved; no source/test/runtime rerun.
  No product logic change from reviewed canonical CACHE pair; only module
  Cache-only docprefix2 removed and testdispatch import2 relocated/sorted.
  NEXT commit+sync THIS claim before creating exact5; run full ACTUAL grounding/
  context modules (forecast138 cases) plus original importhygiene1 through normal
  LinuxCLI, then root+peer audit. No donation of earlier CACHE33/old138 evidence.
  Nativequality whole0001 remains RED/new4, root5d0a+peer5b71 CLOSED. Combined
  authoritative whole waits for architecture repair; no component/R11/69/18P/
  B6-B8 provider/journal/READY/STRONG/model-quality/economic acceptance yet.
'''
new = old[:at] + text.encode() + old[at:]
backup = here / 'actual-claim-preimages'
backup.mkdir(exist_ok=False)
(backup / 'HANDOFF.md').write_bytes(old)
assert hf.read_bytes() == old
hf.write_bytes(new)
memory = Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory')
topic = memory / 'project_ai-trader-desktop.md'
old_topic = topic.read_bytes()
(backup / topic.name).write_bytes(old_topic)
note = f'\nSAME {stamp} root01a16039 ACTIVE exactcanonicalNEW5 claim in existingHF; root8e5e/peer0858 preparationCLOSED; nextclaimcommit+sync/adopt5/fullactual138+HYG1. NativequalitywholeRED kept; architecturecache repairparallel, combinedwholepending/noR11acceptance.\n'.encode()
# Append preserves every frontmatter and earlier entry byte.
assert topic.read_bytes() == old_topic
topic.write_bytes(old_topic + note)
assert all(sha(root / n) == d for n, d in pins.items() if n != 'docs/HANDOFF.md')
out = here / 'actual5-claim.json'
assert not out.exists()
out.write_text(json.dumps({'status': 'EXACT5_CLAIM_REQUIRES_COMMIT_SYNC_BEFORE_ADOPTION',
    'prior_head': git('rev-parse', 'HEAD'), 'candidate5': paths, 'reviews': reviews,
    'preclaim_tracked971_pins': pins, 'postclaim_shared_memory_pins': {str(memory / n): sha(memory / n) for n in ['MEMORY.md', 'project_ai-trader-desktop.md']},
    'handoff_sha256': sha(hf), 'next': 'Commit+sync; verify published clean then exact NEW5 only and actual full138+HYG1.'}, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'receipt': str(out), 'sha256': sha(out)}))
