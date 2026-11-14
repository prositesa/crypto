from pathlib import Path
from datetime import datetime,timezone
import subprocess,json,hashlib,ast
R=Path('C:/Users/NSDAA/CRYPTO');P=R/'.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/native-core-schema-export-proposal-v1/proposal';T=P/'typed_inputs';O=P/'mypy-source-r1';O.mkdir(exist_ok=False)
def sha(x):return hashlib.sha256(x).hexdigest()
overlay={}
for path in (P/'target').rglob('*'):
    if not path.is_file():continue
    rel=path.relative_to(P/'target').as_posix();raw=path.read_bytes();target=T/rel;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(raw);overlay[rel]=sha(raw)
paths=['src/trader/store/runtime.py','src/trader/sys/service/admin_reads.py','src/trader/sys/service/admin_composition.py','src/trader_domain/admin_wire.py']
for path in paths:ast.parse((T/path).read_text(encoding='utf-8'))
cmd=[str(R/'.venv/Scripts/python.exe'),'-I','-B','-X','utf8','-m','mypy','--strict','--config-file','pyproject.toml','--cache-dir','.cache/mypy-source-r1',*paths]
run=subprocess.run(cmd,cwd=T,capture_output=True);log=O/'mypy.log';log.write_bytes(run.stdout+run.stderr)
out={'at':datetime.now(timezone.utc).isoformat(),'status':'CONFIGURED_STRICT_MYPY_SOURCE4_STATIC_ONLY','command':cmd,'cwd':str(T),'exit':run.returncode,'log_sha256':sha(log.read_bytes()),'overlay':overlay,'typed_inputs_sha256':sha((P/'TYPED_INPUTS.json').read_bytes()),'no_product_imports_or_tests':True,'dependency_qualification':'UNQUALIFIED plannedcache overlay; no physical/development join or actualacceptance'}
(O/'RESULT.json').write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');print(json.dumps({'exit':run.returncode,'log':str(log),'log_sha256':out['log_sha256']},indent=2));print(log.read_text(encoding='utf-8'));raise SystemExit(run.returncode)
