from pathlib import Path
import hashlib
import json
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO')
delivery=root/'.claude/worktrees/codex-phase4-integration'
pins={
 'tests/unit/risk/test_risk_math_properties.py':'17ef0ef27dad29e71ee6282879fc13558d0471686d547768e91206ab02ff53b5',
 'tests/unit/risk/test_engine_gate_properties.py':'2b170a975e98e0023477946f73c45cdc6c482e2e50961fba10d90b487d67ca55',
 'tests/unit/ctl/risk_support.py':'a74b7b6bb04517f6c5c67bb96c02ea5bad3a5fdcbcbdcbf34ce29f804ea957f5',
 'tests/unit/ctl/test_risk_command.py':'68c11c3535a9d990726bb0ee5c6187cb88163874398d099ac0b3c6915a7430ad',
 'docs/evidence/phase-4/report.md':'f440b72d20518280ed48ed3e9c02bfcafcc56c11cef38ec8df8f837a77182f90',
}
def git(tree,*args):
 return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=tree,text=True,encoding='utf-8').strip()
assert git(delivery,'rev-parse','HEAD')=='4a8ae022feedf2c342295831974e0472bab4724f'
assert not git(delivery,'diff','--cached','--name-only')
assert set(git(delivery,'diff','--name-only').splitlines())==set(pins)
assert not git(delivery,'ls-files','--others','--exclude-standard')
for name,sha in pins.items():assert hashlib.sha256((delivery/name).read_bytes()).hexdigest()==sha,name
base=json.loads((root/'.cache/continuation-20261024/linux-archives/P4-REPAIR13-6D8/manifest.json').read_text(encoding='utf-8'))
unchanged={name:sha for name,sha in base['files'].items() if name.startswith('src/')}
assert all(hashlib.sha256((delivery/name).read_bytes()).hexdigest()==sha for name,sha in unchanged.items())
block='''
- 2026-10-24, Codex01a16a93 ROOT / win-naji: final evidence fixes FROZEN/staticPASS checkpoint.
  Four claimed test files only: KR12 price grids refined1e-5 with identical physicalbounds,
  examples/oracles (40004/20001 possible tuples), and direct native catalog-helper contract
  on its own explicit test window after genuine listing preparation. No full-command deadline
  override: unpatched PAPER/SIM positive controls retained; negative full-command cases retained
  separately. Original17 meaningful predicate mapping is explicit, not all17ASTexact and not
  proof of oldfull-load cause. All production src blobs EXACT6d8; no productfix/limit change.
  Scoped Ruff/format/strictmypy4 PASS. Root adopted truthful OPEN report (limits+H5 exact),
  recording76 focused native passes, oldDDDRED/-9 and thoroughwalltimeout/no10000stats.
  NEXT one immutable sourcearchive; native7catalog/direct/negative/PAPERSIM cases then
  two authoritative same-source gates SEQUENTIALLY. Separate officialpytest-B perproperty
  thorough10000+showstatistics, bounded1worker duringfullgate, persist each actual raw/result
  independently and neverautoretry. 37remainingproperties only after exact3R14sourcebinding;
  no customplugin/collector/timeout/sourceoverlay, no samplingpadding, no falsePASSfromsettings.
  DDD P4-V1-FINAL74198 remains running naturally; neverstop perhuman. V2terminalRED retained;
  currentthin76PASSdoesnotreplacefullgates. Existing1005/1031 proof-impactreview inprogress,
  oldARM1102/publicCHECK56 stayqualifiedhistorical; no blindreplays. Phase4 OPEN until actual
  evidence, finalbatch/5booleanAPI/report+docs and verifiedagentmerge. PR10 afterward asNowabove.
'''
heads={}
for tree,branch in [(delivery,'codex/phase4-integration'),(root,'claude/project-status-remaining-dd262f')]:
 assert git(tree,'branch','--show-current')==branch
 assert not git(tree,'diff','--cached','--name-only')
 assert 'docs/HANDOFF.md' not in git(tree,'diff','--name-only').splitlines()
 p=tree/'docs/HANDOFF.md'
 before=p.read_text(encoding='utf-8')
 assert 'final evidence fixes FROZEN/staticPASS checkpoint.' not in before
 marker=next(line for line in before.splitlines() if line.startswith('## Now ('))+'\n'
 addition=block if tree==delivery else block+'  PR9 checkpoint '+heads['codex/phase4-integration']+'.\n'
 assert p.read_text(encoding='utf-8')==before
 p.write_text(before.replace(marker,marker+addition,1),encoding='utf-8',newline='\n')
 paths=[*pins,'docs/HANDOFF.md'] if tree==delivery else ['docs/HANDOFF.md']
 subprocess.run(['git','-c','core.fsmonitor=false','add','--',*paths],cwd=tree,check=True)
 assert set(git(tree,'diff','--cached','--name-only').splitlines())==set(paths)
 subprocess.run(['git','-c','core.fsmonitor=false','commit','-m','test: isolate native catalog retries and ensure KR12 sampling domains' if tree==delivery else 'docs: point at coherent phase4 final evidence candidate'],cwd=tree,check=True)
 subprocess.run(['git','-c','core.fsmonitor=false','push','origin',branch],cwd=tree,check=True)
 heads[branch]=git(tree,'rev-parse','HEAD')
memory=Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_pr-workflow.md')
before=memory.read_text(encoding='utf-8')
addition='\n\n## Phase4 actual76 and final evidence fixes (Codex01a16a93)\n'+block+'\nPR9source '+heads['codex/phase4-integration']+'; canonical '+heads['claude/project-status-remaining-dd262f']+'.\n'
assert 'Phase4 actual76 and final evidence fixes (Codex01a16a93)' not in before
assert memory.read_text(encoding='utf-8')==before
memory.write_text(before.rstrip()+addition,encoding='utf-8',newline='\n')
out=root/'.cache/continuation-20261024/gate-closure-A70/final-evidence-fixes-checkpoint.json'
with out.open('x',encoding='utf-8') as f:json.dump({'heads':heads,'paths':pins,'production_src_exact_6d8':True,'production_src_files':len(unchanged),'native7':'PENDING','properties37':'PENDING','phase':'OPEN'},f,indent=2)
print(json.dumps({'heads':heads,'production_src_exact_6d8':True,'native7':'PENDING'}),flush=True)
