from pathlib import Path
import ast
import hashlib
import json
import subprocess
root=Path('C:/Users/NSDAA/CRYPTO');tree=root/'.claude/worktrees/codex-phase4-integration';cache=root/'.cache/continuation-20261024';area=cache/'phase4-guard-dependency/fake-guard-proposal/mapping-refinement-v2'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
name='tests/integration/risk/test_guard_independence.py';target=tree/name
assert sha(target)=='bf9807e44be4845d4d148e8b60d61276d4f772c544eba1ac3cea3bf02c2ee3a3'
assert sha(area/'one-assert-move.patch')=='8b3a3cbeec0a90862282de2ff9269b42862011356fe4e36be80c7f5bb3b9db12'
proposed=area/'test_guard_independence.py';assert sha(proposed)=='72d7f17d86811a57c560e975c7f976addb66bc25471fcfb0b09198d14f1da0ac'
old=ast.parse(target.read_bytes());new=ast.parse(proposed.read_bytes())
before={n.name:ast.dump(n,include_attributes=False) for n in old.body if isinstance(n,(ast.FunctionDef,ast.ClassDef))}
after={n.name:ast.dump(n,include_attributes=False) for n in new.body if isinstance(n,(ast.FunctionDef,ast.ClassDef))}
assert {k for k in before if before[k]!=after[k]}=={'_raw_output','_bridge'}
assert target.read_text(encoding='utf-8').count('assert approval.target_leverage == 1')==1
assert proposed.read_text(encoding='utf-8').count('assert approval.target_leverage == 1')==1
target.write_bytes(proposed.read_bytes())
python=str(root/'.venv/Scripts/python.exe')
for args in [['-m','ruff','check',name],['-m','ruff','format','--check',name],['-m','mypy','--strict',name]]:subprocess.run([python,'-I',*args],cwd=tree,check=True)
p=tree/'docs/HANDOFF.md';text=p.read_text(encoding='utf-8');marker=next(l for l in text.splitlines() if l.startswith('## Now ('))+'\n'
block='''
- 2026-10-24, Codex01a16a93 / win-naji: INDEP02 FIRST TRIAL HONESTLY UNRELATED; NARROW ORACLE REPAIR.
  Source59ac nativeordinary10PASS/dc28dd3a/all1275pinsunchanged, sourcepeer37fc5221 CLOSED.
  Actual INDEP02-NATIVE-59AC trial returned genuine nativeapprovalq15/L5, but ordinaryadapter
  expectedL1 atline256 BEFORE FakeGuard.check. RawUNRELATED_ASSERTION/0credit preserved;
  peer2f3572af proves baseline1PASS/restored1PASS/bothrealmutantimports/fullprivate/source
  restoration. No actualG6 decision existed; neversemanticqualifythiswrongcause.
  Move exactlyone baselineL1assert from_raw_output to_bridge AFTERdecisiveguardPASS; retained
  once, allotherAST/world/limits/kernel/frozenhelper/manifest unchanged. ActualemittedL5 now
  mapsunchangedintoenvelope; ownedL1worldnotadopted. SI1 categoricalG6precedesleverage mismatch
  (rules1991-2006/_first1973), soactualG6muststillbeobserved onnewsource beforeacceptance.
  Scopedruff/format/strictmypy1PASS. Reuseold10unaffectedpositiveworldproof; oneaffectednewH4
  metadata baseline+actualtwotargettrial+restoredGREEN ONLY, no full10cohortrepeat.
  first99099f96a70967f314442c54d288b446ecda7ca45dc68f6a850f2c5d08e7cbef4f4 accepted:
  KR018strictactualcauses/17baselines/35processes/1141executions/87callassertions, source/private
  exact; peer6265abf8. TwoKR1supersessions301da577 zero; notfullH4/currentKR12acceptance.
  KR12coherent13draft/R2review underway, static13GREEN andoriginalpropertyAST94/119/92 preserved.
  ActualpublicR12smoke authorized with explicit readonlysecret-freebootstrapdevelopmentmount;
  no fakefacts/weights, no extra source/gate/router changes, actualresultstillpending.
'''
assert 'INDEP02 FIRST TRIAL HONESTLY UNRELATED' not in text
p.write_text(text.replace(marker,marker+block,1),encoding='utf-8',newline='\n')
def git(*args):return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=tree,text=True,encoding='utf-8').strip()
assert set(git('diff','--name-only').splitlines())=={name,'docs/HANDOFF.md'} and not git('diff','--cached','--name-only')
message=cache/'indep02-mapping-refinement-commit.txt';message.write_text('test: judge native output before baseline leverage expectations\n',encoding='utf-8')
subprocess.run(['git','-c','core.fsmonitor=false','add','--',name,'docs/HANDOFF.md'],cwd=tree,check=True)
subprocess.run(['git','-c','core.fsmonitor=false','commit','-F',str(message)],cwd=tree,check=True)
subprocess.run(['git','-c','core.fsmonitor=false','push','origin','codex/phase4-integration'],cwd=tree,check=True)
print(json.dumps({'head':git('rev-parse','HEAD'),'ordinary_test_sha256':sha(target),'old_wrongcause_credit':0,'newactualproof':'PENDING'}),flush=True)
