"""Prepare immutable source+unchanged passive plugin; never execute runner/tests."""
import ast
import hashlib
import json
from pathlib import Path
import shutil
import zipfile

root=Path('C:/Users/NSDAA/CRYPTO')
base=root/'.cache/continuation-20261024'
original=base/'linux-archives/P5-SNAPSHOT-CURRENT-13c33'
oldplugin=base/'linux-archives/P5-GATE-TIMEOUT-LEG-B-CONTEXT-DIAGNOSTIC-V2/source/scripts/uid_failure_context_diag.py'
template=base/'run_gate_timeout_context_diag_leg_b_v2.py'
out=Path(__file__).parent/'passive-diagnostic'
archive=out/'archive'
source=archive/'source'
manifest=json.loads((original/'manifest.json').read_text(encoding='utf-8'))
assert len(manifest['files'])==2049
assert manifest['head']=='13c330c6b04b69fc4c7252c5b959cb9551e11e57'
assert hashlib.sha256((original/'source.zip').read_bytes()).hexdigest().startswith('874be531')
assert not archive.exists(), 'NEVER_OVERWRITE_EXISTING_DIAGNOSTIC_ARCHIVE'
source.mkdir(parents=True)
for rel,sha in manifest['files'].items():
    src=original/'source'/rel
    assert src.is_file() and hashlib.sha256(src.read_bytes()).hexdigest()==sha
    dest=source/rel;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(src,dest)
plugin=source/'scripts/uid_failure_context_diag.py'
assert not plugin.exists()
shutil.copyfile(oldplugin,plugin)
pins=dict(manifest['files']);pins['scripts/uid_failure_context_diag.py']=hashlib.sha256(plugin.read_bytes()).hexdigest()
selectors={
 'A':['tests/unit/execution/test_native_oms_outcome.py::test_terminal_outcome_closes_the_sent_dispatch_and_unknown_keeps_it_open[REJECTED-REJECTED-dispatch0]'],
 'B':['tests/safebox/gate/test_si5c_system.py::test_halt_and_venue_stop_work_while_2000_connections_arrive','tests/unit/execution/test_native_oms_outcome.py::test_restart_recovers_financial_fill_and_original_effects_without_fresh_authority']
}
overlay=dict(manifest);overlay['files']=pins
overlay['diagnostic_overlay']={'authority':'UNQUALIFIED_DIAGNOSTIC_ONLY','legs':['A','B'],'prior_failure_log_sha256':'06d8eb0d32fe41877250f3c30afd3e87601451f2f0d25671b7a19c3c7bcfb36f','plugin_sha256':pins['scripts/uid_failure_context_diag.py'],'original_source_count':2049,'overlay_count':2050,'selectors':selectors}
(archive/'manifest.json').write_text(json.dumps(overlay,indent=2)+'\n',encoding='utf-8')
with zipfile.ZipFile(archive/'source.zip','w',compression=zipfile.ZIP_DEFLATED) as z:
    for rel in sorted(pins):z.write(source/rel,rel)
with zipfile.ZipFile(archive/'source.zip') as z:
    assert set(z.namelist())==set(pins)
    assert all(hashlib.sha256(z.read(rel)).hexdigest()==sha for rel,sha in pins.items())
mh=hashlib.sha256((archive/'manifest.json').read_bytes()).hexdigest()
zh=hashlib.sha256((archive/'source.zip').read_bytes()).hexdigest()
raw=template.read_text(encoding='utf-8')
oldline=next(l for l in raw.splitlines() if l.startswith('assert archive_dir =='))
oldexpected=next(l for l in raw.splitlines() if l.startswith('EXPECTED ='))
proof={'claim':'693b3aa37 verified ancestor origin/main before preparation','head':manifest['head'],'original_files':2049,'overlay_files':2050,'all_original_files_byte_exact':True,'plugin_byte_exact_reused':True,'plugin_sha256':pins['scripts/uid_failure_context_diag.py'],'plugin_original_path':str(oldplugin),'template_path':str(template),'template_sha256':hashlib.sha256(template.read_bytes()).hexdigest(),'source_zip_sha256':zh,'manifest_sha256':mh,'runners':{},'status':'PREPARED_ONLY_NOT_EXECUTED_DIAGNOSTIC_UNQUALIFIED'}
for leg in ['A','B']:
    runner=raw.replace(oldline,'assert archive_dir == Path('+repr(str(archive.resolve()))+').resolve(), "EXACT_DIAGNOSTIC_ARCHIVE_ONLY"')
    runner=runner.replace(oldexpected,'EXPECTED = '+repr(selectors[leg]))
    runner=runner.replace('a5ece54eea7d768d23546b77fbcada1846c5498aa2eaee623674fa69e8d1f0b6',mh).replace('80fcbf430a7fbaddc365768b7b3b63075f57988f41f5f880339c525f07db6f14',zh)
    runner=runner.replace("assert manifest['diagnostic_overlay']['leg'] == 'B'","assert manifest['diagnostic_overlay']['legs'] == ['A', 'B']")
    runner=runner.replace("'--leg', 'B'","'--leg', "+repr(leg))
    runner=runner.replace("'original_source_files': 2048, 'overlay_files': 2049","'original_source_files': 2049, 'overlay_files': 2050")
    runner=runner.replace("'EXACT_THREE_ORIGINAL_FAILED_NODES_IN_ORDER_ONLY'","'EXACT_ORIGINAL_FAILED_NODES_IN_ORDER_ONLY'")
    runner=runner.replace("result['acceptance_exit'] =", "result['authority'] = 'DIAGNOSTIC_UNQUALIFIED'\nresult['acceptance_exit'] =")
    parsed=ast.parse(runner)
    assert len([n for n in ast.walk(parsed) if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and isinstance(n.func.value,ast.Name) and n.func.value.id=='subprocess' and n.func.attr=='run'])==1
    assert 'settrace' not in runner and 'setprofile' not in runner
    for selected in selectors[leg]:
        rel,name=selected.split('::'); tree=ast.parse((source/rel).read_text(encoding='utf-8'))
        assert any(isinstance(n,ast.FunctionDef) and n.name==name.split('[')[0] for n in tree.body)
        for n in ast.walk(tree):
            if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=='parametrize':
                arg=n.args[0];names=arg.value.split(',') if isinstance(arg,ast.Constant) else [x.value for x in arg.elts]
                assert 'request' not in [x.strip() for x in names]
    path=out/('run_leg_'+leg.lower()+'.py');path.write_text(runner,encoding='utf-8')
    proof['runners'][leg]={'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'selectors':selectors[leg],'one_checked_subprocess_no_retry':True,'source_manifest_zip_prepost_guards':True,'literal_AST_reserved_preflight':'PASS','planned_argv':['C:/Python314/python.exe','-I',str(path),str(archive),'P5-SNAPSHOT-13C33-PASSIVE-'+leg,*selectors[leg]]}
(out/'PREPARATION_PROOF.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'proof_sha256':hashlib.sha256((out/'PREPARATION_PROOF.json').read_bytes()).hexdigest(),'files':len(pins),'zip':zh,'manifest':mh}))
