from pathlib import Path
import hashlib
import json
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
delivery = root / '.claude/worktrees/codex-phase4-integration'
out = root / '.cache/continuation-20261024/gate-closure-A70/checkpoint13'
assert not out.exists()
pins = {
    'src/trader_domain/risk_replay.py': 'a2af76d7961a6df8453754814ce3c4702bc7548cfdd9e9c911346f1502a323aa',
    'tests/unit/risk/test_inputs.py': '7542d173765e9524bdb79ecf98526608ee9762f2b951c2a0e47be6973365e146',
    'tests/unit/risk/test_r10_replay_context.py': 'cae8219ceba69fbaac7c80230fe90f434a55eddb8987b9225c0f579905833a76',
    'tests/unit/risk/test_r11_context_v2.py': '6d424bb6505ad94f8c718908444003c31744eb3094f09eb4845cd48628719001',
    'tests/unit/risk/test_risk_aggregate.py': '9a1b58d88fd1c579994f2531994f4f4fe653befa4a552e28518cd07554e39f49',
    'tests/unit/risk/test_verify_independence.py': 'fe0d33401e002e0eb2744b55846ed71f43e37fa704f5c4ec3cf2fc5ebe7a164b',
    'src/trader_safebox/data/allowlist/__init__.py': 'c6d93a828d0d68916c68411278111e900adbfee4b8dc3795265779a35b7e55a1',
    'src/trader_safebox/data/MANIFEST.toml': '0f70ab0a9c452c6948ef4e081a7505da8e80fbe1bc031e8fa936e45feceecdae',
    'src/trader_domain/risk_state.py': 'af8e7566578d0de446fd0186ae50306081988026bbb8b744654a26f55c320c4f',
    'src/trader/risk/settlement.py': '3c199f920277fb6be9e4ed63527040d9150f60c894f0ba1eddec76c750afb41e',
    'tests/unit/risk/test_kr12_composition.py': '6f53df802c95f38332f44105e22658a62530a3edd46a1424d8277da1db8972ca',
    'tests/unit/ctl/test_risk_command.py': '92f01d32bcb5c23c8f1f755ba246d150180e1132f71c08d3f965ebcc804df48e',
    'tests/unit/ctl/risk_support.py': '22c35d6868995514c640c56b6336788f5592ea1e81df0461bc68cba28a039d8a',
}

def git(tree, *args):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=tree, text=True, encoding='utf-8').strip()

assert git(delivery, 'rev-parse', 'HEAD') == 'b6997d368c65e633d2da2dea076e3f763c9d55d5'
assert not git(delivery, 'diff', '--cached', '--name-only')
changed = set(git(delivery, 'diff', '--name-only').splitlines())
untracked = set(git(delivery, 'ls-files', '--others', '--exclude-standard').splitlines())
assert changed | untracked == set(pins), (changed, untracked)
for name, sha in pins.items():
    assert hashlib.sha256((delivery/name).read_bytes()).hexdigest() == sha, name

decision = '''
### 2026-10-24: let the two development gates finish naturally

User answer to the exact P4-V1-FINAL/P4-V2-FINAL cancellation question:
«اتركهما ينتهيان طبيعيًا». Leave BOTH original Windows development launchers and
their Linux test containers running to their natural results. Do not stop them,
route cancellation through another executor, or ask the same question again.
The router and the current thorough property run remain untouched. Production
continues to belong on trader-vps; Windows hosts development/sync and Docker Linux tests.
'''
block = '''
- 2026-10-24, Codex01a16a93 ROOT / win-naji: frozen A70 repair13 checkpoint; NATIVE ACCEPTANCE PENDING.
  Static Ruff/format/strict-mypy PASS for all13 claimed paths. True replay producer gap repaired:
  V2 stores/restores independently optional typed settlement operands; V1 rejects unsupported
  configured operands while exact legacy None byte/hash controls and the other19 V1 ASTs remain.
  R8 narrow pre-flow ledger helper preserves all existing61 definitions and working-limit custody;
  exact SettlementPool type inventory, inert allowlist package/MANIFEST row, and explicit two
  None inventory/import controls repaired. R12 two test files add observations ONLY: original
  17 assertion predicates/product wiring/deadline unchanged, original failure remains unresolved
  until actual deadline/root evidence. 53 replay/schema/import native cases, 4 metadata cases,
  targeted R8 scanner/flow cases, and ONE old catalog param next on ONE committed source archive.
  HUMAN explicitly says leave P4-V1-FINAL74198 and P4-V2-FINAL88293 finish naturally; neverstop.
  THOROUGH23033 unchanged. Existing DDD full gates do NOT exercise these13 new repairs.
  A70 RED17distinct failures/raw logs preserved; no claim of fixed/green/native acceptance yet.
  Existing1005/1031 source-bound proofs preserved; affected applicability/final batch reopened,
  no repeated whole mutation campaign. Phase4 OPEN; PR9 draft remains until actual gates pass.
  PR10 has12 unique files, native117 retained; after PR9 merge, ordinarymain->PR10, resolve
  HANDOFF, final-source gate/review then agent merge. Full KR6 is not a foundation-scope blocker.
'''
heads = {}
for tree, branch in [(delivery, 'codex/phase4-integration'), (root, 'claude/project-status-remaining-dd262f')]:
    assert git(tree, 'branch', '--show-current') == branch
    assert not git(tree, 'diff', '--cached', '--name-only')
    docs = ['docs/HANDOFF.md', 'docs/spec/readme-answers.md']
    assert not set(docs) & set(git(tree, 'diff', '--name-only').splitlines())
    p = tree/docs[0]
    before = p.read_text(encoding='utf-8')
    assert 'frozen A70 repair13 checkpoint;' not in before
    marker = next(line for line in before.splitlines() if line.startswith('## Now (')) + '\n'
    after = before.replace(marker, marker+block, 1)
    if tree == root:
        after = after.replace('ONE committed source archive.', 'ONE committed source archive. PR9 product checkpoint '+heads['codex/phase4-integration']+'.', 1)
    assert p.read_text(encoding='utf-8') == before
    p.write_text(after, encoding='utf-8', newline='\n')
    p = tree/docs[1]
    before = p.read_text(encoding='utf-8')
    assert 'let the two development gates finish naturally' not in before
    assert p.read_text(encoding='utf-8') == before
    p.write_text(before.rstrip()+'\n'+decision, encoding='utf-8', newline='\n')
    paths = [*pins, *docs] if tree == delivery else docs
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'add', '--', *paths], cwd=tree, check=True)
    assert set(git(tree, 'diff', '--cached', '--name-only').splitlines()) == set(paths)
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'commit', '-m', 'fix: preserve settlement replay policy and close phase4 integration gaps' if tree == delivery else 'docs: record phase4 repair checkpoint and preserve running development gates'], cwd=tree, check=True)
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'push', 'origin', branch], cwd=tree, check=True)
    heads[branch] = git(tree, 'rev-parse', 'HEAD')

memory = Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_pr-workflow.md')
before = memory.read_text(encoding='utf-8')
assert 'Frozen A70 repair13 checkpoint (Codex01a16a93)' not in before
extra = '\n\n## Frozen A70 repair13 checkpoint (Codex01a16a93)\n'+block+'\nPR9 committed source '+heads['codex/phase4-integration']+'; canonical pointer '+heads['claude/project-status-remaining-dd262f']+'. Native checks pending; no phase close or router publication yet.\n'
assert memory.read_text(encoding='utf-8') == before
memory.write_text(before.rstrip()+extra, encoding='utf-8', newline='\n')
out.mkdir()
(out/'receipt.json').write_text(json.dumps({'heads':heads,'source_pins':pins,'status':'COMMITTED_STATIC_PASS_NATIVE_PENDING','human_decision':'LEAVE_BOTH_DDD_GATES_FINISH_NATURALLY'},indent=2),encoding='utf-8')
print(json.dumps({'heads':heads,'source_paths':len(pins),'native':'PENDING'}),flush=True)
