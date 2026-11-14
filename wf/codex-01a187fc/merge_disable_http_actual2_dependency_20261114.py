"""Authorized ordinary dependency merge. No main/PR merge or runtime."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-portal-disable'
H = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1'
C = H / 'disable-http-actual2-integration-claim-v1'
E = H / 'disable-http-actual2-integration-author-v1'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
def git(*args):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=W, env=env)
def text(*args):
    return git(*args).decode('utf-8').strip()
claim_raw = (C / 'CLAIM.json').read_bytes()
assert sha(claim_raw) == '94d99882ddc6c34edc0f733b927362e340726c94b88dde72c349c4e1b549e4f4'
claim = json.loads(claim_raw)
release = json.loads((C / 'ROOT_MAIN_RELEASE.json').read_bytes())
assert release['claim_sha256'] == sha(claim_raw) and release['gates_runtime_native_main_merge'] is False
assert release['main_pointer'] == 'a4740c0fc16349591670ed1084c213dec0fb1540'
assert text('rev-parse', 'HEAD') == '208085cf9bb290b690d92dedc62d46bf3565cbcf'
assert text('branch', '--show-current') == 'codex/p6-portal-disable'
assert not text('status', '--porcelain=v1') and not text('diff', '--cached', '--name-only')
assert not E.exists()
assert all(sha((W / p).read_bytes()) == v['sha256'] for p, v in claim['before']['source9_metadata_and_pins'].items())
before_hf = (W / 'docs/HANDOFF.md').read_bytes()
before_agents = (W / 'AGENTS.md').read_bytes()
upstream = claim['upstream']['head']
forecast = subprocess.run(['git', '-c', 'core.fsmonitor=false', 'merge-tree', '--write-tree', '--messages', 'HEAD', upstream], cwd=W, env=env, capture_output=True)
assert forecast.returncode == 1 and not forecast.stderr
forecast_lines = forecast.stdout.decode('utf-8').splitlines()
assert [s.split('\t',1)[1] for s in forecast_lines if '\t' in s] == ['docs/HANDOFF.md'] * 3
forecast_tree = forecast_lines[0]
for path, pin in claim['forecast']['prospective_source9_metadata_and_pins'].items():
    assert sha(git('show', forecast_tree + ':' + path)) == pin['sha256']
E.mkdir()
(E / 'BEFORE_HANDOFF.md').write_bytes(before_hf)
(E / 'BEFORE_AGENTS.md').write_bytes(before_agents)
(E / 'CLAIM_HEAD_FORECAST.stdout.log').write_bytes(forecast.stdout)
merged = subprocess.run(['git', '-c', 'core.fsmonitor=false', 'merge', '--no-ff', '--no-commit', upstream], cwd=W, env=env, capture_output=True)
(E / 'MERGE.stdout.log').write_bytes(merged.stdout)
(E / 'MERGE.stderr.log').write_bytes(merged.stderr)
assert merged.returncode == 1
assert text('rev-parse', 'MERGE_HEAD') == upstream
assert text('rev-parse', 'HEAD') == '208085cf9bb290b690d92dedc62d46bf3565cbcf'
assert text('diff', '--name-only', '--diff-filter=U').splitlines() == ['docs/HANDOFF.md']
assert all(sha((W / p).read_bytes()) == v['sha256'] for p, v in claim['forecast']['prospective_source9_metadata_and_pins'].items())
assert (W / 'AGENTS.md').read_bytes() == before_agents
companion = json.loads((C / 'DOC_LESSON_COMPANION.json').read_bytes())
assert sha((C / 'DOC_LESSON_COMPANION.json').read_bytes()) == 'fa57d6104aa67819c0adfa5a5f95590c2d37c7f129c78956d26dd3e49757b2f9'
lesson = companion['lesson_literal']
current_agents = (R / 'AGENTS.md').read_bytes()
assert lesson in current_agents.decode('utf-8')
agents_text = before_agents.decode('utf-8')
anchor = '## 5. Before you stop (or when a usage limit is near)'
assert lesson not in agents_text and agents_text.count(anchor) == 1
new_agents = agents_text.replace(anchor, lesson + '\n\n' + anchor, 1).encode('utf-8')
assert new_agents.replace((lesson + '\n\n').encode('utf-8'), b'', 1) == before_agents
assert (W / 'AGENTS.md').read_bytes() == before_agents and (R / 'AGENTS.md').read_bytes() == current_agents
(W / 'AGENTS.md').write_bytes(new_agents)
effect = {'utc':datetime.now(timezone.utc).isoformat(), 'status':'ORDINARY_NOFF_MERGE_IN_PROGRESS_EXPECTED_HF_CONFLICT_ONLY_SOURCE9_PINS_MATCH',
          'first_parent':'208085cf9bb290b690d92dedc62d46bf3565cbcf','upstream':upstream,'forecast_tree':forecast_tree,
          'source9_pins':{p:v['sha256'] for p,v in claim['forecast']['prospective_source9_metadata_and_pins'].items()},
          'only_unmerged':'docs/HANDOFF.md','manual_source_edits':False,'agents_before':sha(before_agents),'agents_after':sha(new_agents),
          'agents_change':'ONLY missing exact dated lesson, whole-byte inverse; post-fix followup not HTTP72c samefixcredit',
          'canonical_AGENTS_read_sha256':sha(current_agents),'runtime_or_gates':False,
          'next':'Static9 + exact source/modes/AST/inverses, fresh canonical HF resolution/current terminal record, ordinary mergecommit/push thenHOLD'}
(E / 'MERGE_EFFECT.json').write_text(json.dumps(effect,indent=2)+'\n',encoding='utf-8')
print(json.dumps(effect,indent=2))
