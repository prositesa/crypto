from pathlib import Path
import json
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
cache = root / '.cache/continuation-20261024'
jobs = {}
for label in ['OWN20-0431127', 'R10-0431127']:
    jobs[label] = json.loads((cache / ('h4-execution/launchers/' + label + '-process.json')).read_bytes())
block = '''
- 2026-10-24, Codex01a16a93 / win-naji: H4 FIRST TWO NATIVE PACKS RELEASED AND RUNNING.
  Cache-only driver source/root review closed; bounded runtime validation independently closed
  fe863ed9: one green6-case baseline, four fresh PIDs17/24/31/38, genuine4callAssertionErrors,
  AST-equivalent survivor6PASS, actual import-error child3/0credit. All3 byte/inventory restores,
 21 successful /work origins and complete1257 before/after maps verified; immutable source0431127.
  Intentional validation host launcher3 is expected; Docker inner process0 is a separate status.
  Validation earns0 H4 credit. Original raw and frozen bundle9a83048e remain preserved.

  Own20 source/witness/novelty review c1dbf507 independently CLOSED, root read all exact edits.
  Rebound catalogue2720047a retains24 rows:20 direct READY,3 conditional reserves+OWN08 BLOCKED.
  R10 reviewer repaired provenance dispositions (2 original SESSION-NS E/V equivalents stay0),
  preserved all58 rows, reviewed52 current primary functions and exact P5 reanchors:56READY.
  Both packs use source0431127/1257 archivef8b3537, unchanged6slots/7200/300/gate profile,
  separate offline containers/private /work, fresh Python per baseline/mutant and exact restores.
  ACTUAL JOBS: OWN20-0431127 PID28460/exec35314, frozen bundled78496fe;
  R10-0431127 PID14236/exec64762, frozen bundle4a9eafa3. Do not start duplicates.
  Read h4-execution/launchers/<label>-result.json and runs/<label>/results.json first;
  terminal receipts supersede this running checkpoint. MV14 owns independent own20 raw audit,
  handoff_audit owns independent R10 raw audit; root owns Git/HANDOFF/publication.
  All actual H4 kills remain unaccepted until causal raw review; this is not H4/full phase GREEN.
  Other static inventories preserved: R0-R8 206 pending final review; R9 normalization ongoing;
  R11 bounded11READY/457BLOCKED +41 historical exclusion witnesses, no resurrection;
  remaining102main rows98READY/4numeric-trap BLOCKED, plus8 duplicate report witnesses0credit.
  NEXT await only these two native results, review real failures and full restores, then continue
  genuinely unexecuted packs. Never repeat closed234/H3177/R14three10000 or obsolete whole gates.
'''
message = cache / 'h4-execution/running-message.txt'
message.write_text('docs: record validated H4 driver and two active native packs\n', encoding='utf-8')
record = []
for tree, branch in [(root, 'claude/project-status-remaining-dd262f'), (root / '.claude/worktrees/codex-phase4-integration', 'codex/phase4-integration')]:
    def git(*args):
        return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=tree, text=True).strip()
    assert git('branch', '--show-current') == branch and not git('status', '--porcelain=v1')
    path = tree / 'docs/HANDOFF.md'
    text = path.read_text(encoding='utf-8')
    assert 'H4 FIRST TWO NATIVE PACKS RELEASED AND RUNNING' not in text
    marker = next(line for line in text.splitlines() if line.startswith('## Now (')) + '\n'
    text = text.replace(marker, marker + block, 1)
    old = next(line for line in text.splitlines() if line.startswith('| P4 H4 final mutation campaign |'))
    text = text.replace(old, '| P4 H4 final mutation campaign | win-naji; Codex01a16a93 ROOT / handoff_audit / kr4_review / mv14c_review; PR9 | ACTIVE actual native own20 PID28460/exec35314 and R10 PID14236/exec64762 on immutable0431127, driver validation independently closed. Read terminal results before starting anything; fresh kills/remaining tables/H4 gate and V still pending. |', 1)
    path.write_text(text, encoding='utf-8', newline='\n')
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'add', '--', 'docs/HANDOFF.md'], cwd=tree, check=True)
    assert git('diff', '--cached', '--name-only') == 'docs/HANDOFF.md'
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'commit', '-F', str(message)], cwd=tree, check=True)
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'push', 'origin', branch], cwd=tree, check=True)
    record.append({'branch': branch, 'head': git('rev-parse', 'HEAD')})
memory = Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_pr-workflow.md')
text = memory.read_text(encoding='utf-8')
assert 'LATEST H4 two actual native packs RUNNING' not in text
memory.write_text(text + '\n\n2026-10-24 LATEST H4 two actual native packs RUNNING on0431127/1257, no source edits.\nDriver validation3expectedoutcomes independentlyCLOSEDfe863ed9,0H4credit. Own20novelty/witness\nreviewc1dbf507CLOSED; bundle d78496fe, PID28460/exec35314,20ready4blocked. R10 bundle4a9eafa3,\nPID14236/exec64762,56ready2originalequiv0credit. Actual job manifests/results in shared cache\nh4-execution/{launchers,runs}/<label>; do not startduplicates; terminalreceipts overrideRUNNING.\nMV14independentauditsown20; handoffR10; rootallGit. Noactualkillaccepteduntilprimary/raw/restore\nreviews. Otherpack inventories preserved withBLOCKEDdebt. H4gate/finalV/productionfacts stillopen.\n', encoding='utf-8', newline='\n')
(cache / 'h4-execution/running-checkpoints.json').write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')
print(json.dumps(record), flush=True)
