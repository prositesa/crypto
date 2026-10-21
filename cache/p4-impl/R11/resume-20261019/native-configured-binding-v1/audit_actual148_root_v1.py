"""Root read-only actual focused source/raw audit before shared checkpoint edits."""
import hashlib
import json
from pathlib import Path
import subprocess

repo = Path('C:/Users/NSDAA/CRYPTO')
here = Path(__file__).resolve().parent
sha = lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
freeze_path = here / 'actual148-before-v1.json'
assert sha(freeze_path) == 'a8eca9a095d448ad5f47c7dccd930863a18543928e4250251a09724495c404af'
host_path = here / 'actual148-host-v1-result.json'
assert sha(host_path) == 'bb06e290e1a654d70fde990241ed285c69ec32b9ab3fc40c6e0be21b57cac3a4'
freeze, host = json.loads(freeze_path.read_text()), json.loads(host_path.read_text())
assert host['exit'] == 0 and host['freeze_sha256'] == sha(freeze_path)
assert len(freeze['pins']) == 968 and all(sha(repo/name) == value for name,value in freeze['pins'].items())
assert all(sha(Path(name)) == value for name,value in freeze['shared_memory_pins'].items())
git = lambda *args:subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=repo).decode().strip()
assert git('rev-parse','HEAD') == git('rev-parse','origin/main') == freeze['head']
assert git('status','--porcelain') == freeze['status']
bundle = json.loads((here / 'candidate-bundle-sourcev3-testv8-six.json').read_text())
assert all(sha(repo/name) == row['candidate_sha256'] for name,row in bundle['paths'].items())
run = repo / '.cache/linux-gate/R11-CONFIGURED-BINDING-ACTUAL148/run-0001'
summary = json.loads((run / 'summary.json').read_text())
raw = (run / 'pytest-B.log').read_text()
inner, = [json.loads(line.removeprefix('LINUX-GATE-RESULT ')) for line in raw.splitlines() if line.startswith('LINUX-GATE-RESULT ')]
assert inner['machine'] == 'x86_64' and inner['python'] == '3.14.8'
assert inner['steps']['snapshot']['files'] == 969 and inner['steps']['snapshot']['skipped'] == 0
assert inner['steps']['snapshot']['exit'] == inner['steps']['install']['exit'] == 0
step = inner['steps']['pytest-B']
assert step['exit'] == 0 and step['report'] == {'exit_status':0,'outcomes':{'passed':148},'deselected':0,'failures':[],'skips':{}}
assert summary['verdict'] == 'GREEN' and not summary['findings']
assert summary['steps'] == inner['steps']
header, = [line for line in raw.splitlines() if line.startswith('===== pytest-B: ')]
assert header.endswith(' -q tests/unit/ctl/test_native_risk_policy_binding.py tests/unit/ctl/test_paper_fee_wiring.py tests/unit/ctl/test_native_risk_config_source.py tests/unit/ctl/test_stage_a_wiring.py')
out = here / 'actual148-root-audit-v1.json'
assert not out.exists()
out.write_text(json.dumps({'status':'PASS_ACTUAL148_FOCUSED_RAW_AND_SOURCE968_SAME2',
 'head':freeze['head'],'source_freeze_sha256':sha(freeze_path),'all968_tracked_plus_new_bytes_exact':True,
 'same_existing_memory2_exact':True,'all6_actual_match_reviewed_candidate_statics_epoch':True,
 'source_adoption_sha256':sha(here/'actual-adoption-six-v1.json'),
 'raw_sha256':{p.name:sha(p) for p in run.iterdir() if p.is_file()},
 'outcomes':step['report'],'seconds':step['seconds'],'normal_full4_modules_no_selector_or_tb_override':True,
 'snapshot_count_observed':969,'snapshot_boundary':'Tracked968 frozen. Existing ignored project app-setting is the extra snapshot file; no retrospective before/after pin claim for that nonproduct file. Next whole driver pins its hash and complete inventory without displaying/mirroring its contents.',
 'scope':'Focused actual6 custody component only. Whole gate24109 next; fullR11/ENTRY/evaluate-recheck/nonflat/durability/encrypted vault/mail/economic acceptance remain incomplete.'},indent=2)+'\n')
print(json.dumps({'receipt':str(out),'sha256':sha(out),'outcomes':step['report']}))
