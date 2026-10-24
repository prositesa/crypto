from pathlib import Path
import ast
import hashlib
import json
from datetime import datetime, timezone

root = Path('C:/Users/NSDAA/CRYPTO')
cache = root / '.cache/continuation-20261024'
linux = cache / 'linux-archives/P4-HARDENING-FOCUSED'
result = json.loads((linux / 'result.json').read_text(encoding='utf-8'))
assert result['exit'] == 0 and result['unchanged'] is True
assert result['head'] == '5851492d17d01f1d238c0f55bebb20d346bf930f'
line = next(row for row in (linux / 'run.log').read_text(encoding='utf-8').splitlines() if row.startswith('LINUX-GATE-RESULT '))
native = json.loads(line.split(' ', 1)[1])
assert native['steps']['pytest-B']['report']['outcomes'] == {'passed': 1007}
record = json.loads((cache / 'hardening-recovery/result.json').read_text(encoding='utf-8'))
record['status'] = 'FOCUSED_LINUX_GREEN_FULL_GATE_PENDING'
record['pr'] = 'https://github.com/prositesa/crypto/pull/8'
record['linux'] = {'source': result['head'], 'passed': 1007, 'failed': 0, 'skipped': 0,
                   'source_unchanged': True, 'files': 1187, 'report': native,
                   'result_sha256': hashlib.sha256((linux / 'result.json').read_bytes()).hexdigest()}
(cache / 'hardening-recovery/result.json').write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')
block = '''
- 2026-10-24, Codex 01a16a93 / win-naji: PR8 H1/H2 first focused LinuxB GREEN1007PASS,
  zero failures/skips, source5851492d17d01f1d238c0f55bebb20d346bf930f unchanged1187files.
  Actual native Python3.14.8 report in linux-archives/P4-HARDENING-FOCUSED/{result.json,run.log};
  14changed-kernel/evaluation/verifier/state/architecture paths. Reuse1007 unless a concrete new
  dependency changes; no full hardening/phase acceptance. DraftPR8 remains unmerged.
  R14OLD whole explicitly STOPPED after proving identical known-failing shared bytes:
  verified PID24696 killed to prevent queuedtools, ONLY Docker pytest-A/B IDs74652d3a/79093a08
  stopped. Child4294967295, source0525unchanged, acceptancecreditZERO. Immutable raw logs and
  whole-cancellation-{request,result}.json preserved. ARM46084/exec11785, thorough22320/exec80035,
  KR5 and other focused work were untouched. The shared3file native closure is now claimed
  in published44d0f6c1f; no duplicate obsolete whole gate should be launched. Next coherent
  integration full gate follows those focused repairs and existing branch assembly, main USER
  merge only. Sharedclaim/source/evidence are in canonical HANDOFF; same shared memory.
'''
marker = '## Now (latest checkpoint first; assistant/session ownership is on the work board)\n'
for folder in (root, root / '.claude/worktrees/codex-p4-hardening'):
    path = folder / 'docs/HANDOFF.md'
    text = path.read_text(encoding='utf-8')
    assert text.count(marker) == 1 and 'PR8 H1/H2 first focused LinuxB GREEN1007PASS' not in text
    path.write_text(text.replace(marker, marker + block), encoding='utf-8', newline='\n')

memory = Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_pr-workflow.md')
raw = memory.read_bytes()
tree = ast.parse((cache / 'update_hardening_memory.py').read_text(encoding='utf-8'))
old = next(ast.literal_eval(node.value) for node in tree.body if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'new' for t in node.targets))
new = b'''H1/H2 saved recovery source5851492d1 published draftPR8, same canonical worktree family.
755distinct Windows causal union independently audited via rawXML; original RED/INFRA kept.
First focused native LinuxB GREEN1007PASS/0fail/skip,1187sourcepins unchanged; exact archive
linux-archives/P4-HARDENING-FOCUSED. No full gate/ARM/phase acceptance. Bounded H1/H2 reviews
closed, code/math frozen; do not recreate/retest accepted native work without dependencychange.
Shared full-gate repairs CLAIM44d0f6c1f published/synced BEFORE edits. H1reviewer owns canonical
transport/__init__ + public_compositionUTF8; kr4review owns market_scope exactMVgrant checks;
mv14review owns KR1input LEGACY-BYTES4fields +nativeKrakenP5property oracle. Rootgit/docs only.
Root will assemble finished task branches on a REVIEW integration branch for one coherent
whole gate, rather than rerun separate obsolete whole sources. User still merges main only.'''
assert raw.count(old) == 1
raw = raw.replace(old, new)
old_jobs = b'''Original3wholegates stillactive: KR1 46756/exec69186 source336f; MV8 21556/exec31832 sourcec414;
KR5 39176/exec90055 sourcebf377. Read resultJSONs in canonicalcache beforepolling/restarting.'''
new_jobs = b'''KR1wholeRED source336f A/B32568PASS15FAIL3collect115skip,20newlegfindings; MV8wholeREDc414
A/B32366PASS12FAIL3collect115skip,14newlegfindings.34leg observations/13distinctnodeIDs/sixcauses
mapped in kr1/red-causal-overlap-matrix.json. KR5whole39176/exec90055 stillrunning aslastsample.
Use savedadf1config2row repair forMV8config+seed failures; no implementationredo. Read actual
resultJSONs beforepolling/restarting; known5fail/6mypy debt does not cover these new failures.'''
assert raw.count(old_jobs) == 1
raw = raw.replace(old_jobs, new_jobs)
old_r14 = b'R14wholegate24696/exec95598, ARM46084/exec11785, thorough22320/exec80035 queued6slotbound.'
new_r14 = b'''R14oldWHOLE24696 explicitlyCANCELLED4294967295/sourceunchanged/noacceptance after exactPID/
onlypytestA/Bcontainerproof; preserved whole-cancellation receipts. ARM46084/exec11785 and
thorough22320/exec80035 continued unchanged under6slotbound. No new limits or duplicatejobs.'''
assert raw.count(old_r14) == 1
raw = raw.replace(old_r14, new_r14)
raw = raw.replace(b'All PR4/5/6/7 unmerged;', b'All PR4/5/6/7/8 unmerged;')
memory.write_bytes(raw)
(cache / 'hardening-linux-docs-commit.txt').write_text('docs: record focused Linux success and obsolete gate cancellation\n', encoding='utf-8')
print('Recorded actual1007 Linux passes, exact cancelled gate and shared continuation in existing HANDOFF/memory.')
