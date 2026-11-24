"""Pin only existing development-clock dependencies; do not import product code."""
import hashlib
import json
from pathlib import Path
from urllib.parse import urlsplit

C=Path('C:/Users/NSDAA/CRYPTO')
P=C/'.cache/integration/p6-phase-join-01a20b61'
O=P/'c314-clock-development-deps-v1'
if O.exists():
    raise RuntimeError('Preserve existing dependency proposal')
raw=(P/'c314-clock-development-deps-dryrun.json').read_bytes()
d=json.loads(raw)
expected={'pydantic':'2.13.5','pydantic-core':'2.46.5','annotated-types':'0.8.0','typing-extensions':'4.16.0','typing-inspection':'0.4.4'}
rows={}
requirements=[]
for row in d['install']:
    name=row['metadata']['name'].lower().replace('_','-')
    version=row['metadata']['version']
    url=row['download_info']['url']
    sha=row['download_info']['archive_info']['hashes']['sha256']
    u=urlsplit(url)
    if name in rows or expected.get(name)!=version or u.scheme!='https' or u.hostname!='files.pythonhosted.org' or not u.path.endswith('.whl') or len(sha)!=64:
        raise RuntimeError('Unexpected dependency/version/primary wheel origin')
    rows[name]={'version':version,'url':url,'sha256':sha}
    requirements.append(f'{name}=={version} --hash=sha256:{sha}')
if set(rows)!=set(expected):
    raise RuntimeError('Dependency set expanded or incomplete')
O.mkdir(parents=True)
(O/'requirements.txt').write_text('\n'.join(sorted(requirements))+'\n',encoding='utf-8')
proof={'status':'EXACT_FIVE_DEVELOPMENT_DEPENDENCIES_PREPARED_NOT_INSTALLED','interpreter':'C:/Python314/python.exe','same_versions_as_existing_repository_venv':True,'dryrun_sha256':hashlib.sha256(raw).hexdigest(),'packages':rows,'product_imports_or_Windows_product_tests':False,'source_or_keys_or_ACL_or_integrity_changes':False,'native_program_change':False,'goal':'Keep qualified b9 centralClock/native5053 code and existing Medium-integrity C314 transport; no venv Low-integrity agent-pipe access change.'}
(O/'PROPOSAL.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'proposal_sha256':hashlib.sha256((O/'PROPOSAL.json').read_bytes()).hexdigest(),'packages':expected,'requirements':str(O/'requirements.txt'),'installed':False}))
