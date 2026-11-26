from pathlib import Path
import ast
import hashlib
import importlib.util
import json
import shutil
import subprocess
import sys

OUT=Path(__file__).resolve().parent
RUN=OUT/'admin-static01'
RUN.mkdir(exist_ok=False)
path=OUT/'admin_source_only_proposal.py'
ruff='C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe'
raw=path.read_bytes()
formatted=subprocess.run([ruff,'format','--stdin-filename','scripts/h3_source_only_disposition.py','-'],input=raw,capture_output=True)
assert formatted.returncode==0
assert ast.dump(ast.parse(raw),include_attributes=False)==ast.dump(ast.parse(formatted.stdout),include_attributes=False)
path.write_bytes(formatted.stdout)
lint=subprocess.run([ruff,'check','--stdin-filename','scripts/h3_source_only_disposition.py','-'],input=formatted.stdout,capture_output=True)
(RUN/'ruff.stdout').write_bytes(lint.stdout)
(RUN/'ruff.stderr').write_bytes(lint.stderr)
assert lint.returncode==0,lint.stdout.decode()
spec=importlib.util.spec_from_file_location('_admin_source_check',path)
module=importlib.util.module_from_spec(spec)
sys.modules[spec.name]=module
spec.loader.exec_module(module)
program=module.program()
tree=ast.parse(program)
calls={n.func.attr for n in ast.walk(tree) if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute)}
for forbidden in ['chmod','fchmod','chown','fchown','rename','replace','kill','killpg','pidfd_send_signal','run_installed_role','_root_role_namespace_census','_root_role_remove_marker','retire']:
    assert forbidden not in calls,forbidden
assert 'O_CREAT' not in program and 'namespace-census.json' not in program and '_ROOT_ROLE_CLEAN' not in program
assert program.index('"FINAL_FULL_RECHECK"')<program.index('os.unlink(')
assert program.index('sequence.append("uncertainty.json")')<program.index('for relative in sequence:')
gate=module.load_gate()
command=module.command('census')
argv=gate.ssh_argv(gate.RouterLink.default('test3').target,'ssh',gate.remote_command(command))
units=len(subprocess.list2cmdline(argv))
assert units<32000
cache=RUN/'mypy-cache'
cache.mkdir()
resolved=cache.resolve(strict=True)
assert resolved.parent==RUN.resolve(strict=True) and not cache.is_symlink() and not cache.is_junction()
try:
    mypy=subprocess.run(['C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe','-m','mypy','--strict','--cache-dir',str(cache),str(path)],capture_output=True,timeout=120)
    (RUN/'mypy.stdout').write_bytes(mypy.stdout)
    (RUN/'mypy.stderr').write_bytes(mypy.stderr)
finally:
    assert resolved.parent==RUN.resolve(strict=True) and not cache.is_symlink() and not cache.is_junction()
    shutil.rmtree(resolved)
receipt={'host_AST':'PASS','native_literal_AST':'PASS','stdin_Ruff':lint.returncode,'strict_Mypy':mypy.returncode,'mypy_stdout':mypy.stdout.decode(),'program_sha256':hashlib.sha256(program.encode()).hexdigest(),'proposal_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'Windows_command_units':units,'forbidden_effect_calls_absent':True,'no_native_creates_census_or_success_clean':True,'full_recheck_before_first_unlink':True,'marker_last_sequence':True,'owned_mypy_cache_removed':not cache.exists(),'runtime_tests_target_calls':0}
(RUN/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n',encoding='utf-8')
print(json.dumps(receipt,indent=2))
raise SystemExit(mypy.returncode)
