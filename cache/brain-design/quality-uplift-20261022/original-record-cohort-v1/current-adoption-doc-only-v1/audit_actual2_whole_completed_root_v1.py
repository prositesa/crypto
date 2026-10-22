"""Close one completed combined whole gate from original raw reports and frozen bytes."""
import collections
import hashlib
import json
from pathlib import Path
import re
import runpy
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO'); here=Path(__file__).resolve().parent
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
load=lambda p:json.loads(p.read_bytes())
git=lambda *a:subprocess.check_output(['git','--no-optional-locks','-c','core.fsmonitor=false',*a],cwd=root).decode().strip()
freeze_path=here/'actual2-whole-before-root-v1.json'; freeze=load(freeze_path)
hostfile=here/'actual2-whole-host-result-root-v1.json'; host=load(hostfile)
assert host['freeze_sha256']==sha(freeze_path)
assert host['command']==['C:/Python314/python.exe','-I','scripts/linux_gate.py','gate','--label',freeze['label']]
inventory=runpy.run_path(str(root/'.cache/p4-impl/R11/resume-20261019/native-configured-binding-v1/observe_whole_freeze_v1.py'),run_name='metadata_only')['inventory']
def stable():
    assert len(freeze['pins'])==984 and all(sha(root/n)==d for n,d in freeze['pins'].items())
    assert len(freeze['shared_memory_pins'])==2 and all(sha(Path(n))==d for n,d in freeze['shared_memory_pins'].items())
    extra=freeze['ignored_extra_file_pins_hash_only_no_config_content']
    assert set(extra)=={'.claude/settings.local.json'} and all(sha(root/n)==d for n,d in extra.items())
    assert inventory()==set(freeze['pins'])|set(extra) and len(inventory())==985
    assert git('rev-parse','HEAD')==git('rev-parse','origin/main')==freeze['head'] and not git('status','--porcelain')
stable()
gate=root/'.cache/linux-gate'/freeze['label']/'run-0001'; summary=load(gate/'summary.json')
assert summary['head']==freeze['head'] and summary['label']==freeze['label'] and summary['run']=='run-0001'
assert summary['image']['id']==freeze['image']=='sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba'
assert summary['ledger_sha256']==freeze['ledger_sha256']==sha(root/'scripts/linux_ledger.json')=='0e2b85488931d7e807baaccea0b5aee5a41385072fa241c0f6e15efbd2ef59aa'
assert summary['baseline_sha256']==freeze['baseline_sha256']=='41f3dfa99dda77dc2ccaedaa4a867903b062c316bddc6c01f3314d6caf733cdb'
assert all(sha(root/n)==d for n,d in summary['locks'].items())
stdout=(here/'actual2-whole-host.stdout.txt').read_text(encoding='utf-8')
stderr=(here/'actual2-whole-host.stderr.txt').read_bytes(); assert not stderr
marker='LINUX-GATE-RESULT '
def payload(path):
    raw=path.read_text(encoding='utf-8')
    rows=[json.loads(line[len(marker):]) for line in raw.splitlines() if line.startswith(marker)]
    assert len(rows)==1
    return raw,rows[0]
raw_reports={}; raws={}
for name in ['tools','pytest-A','pytest-B']:
    raw,rept=payload(gate/(name+'.log')); raws[name]=raw; raw_reports[name]=rept
    assert rept['machine']=='x86_64' and rept['python']=='3.14.8'
    assert summary['containers'][name]['machine']==rept['machine'] and summary['containers'][name]['python']==rept['python']
    assert summary['containers'][name]['started_utc']==rept['started_utc']
    assert rept['steps']['snapshot']['exit']==0 and rept['steps']['snapshot']['files']==985 and rept['steps']['snapshot']['skipped']==0
    assert rept['steps']['install']['exit']==0
stdout_reports=[json.loads(line[len(marker):]) for line in stdout.splitlines() if line.startswith(marker)]
canon=lambda obj:json.dumps(obj,sort_keys=True,separators=(',',':'))
# The ordinary host CLI prints progress and counts, not the three inner payloads.
assert not stdout_reports
assert 'started tools' in stdout and 'started pytest-A' in stdout and 'started pytest-B' in stdout
assert (summary['verdict']+' '+freeze['label']+':') in stdout
assert summary['counts']['pytest-A'] == raw_reports['pytest-A']['steps']['pytest-A']['report']['outcomes']
assert summary['counts']['pytest-B'] == raw_reports['pytest-B']['steps']['pytest-B']['report']['outcomes']
prior=Path(freeze['prior_green_directory'])
assert sha(prior/'summary.json')==freeze['prior_green_summary_sha256']
prior_summary=load(prior/'summary.json'); assert prior_summary['verdict']=='GREEN'
known={}; actual={}; comparisons={}
for leg in ['A','B']:
    name='pytest-'+leg; step=raw_reports[name]['steps'][name]; report=step['report']
    assert set(raw_reports[name]['steps'])=={'snapshot','install',name}
    assert report['outcomes']==summary['counts'][name] and report['deselected']==0
    assert step['exit']==report['exit_status']
    assert f'===== {name}: /opt/venv/bin/python -m pytest -p scripts.linux_gate ' in raws[name]
    commandline=next(line for line in raws[name].splitlines() if line.startswith('===== '+name+':'))
    assert ' --continue-on-collection-errors ' in commandline and commandline.endswith(' -q')
    assert ' -k ' not in commandline and ' -m ' not in commandline.split(' -m pytest ',1)[1]
    _,previous=payload(prior/(name+'.log')); old=previous['steps'][name]['report']
    failure_key=lambda row:(row['id'],row['kind'],row['fingerprint'])
    known[name]=sorted(map(failure_key,old['failures'])); actual[name]=sorted(map(failure_key,report['failures']))
    comparisons[name]={'exact_original_failure_ids_kinds_fingerprints':actual[name]==known[name],'exact_original_skip_reasons_counts':report['skips']==old['skips'],'actual_outcomes':report['outcomes'],'deselected':report['deselected'],'expected_original_failures':known[name],'actual_failures':actual[name]}
    counts=report['outcomes']
    assert re.search(r'\b'+str(counts.get('passed',0))+r' passed\b',raws[name])
    assert counts.get('passed',0)>=24625
    assert counts['passed'] == old['outcomes']['passed'] + 74
tools=raw_reports['tools']['steps']; _,oldtools=payload(prior/'tools.log')
assert set(tools)=={'snapshot','install','ruff-check','ruff-format','mypy','lint-imports','lock-verify'}
mykey=lambda row:(row['file'],row['code'],row['message'])
newmypy=collections.Counter(map(mykey,tools['mypy'].get('errors',[])))
oldmypy=collections.Counter(map(mykey,oldtools['steps']['mypy'].get('errors',[])))
comparisons['tools']={'ordinary_tool_exits':{n:row['exit'] for n,row in tools.items()},'original_mypy_errors_exact':newmypy==oldmypy,'original_mypy_count':sum(oldmypy.values()),'actual_mypy_count':sum(newmypy.values())}
green=(summary['verdict']=='GREEN' and not summary['findings'] and host['exit']==0 and all(v['exact_original_failure_ids_kinds_fingerprints'] and v['exact_original_skip_reasons_counts'] for n,v in comparisons.items() if n.startswith('pytest-')) and newmypy==oldmypy and all(tools[n]['exit']==0 for n in ['ruff-check','ruff-format','lint-imports','lock-verify']))
assert (summary['verdict']=='GREEN')==(host['exit']==0)
evidence={str(p.relative_to(root)):sha(p) for p in [freeze_path,hostfile,here/'actual2-whole-host.stdout.txt',here/'actual2-whole-host.stderr.txt',gate/'summary.json',gate/'tools.log',gate/'pytest-A.log',gate/'pytest-B.log',prior/'summary.json']}
stable()
out=here/'actual2-whole-completed-root-audit-v1.json'; assert not out.exists()
out.write_text(json.dumps({'status':'CLOSED_ROOT_COMPLETED_COMBINED_WHOLE_ARTIFACT_AUDIT','gate_verdict':summary['verdict'],'host_exit':host['exit'],'findings':summary['findings'],'whole_green_component_acceptance_eligible':green,'source984_SAME2_inventory985_hashonly_HEAD_origin_cleanstatus_exact':True,'raw_three_reports_match_host_and_summary':True,'original_image_locks_gate_ledger_baseline_unchanged':True,'comparisons':comparisons,'observed_counts':summary['counts'],'evidence_pins':evidence,'successful_individual_node_IDs_claimed_from_nonverbose_whole':False,'original_quality_whole_RED_and_funding449_RED_immutable':True,'full_R11_69_18P_ENTRY_UTC_nonflat_durableorders_protection_providers_learning_economics_accepted':False,'next':'Independent completed raw audit before any source/HF/SAME2 edits; only dual-GREEN accepts these bounded components.'},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'receipt':str(out),'sha256':sha(out),'gate_verdict':summary['verdict'],'component_acceptance_eligible':green,'observed_counts':summary['counts']}))
