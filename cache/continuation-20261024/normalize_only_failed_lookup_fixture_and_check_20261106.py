from pathlib import Path
import ast
import hashlib
import json
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-attestd-runkinds'
T=R/'.cache/p6-full-closure/p6-account-control-H2-20261105/logout-producer/implementation/root/lookup29-integrated-v4'
f=json.loads((T/'PREPARED_SOURCE.json').read_text(encoding='utf-8'))
old_results=json.loads((T/'ACTUAL_COMBINED_STATICS.json').read_text(encoding='utf-8'))
assert [r['exit'] for r in old_results]==[0,0,1]
name='tests/unit/deploy/test_brain_account_operation_lifecycle.py'
old=(W/name).read_bytes();assert old==(T/'files'/name).read_bytes()
assert hashlib.sha256(old).hexdigest()=='3492478f1cd937bd35c3ce07ae9c0610565d3ed35065e054b6fc7ae2db61b7ce'
new=old.replace(b'\r\n',b'\n');assert new!=old and b'\r' not in new
assert ast.dump(ast.parse(old.decode('utf-8')),include_attributes=False)==ast.dump(ast.parse(new.decode('utf-8')),include_attributes=False)
(T/'ORIGINAL_CRLF_WHOLE_FIXTURE.bin').write_bytes(old)
(W/name).write_bytes(new)
proof={'state':'ONLY_CRLF_TO_LF_BYTE_NORMALIZATION_AFTER_ACTUAL_FORMAT_RED',
 'path':name,'original_frozen_sha256':hashlib.sha256(old).hexdigest(),
 'actual_normalized_sha256':hashlib.sha256(new).hexdigest(),
 'entire_module_AST_exact':True,'all_other31_candidate_bytes_exact':True,
 'failure_evidence':'ACTUAL_COMBINED_STATICS.json original exits0,0,1 preserved',
 'no_tests_or_assertions_or_logic_changed':True}
(T/'FIXTURE_EOL_NORMALIZATION.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
python=R/'.venv/Scripts/python.exe'
commands=[[str(python),'-I','-m','ruff','format','--check',name],
 [str(python),'-I','-m','mypy','--strict','--cache-dir',str(T/'combined-mypy-cache'),
  *[n for n in f['groups'] if n.endswith('.py') and not n.startswith('tests/architecture/')]]]
results=[]
for command in commands:
 d=subprocess.run(command,cwd=W,capture_output=True)
 row={'command':command,'exit':d.returncode,'output':(d.stdout+d.stderr).decode('utf-8')};results.append(row)
 (T/'COMBINED_AFTER_EOL_REPAIR_STATICS.json').write_text(json.dumps(results,indent=2)+'\n',encoding='utf-8')
 print(json.dumps({'exit':d.returncode,'tool':command[4],'output':row['output'][:7000]}),flush=True)
 if d.returncode:raise SystemExit(d.returncode)
actual={n:hashlib.sha256((W/n).read_bytes()).hexdigest() for n in f['groups']}
assert all(h==f['groups'][n]['candidate'] or n==name for n,h in actual.items())
(T/'ACTUAL32_SOURCE_PINS.json').write_text(json.dumps(actual,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'state':'COMBINED_STATICS_GREEN_SOURCE_UNCOMMITTED','files':32,'old_format_failure_preserved':True}),flush=True)
