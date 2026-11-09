from pathlib import Path
import ast
import datetime
import hashlib
import json
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO')
F=R/'.claude/worktrees/p5-execution-timing'
O=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/execution-timing-producer-v1'
M=O/'metadata-remedy-v1'
assert not M.exists()
M.mkdir()
label='DIAG-EXEC-TIMING-F6C-CONFIG-X86-A'
rawdir=R/'.claude/worktrees/run-execution-timing-f6c-config-x86/.cache/linux-gate'/label/'run-0001'
receipts=R/'.cache/integration/receipts'
receipt=json.loads((receipts/(label+'.json')).read_text(encoding='utf-8'))
summary=json.loads((rawdir/'summary.json').read_text(encoding='utf-8'))
report=summary['steps']['pytest-A']['report']
assert receipt['identity']=='PROVEN_CLEAN_AND_UNCHANGED' and receipt['exit']==1
assert report['outcomes']=={'failed':11,'passed':3457} and not report['deselected'] and not report['skips']
assert not any('test_execution_timing_keys.py' in e['id'] for e in report['failures'])
for name,suffix in [('pytest-A.log','.raw.log'),('summary.json','.RESULT.json')]:
    data=(rawdir/name).read_bytes(); target=receipts/(label+suffix)
    if target.exists(): assert target.read_bytes()==data
    else: target.write_bytes(data)
result={'grade':'ACTUAL_WHOLE_CONFIG_3457PASS_11FAIL_CLEAN_NOT_QUALIFYING','head':receipt['before']['head'],'whole_new16_included':'All16 passed within3457, no skip/deselect/collection failure; no separate fresh16 run.','failures':report['failures'],'metadata_scope':'10failures: Root2 new key decision/type metadata and glossary table shape, plus existing5PAPER keys absent from independent type oracle. Product timing/schema/loader boundaries did not fail.','separate_architecture':'native_runtime.py forbidden config-package imports remains measured RED, independent UID scope audit; no exception, skip, move or source weakening.','raw_sha256':hashlib.sha256((rawdir/'pytest-A.log').read_bytes()).hexdigest(),'whole_gate_green':False}
(O/'ROOT_ACTUAL_WHOLE_CONFIG_RESULT.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
gl=F/'docs/GLOSSARY.md'
text=gl.read_text(encoding='utf-8')
lines=text.splitlines()
start=next(i for i,s in enumerate(lines) if s.startswith('### 2.14 '))
table=next(i for i in range(start,len(lines)) if lines[i].startswith('| Namespace |'))
end=table
while lines[end].startswith('|'): end+=1
paragraph='P5 E3/C-04 execution timing keys (class H, AI reach NEVER): `exec.recv_window_write_ms` is positive, default 3000 ms, and must not exceed `exec.recv_window_ms` (reads retain their 5000 ms default). `exec.acceptance_margin_ms` is nonnegative with proposed default 1000 ms, to be calibrated by evidence. These keys belong to the existing `exec.*` namespace and grant no trading or signing permission. The uncertainty cap remains the original active clock policy\'s value; this does not register the still-proposed `time.max_uncertainty_ms`.'
assert paragraph not in text
lines[end:end]=['',paragraph]
gl.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
for name,addition in [
    ('AGENTS.md','\nRegistration preflight also includes the independent default-decision and type\noracle tables. Add new entries to those tables without deriving their answers\nfrom the registry under test. A key belongs in its existing glossary namespace;\nindividual key documentation is not a new namespace rule.\n'),
    ('docs/spec/dev-error-protection.md','\n- Registration metadata prevention (2026-11-09): qualify independent default-decision/type-oracle tables and glossary namespace parsing with the key producer. Keep the oracle independent and all original assertions. An unrelated existing configuration-layer import failure remains RED until its authoritative architectural scope or source is corrected; never exempt it just to obtain GREEN.\n'),
    ('docs/spec/mistakes-ledger.md','\nThe actual f6c whole configuration run later returned3457PASS/11FAIL/CLEAN, with all16 new timing-loader controls included among passes. Root had omitted the two new keys from independent default/type tables and documented individual keys as namespace rows; the existing five PAPER model keys were also absent from the independent type table. The metadata correction keeps every original assertion and adds explicit plan-derived entries, placing key prose under the existing exec namespace. Ten failures require only those metadata repairs; a separate original config/native_runtime import-boundary failure remains RED under independent scope review. No architecture exception or whole-GREEN upgrade is applied. Prevention includes these independent fixture tables before expensive configuration runs.\n')]:
    p=F/name; current=p.read_bytes(); assert addition.strip() not in current.decode('utf-8'); p.write_bytes(current+addition.encode('utf-8'))
paths=['tests/unit/config/test_defaults.py','tests/unit/config/test_properties.py']
for name,cmd in [('FORMAT.log',[str(R/'.venv/Scripts/ruff.exe'),'format','--check',*paths]),('RUFF.log',[str(R/'.venv/Scripts/ruff.exe'),'check','--no-cache',*paths]),('MYPY.log',[str(R/'.venv/Scripts/python.exe'),'-I','-B','-X','utf8','-m','mypy','--strict',*paths])]:
    run=subprocess.run(cmd,cwd=F,capture_output=True,text=True,encoding='utf-8'); (M/name).write_text(run.stdout+run.stderr,encoding='utf-8'); print(name,run.returncode,(run.stdout+run.stderr)[-1300:])
    if run.returncode: raise SystemExit(run.returncode)
proof={}
for path in paths:
    old=ast.parse(subprocess.check_output(['git','-c','core.fsmonitor=false','show','9e32dcce2:'+path],cwd=F).decode('utf-8'))
    new=ast.parse((F/path).read_text(encoding='utf-8'))
    original=[ast.dump(n,include_attributes=False) for n in old.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))]
    actual=[ast.dump(n,include_attributes=False) for n in new.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))]
    assert original==actual
    proof[path]='ALL original functions/classes/assertions exact; independent plan-derived global table additions only.'
assert not subprocess.check_output(['git','-c','core.fsmonitor=false','diff','--name-only','--','src'],cwd=F)
(M/'SOURCE_PROOF.json').write_text(json.dumps({'test_inverses':proof,'all_product_exact_9e32':True,'static':'2GREEN','actual_tests':'UNRUN after correction; original3457pass retained','architecture':'RED OPEN, no waiver'},indent=2)+'\n',encoding='utf-8')
stamp=datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry=f'ANSWER {stamp} TO CLAUDE/ROOT/UID/E11/RECON: ACTUAL {label} WHOLE3457PASS11FAIL/CLEAN203.53s, allNEW16 includedPASS/no skip/deselect. OriginalRAW/RESULT archivedROOT_ACTUAL_WHOLE_CONFIG_RESULT, no wholeGREEN. Ten metadata failures: Rootnew2 timing decision/type rows +glossary individual-key-as-namespace rows, existing5PAPER missing independenttype entries. NOWfixedglobals/prose ONLY, alloriginaltestfunctions/assertions +allproductbytes exact9e32; Ruff/format/mypy2GREEN. Separate native_runtime.py config-layer forbiddenimports remainsRED under UID authoritative scopeaudit; no blankettestexception/move/waiver. Next exactfailed10+new2defaultcases+affectedtypeproperty actualLinux, do not replay3457unchanged. Current9e32 officialDEFAULTPG separatelyrunning/staticonly, nativefailedPRIMARY/default/currentMARKET17/service/phaseOPEN.\n'
row='| Native execution timing registration and owned clock cap | Root01a187fc / win-naji; codex/p5-execution-timing currentmetadatafix | f6c actualwhole3457PASS11FAIL/CLEAN; new16PASS included, no wholeGREEN. Ten default/type/glossary metadata failures fixed with unchangedproduct9e32/alloldtestbodies; static2GREEN, exactfailed10+new2+affectedproperty UNRUN. One config/native_runtime architectureRED under UID scopeaudit/no waiver. Current9e32 DEFAULTPG running; currentorder/default/fullphase OPEN. |'
for root in (F,R):
    p=root/'docs/HANDOFF.md'; before=p.read_bytes(); s=before.decode('utf-8').replace('## Now (current entries only)\n','## Now (current entries only)\n\n'+entry,1)
    lines=s.splitlines()
    for i,line in enumerate(lines):
        if line.startswith('| Native execution timing registration and owned clock cap |'): lines[i]=row
    assert p.read_bytes()==before; p.write_bytes(('\n'.join(lines)+'\n').encode('utf-8'))
sourcepaths=['AGENTS.md','docs/GLOSSARY.md','docs/HANDOFF.md','docs/spec/dev-error-protection.md','docs/spec/mistakes-ledger.md',*paths]
for cmd in (['add','--',*sourcepaths],['commit','-m','Keep timing registration independent metadata and glossary consistent'],['push','origin','codex/p5-execution-timing']): subprocess.run(['git','-c','core.fsmonitor=false',*cmd],cwd=F,check=True)
head=subprocess.check_output(['git','-c','core.fsmonitor=false','rev-parse','HEAD'],cwd=F).decode().strip()
(M/'FROZEN.json').write_text(json.dumps({'head':head,'tree':subprocess.check_output(['git','-c','core.fsmonitor=false','rev-parse','HEAD^{tree}'],cwd=F).decode().strip(),'all_product_exact_9e32':True,'failed10_plus_new2_plus_affected_property':'UNRUN','architecture':'RED OPEN'},indent=2)+'\n',encoding='utf-8')
for cmd in (['add','--','docs/HANDOFF.md'],['commit','-m','Record actual whole configuration failures and precise metadata remedy'],['push','origin','main']): subprocess.run(['git','-c','core.fsmonitor=false',*cmd],cwd=R,check=True)
print('METADATA_SOURCE_FROZEN',head)
