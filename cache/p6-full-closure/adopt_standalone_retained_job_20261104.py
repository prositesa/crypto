from pathlib import Path
import ast
import hashlib
import json
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO')
work=Path('C:/Users/NSDAA/.codex/worktrees/p5-audit-close/CRYPTO')
packet=root/'.cache/p6-full-closure/p5-financial-async-owner-20261104/split-goals/retained-job-v1'
out=packet.parent/'retained-job-standalone-v2'
out.mkdir(exist_ok=False)
ready=json.loads((packet/'SOURCE_READY.json').read_text(encoding='utf-8'))
names=list(ready['files'])
source_name='src/trader/sys/service/retained_job.py'
test_name='tests/unit/service/test_retained_job.py'
source=(packet/'files'/source_name).read_bytes()
before=(packet/'files'/test_name).read_bytes()
assert hashlib.sha256(source).hexdigest()==ready['files'][source_name]['sha256']
assert hashlib.sha256(before).hexdigest()==ready['files'][test_name]['sha256']
text=before.decode('utf-8')
tree=ast.parse(text)
function=next(node for node in tree.body if isinstance(node,ast.FunctionDef) and node.name=='settings')
rows=text.splitlines(keepends=True)
del rows[function.lineno-1:function.end_lineno]
text=''.join(rows)
for line in [
    'from tests.unit.config.support import row\n',
    'from tests.unit.service.test_app import settings_at\n',
    'from trader.config.keys import EXEC_REPORT_WAIT_MS\n',
    'from trader.config.settings import build_settings\n',
    '    from trader.config.settings import Settings\n',
    '    config = settings(tmp_path, report_ms)\n',
]:
    assert text.count(line)==1,line
    text=text.replace(line,'',1)
old='store.clock, wait_ms=config.get(EXEC_REPORT_WAIT_MS)'
assert text.count(old)==1
text=text.replace(old,'store.clock, wait_ms=report_ms',1)
old_asserts=[ast.dump(node) for node in ast.walk(ast.parse(before.decode('utf-8'))) if isinstance(node,ast.Assert)]
assert old_asserts==[ast.dump(node) for node in ast.walk(ast.parse(text)) if isinstance(node,ast.Assert)]
for name,data in [(source_name,source),(test_name,text.encode('utf-8'))]:
    path=out/'files'/name
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_bytes(data)
assert subprocess.check_output(['git','status','--porcelain'],cwd=work)==b''
assert subprocess.check_output(['git','rev-parse','HEAD'],cwd=work,text=True).strip()=='b478b24e8b8408261b0c11851d3ed46ff8c9cb2c'
subprocess.run(['git','switch','-c','codex/p5-retained-native-job','main'],cwd=work,check=True)
for name in names:
    assert not (work/name).exists()
    (work/name).write_bytes((out/'files'/name).read_bytes())
python=str(root/'.venv/Scripts/python.exe')
path=work/test_name
formatted=subprocess.run([python,'-I','-m','ruff','format','--no-cache','--stdin-filename',test_name,'-'],cwd=work,input=path.read_bytes(),capture_output=True,check=True)
path.write_bytes(formatted.stdout)
(out/'files'/test_name).write_bytes(formatted.stdout)
assert old_asserts==[ast.dump(node) for node in ast.walk(ast.parse(formatted.stdout.decode('utf-8'))) if isinstance(node,ast.Assert)]
checks=[]
for mode in [('ruff','check','--no-cache'),('ruff','format','--no-cache','--check'),('mypy','--cache-dir',str(out/'mypy-cache'))]:
    result=subprocess.run([python,'-I','-m',*mode,*names],cwd=work,capture_output=True,text=True,encoding='utf-8',check=False)
    (out/f'static-{len(checks)}.log').write_text(result.stdout+result.stderr,encoding='utf-8')
    checks.append({'command':mode,'exit':result.returncode})
    if result.returncode:
        break
proof={'original_packet':'43f8506f/sourceunchanged128','reason':'Independent genericjob capability takes nativepositive callerbudget; remove ONLYunneeded test-onlySettings/HUMANregistrysetupdependency, no behavior/guard/testassertioncuts. Actualfinancial facadeB still tests genuine configuredSettings.', 'all_assertions_AST_exact':True,'all_eight_literal_cases_unchanged':True,'product_source_byte_exact':True,'checks':checks,'files':{name:{'sha256':hashlib.sha256((work/name).read_bytes()).hexdigest(),'lines':len((work/name).read_text(encoding='utf-8').splitlines())} for name in names},'native':'NEXT8realheldWriter/fullfinancialoracles','phase_closed':False}
(out/'SOURCE_READY.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
assert len(checks)==3 and all(item['exit']==0 for item in checks),checks
path=work/'docs/HANDOFF.md'
raw=path.read_bytes()
text=raw.decode('utf-8')
prefix='- **P5 E17 retained native-job owner exclusive lease '
rows=text.splitlines()
matches=[i for i,line in enumerate(rows) if line.startswith(prefix)]
assert len(matches)==1
rows[matches[0]]='- **P5 E17 independent retained native-job owner CURRENT (ROOT01a187fc / win-naji):** AdoptedA productaa9653byteexact; Roottest-onlystandalonev2 removesunneededSettings/reportkeyscaffold (genericowneracceptsintwaitinput), ALLassertionAST+8literalcases+realNativeOmsPublication/DB/RAM/outbox/reap oracles retained. ActualfinancialfacadeB stillowns genuineSettingsbinding; no configauthorityclaiminA. Standaloneoncurrentmain/noKeydependency, scopedstatic3GREEN/currentnative8NEXT. ONEpendingnativeFuture/shield/budget/explicitdebt/quiescewithoutinnerdeadline; no rollback/earlyStoreclose/physicalreapclaim. FinalalltrackedSIZE/SAMEreview/wholegates/main/EngineStackwiringOPEN.'
assert path.read_bytes()==raw
path.write_text('\n'.join(rows)+'\n',encoding='utf-8',newline='\n')
subprocess.run(['git','add','docs/HANDOFF.md',*names],cwd=work,check=True)
subprocess.run(['git','commit','-m','feat(service): retain native jobs through finite caller waits'],cwd=work,check=True)
proof['head']=subprocess.check_output(['git','rev-parse','HEAD'],cwd=work,text=True).strip()
(out/'SOURCE_READY.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
print(json.dumps(proof))
