from pathlib import Path
from datetime import datetime,timezone
import hashlib,json,subprocess
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/wf_716d3a0b-6d1-1';J=R/'.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/native-core-schema-export-proposal-v1/retained-startup-join-v1';A=J/'author-v1';T=A/'typed_inputs';O=A/'static-current-r1';O.mkdir()
pins={
'src/trader/risk/__init__.py':'bc60ff18b0cad42062e4cf3a5a0688ddfb9cb58643c4d9e80abeb1eb53256d49',
'src/trader/risk/paper_prepared.py':'2aea0c93f427dabee0720831960d1a50887801e169008e2e7a23d7b12d8f1a71',
'src/trader/sys/service/paper_inputs.py':'511c78127f8a049fade829446e56459acc0d5063b1a7d3917708d2fda3e3cb6d',
'src/trader/sys/service/paper_runtime.py':'1d629d3f5e85d20f5bd09af47bc8e22f8a0f557abcafdaaca095770c4bbe03d6',
'src/trader/sys/service/paper_service.py':'b1971cd06b835ebc6e2ae3e011d4ce220aaf58e904f5b89004f45b02b3a0e6c9',
}
def sha(raw):return hashlib.sha256(raw).hexdigest()
for name,expected in pins.items():
    raw=(W/name).read_bytes();assert sha(raw)==expected,(name,'before drift')
    p=A/'dependency-current'/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(raw);(T/name).write_bytes(raw)
names=list(json.loads((A/'LEASE.json').read_text(encoding='utf-8'))['exact_cache_paths_before_sha256'])
run=subprocess.run([str(R/'.venv/Scripts/python.exe'),'-I','-B','-X','utf8','-m','mypy','--strict','--config-file','pyproject.toml','--cache-dir',str(O/'mypy-cache'),*names],cwd=T,capture_output=True);log=O/'mypy.log';log.write_bytes(run.stdout+run.stderr)
after={}
for name,expected in pins.items():
    after[name]=sha((W/name).read_bytes());assert after[name]==expected,(name,'after drift')
for name,expected in json.loads((A/'LEASE.json').read_text(encoding='utf-8'))['exact_cache_paths_before_sha256'].items():assert sha((W/name).read_bytes())==expected,(name,'source physical drift')
out={'at':datetime.now(timezone.utc).isoformat(),'status':'CURRENT_ALLOWED_DEPENDENCY5_STRICT_MYPY3_STATIC_ONLY','exit':run.returncode,'log_sha256':sha(log.read_bytes()),'before_after5':after,'source3_physical_beforepins_held':True,'scope':'Original typed closure + finite current15 + current R16 consumed5; remaining package inputs retain declared historical snapshots, no whole current-product/runtime qualification.'};(O/'RESULT.json').write_text(json.dumps(out,indent=2)+'\n',encoding='utf-8');print(json.dumps(out,indent=2));print(log.read_text(encoding='utf-8'));raise SystemExit(run.returncode)
