from pathlib import Path
import ast
import hashlib
import json
import subprocess
import tomllib
root=Path('C:/Users/NSDAA/CRYPTO');tree=root/'.claude/worktrees/codex-phase4-integration';cache=root/'.cache/continuation-20261024'
paths=['src/trader_safebox/guard/'+n+'.py' for n in ['money','accounting','cover','rules']]+['src/trader_safebox/data/MANIFEST.toml','tests/safebox/test_guard_rules.py']
def git(*args):return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=tree,text=True,encoding='utf-8').strip()
assert set(git('diff','--name-only').splitlines())==set(paths) and not git('diff','--cached','--name-only')
manifest=tomllib.loads((tree/'src/trader_safebox/data/MANIFEST.toml').read_text(encoding='utf-8'))
for row in manifest['file']:
    if row['kind']=='FILE':assert hashlib.sha256((tree/row['path']).read_bytes()).hexdigest()==row['sha256'],row['path']
assert hashlib.sha256((tree/'tests/safebox/frozen/test_guard_properties.py').read_bytes()).hexdigest()=='75f67054557647ea64bc02f8f0538d6db7838066b0072f8fdb958bf74ba50dd9'
block='''
- 2026-10-24, Codex01a16a93 / win-naji: GUARD ORIGINAL REGRESSION OBSERVED; REVIEWED REPAIR DRAFT.
  Immutableb63060b6/1272files native P4-GUARD-ORIGINAL-REGRESSION ran only33newcases:
  23assertionFAIL/10PASS, no collection/importerror, fullsourceunchanged; loge88c2c8c.
  Original121ordinary ASTs and frozen75f67054 preserved. DoNOTreplayoriginalRED.
  Applied4file reviewedminimalrepair v2be6c8349 after actualRED: conditionalAMEND entry
  classification/routing, applicableKrakenIMtier, exact accepted prices/quantities/poolPnL;
  monetary34rounding/defaults/wirebounds unchanged. Sourcepeer32dacd5b CLOSEDissues[];
  v1sentinelrouting defectc33d80f0 was caughtbeforeadoption and fixed; bothpatches retained.
  Additive12exactDecimalcontext/type controls and2zero/None cancellationG14positivecontrols;
  no frozenpropertyedit. Scopedruff/format/strictmypy5filesPASS; manifestallFILEpins match.
  NEXT nativefullguard ordinary+originalfrozen validation on this exactcommittedsource,
  then namedINDEP02FakeGuard/finalH4/V. Repair is reviewdraft, NOTyet runtimeGREEN.
  PR5..8 closedasSUPERSEDEDafter exacthead-ancestor proof intoPR9; branches/evidence retained,
  no mainmerge/acceptance inferred. PR4wasexternally mergedbyprositesa at11:15:14UTC,
  merge270653e7/headc7ca4450; unfinishedtail5e2ef7ec remains canonicaldocs, no deletion.
  Auto-merge repositoryPATCH acceptedbutverifiedfalse twice; protection/rules403saysupgrade
  Pro/private. Latestuserauthorization stands; assistantsperform verifiedmergesdirectly.
  Open deliveryPRs9/10/11/12; preserve11/12HANDOFFtails before supersededclosure. KR12agent
  sourcewrite RELEASED after claim9ce34295/5e2ef7ec syncup1/down0/conflicts0, disjoint12paths.
'''
p=tree/'docs/HANDOFF.md';text=p.read_text(encoding='utf-8');marker=next(l for l in text.splitlines() if l.startswith('## Now ('))+'\n'
assert 'GUARD ORIGINAL REGRESSION OBSERVED; REVIEWED REPAIR DRAFT' not in text
p.write_text(text.replace(marker,marker+block,1),encoding='utf-8',newline='\n');paths.append('docs/HANDOFF.md')
message=cache/'guard-reviewed-v2-commit.txt';message.write_text('fix: preserve exact guard inputs and refuse conditional entry amendments\n',encoding='utf-8')
subprocess.run(['git','-c','core.fsmonitor=false','add','--',*paths],cwd=tree,check=True)
assert set(git('diff','--cached','--name-only').splitlines())==set(paths)
subprocess.run(['git','-c','core.fsmonitor=false','commit','-F',str(message)],cwd=tree,check=True)
subprocess.run(['git','-c','core.fsmonitor=false','push','origin','codex/phase4-integration'],cwd=tree,check=True)
print(json.dumps({'head':git('rev-parse','HEAD'),'status':'REPAIRED_SOURCE_PUBLISHED_NATIVE_VALIDATION_PENDING'}),flush=True)
