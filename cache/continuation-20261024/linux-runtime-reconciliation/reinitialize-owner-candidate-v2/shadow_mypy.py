from pathlib import Path
import hashlib, json, os, subprocess, time
ROOT=Path('C:/Users/NSDAA/CRYPTO')
WT=Path('C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO')
B=ROOT/'.cache/continuation-20261024/linux-runtime-reconciliation/reinitialize-owner-candidate-v2'
original_request=ROOT/'.cache/continuation-20261024/linux-runtime-reconciliation/l6-recovery-source-checkpoint/actual-worktree-mypy.json'
req=json.loads(original_request.read_text(encoding='utf-8'))
sha=lambda b:hashlib.sha256(b).hexdigest()
context=req['targets']+['pyproject.toml']
before={p:sha((WT/p).read_bytes()) for p in context}
paths=['src/trader/admin/vault/filevault.py','tests/unit/vault/test_file_vault_io.py']
cmd=[str(ROOT/'.venv/Scripts/python.exe'),'-I','-m','mypy','--config-file',str(WT/'pyproject.toml'),'--cache-dir',str(B/'proof/mypy-cache')]
for p in paths: cmd+=['--shadow-file',str(WT/p),str(B/'source'/p)]
cmd += [str(WT/p) for p in paths]
request={'cwd':str(WT),'argv':cmd,'shadow_only':paths,'actual_context_before':before,'reuse_before_actual49_log_sha256':sha((original_request.parent/'actual-worktree-mypy.log').read_bytes()),'no_product_imports_or_native_tests':True,'no_package_mirror':True}
(B/'proof/mypy-request.json').write_text(json.dumps(request,indent=2)+'\n',encoding='utf-8')
env=os.environ.copy(); env['PYTHONPYCACHEPREFIX']=str(B/'proof/python-pycache')
start=time.monotonic_ns()
r=subprocess.run(cmd,cwd=WT,env=env,capture_output=True)
elapsed=time.monotonic_ns()-start
raw=r.stdout+r.stderr;(B/'proof/mypy.log').write_bytes(raw)
after={p:sha((WT/p).read_bytes()) for p in context}
assert before==after
result={'exit':r.returncode,'elapsed_ns':elapsed,'log_sha256':sha(raw),'actual_context_50_pins_unchanged':True,'shadow_only':paths,'raw':raw.decode(errors='replace')}
(B/'proof/mypy-result.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(json.dumps(result,indent=2))
