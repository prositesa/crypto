from pathlib import Path
from datetime import datetime,timezone
import subprocess,json,hashlib,ast
R=Path('C:/Users/NSDAA/CRYPTO');P=R/'.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/native-core-schema-export-proposal-v1/proposal';T=P/'typed_inputs';O=P/'mypy-integrated9-r2';O.mkdir(exist_ok=False)
def sha(raw):return hashlib.sha256(raw).hexdigest()
overlay={}
for p in (P/'target').rglob('*'):
    if not p.is_file():continue
    name=p.relative_to(P/'target').as_posix();raw=p.read_bytes();target=T/name;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(raw);overlay[name]=sha(raw)
paths=['src/trader/store/runtime.py','src/trader/sys/service/admin_reads.py','src/trader/sys/service/admin_composition.py','src/trader_domain/admin_wire.py','tests/unit/service/test_admin_reads.py','tests/unit/service/test_admin_composition.py','tests/unit/service/test_server_admin.py','tests/unit/service/test_admin_wire.py','tests/architecture/test_tripwires.py']
for name in paths:compile(ast.parse((T/name).read_text(encoding='utf-8')),name,'exec',dont_inherit=True)
cmd=[str(R/'.venv/Scripts/python.exe'),'-I','-B','-X','utf8','-m','mypy','--strict','--config-file','pyproject.toml','--cache-dir','.cache/mypy-integrated9-r2',*paths]
run=subprocess.run(cmd,cwd=T,capture_output=True);log=O/'mypy.log';log.write_bytes(run.stdout+run.stderr)
out={'at':datetime.now(timezone.utc).isoformat(),'status':'REPAIRED_TYPED_INPUT_INTEGRATED_STRICT_MYPY9_STATIC_ONLY','command':cmd,'cwd':str(T),'exit':run.returncode,'log_sha256':sha(log.read_bytes()),'target9':{p:overlay[p] for p in paths},'all_explicit_overlay':overlay,'typed_inputs_sha256':sha((P/'TYPED_INPUTS.json').read_bytes()),'scope':'Original frozen public Python inputs only, exact cache prototype overlay; no product import, pytest/PG/native/runtime/fullsource/template access. Meta and currentP5 startup dependency join remains UNQUALIFIED.'}
(O/'RESULT.json').write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');print(json.dumps({'exit':run.returncode,'result':str(O/'RESULT.json'),'log_sha256':out['log_sha256']},indent=2));print(log.read_text(encoding='utf-8'));raise SystemExit(run.returncode)
