from pathlib import Path
import json
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
tree = root / '.claude/worktrees/kimi-p6-chatgpt'
def git(place, *args):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=place, text=True, encoding='utf-8').strip()

block = '''
- 2026-10-24, Codex01a16a93 ROOT / win-naji: P6 existing claim delegated, no new lane.
  mv14c_review owns ONLY cli_fixtures.py/test_fixture_conformance.py and
  tests/fixtures/brain/README.md + new tests/fixtures/brain/grok_cli/**; grok/** in earlier
  claim was a directory-spelling error (the loader uses provider.value). ROOT keeps spec/config.
  Parser three paths and prep four paths are FROZEN/staticGREEN, awaiting coherent native run.
  Preserve old providers' matrix expectations and fixture bytes; Grok derives only from saved
  sanitized captures, with independent reasons and honest synthetic negatives. No service calls.
  Phase5 full E0 source release delivered after sync43211 EXIT0; same nine owned paths.
  Latest user's proposed R9 equality-three work is already implemented and accepted; no replay.
  P4 immutable97e sequential pair75901 and property shards94629 continue, phase acceptance OPEN.
'''
heads = {}
for place, branch in [(tree, 'kimi/p6-chatgpt-provider'), (root, 'claude/project-status-remaining-dd262f')]:
    assert git(place, 'branch', '--show-current') == branch
    assert not git(place, 'diff', '--cached', '--name-only')
    assert 'docs/HANDOFF.md' not in git(place, 'diff', '--name-only').splitlines()
    p = place / 'docs/HANDOFF.md'
    before = p.read_text(encoding='utf-8')
    assert 'P6 existing claim delegated, no new lane.' not in before
    marker = next(line for line in before.splitlines() if line.startswith('## Now (')) + '\n'
    after = before.replace(marker, marker + block, 1)
    after = after.replace('ROOT corpus tests/fixtures/brain/grok/**+brainREADME,', 'mv14c_review corpus tests/fixtures/brain/grok_cli/**+brainREADME,', 1)
    assert p.read_text(encoding='utf-8') == before
    p.write_text(after, encoding='utf-8', newline='\n')
    subprocess.run(['git','-c','core.fsmonitor=false','add','--','docs/HANDOFF.md'], cwd=place, check=True)
    assert git(place,'diff','--cached','--name-only') == 'docs/HANDOFF.md'
    subprocess.run(['git','-c','core.fsmonitor=false','commit','-m','docs: assign Grok corpus continuation and retain completed R9 proof'], cwd=place, check=True)
    subprocess.run(['git','-c','core.fsmonitor=false','push','origin',branch], cwd=place, check=True)
    heads[branch] = git(place,'rev-parse','HEAD')
out = root / '.cache/continuation-20261024/phase6-grok-continuation/corpus-delegation.json'
with out.open('x',encoding='utf-8') as f:
    json.dump({'heads':heads,'delegated':'mv14c_review','scope':['tests/unit/brain/cli_fixtures.py','tests/unit/brain/test_fixture_conformance.py','tests/fixtures/brain/README.md','tests/fixtures/brain/grok_cli/**'],'release':'WAIT_SUCCESSFUL_SYNC'},f,indent=2)
print(json.dumps(heads),flush=True)
