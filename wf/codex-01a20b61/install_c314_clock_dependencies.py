"""Install five hash-pinned public development dependencies into the existing C314."""
from importlib import metadata
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import sysconfig
import zipfile

C=Path('C:/Users/NSDAA/CRYPTO')
O=C/'.cache/integration/p6-phase-join-01a20b61/c314-clock-development-deps-v1'
proposal=json.loads((O/'PROPOSAL.json').read_bytes())
if hashlib.sha256((O/'PROPOSAL.json').read_bytes()).hexdigest()!='6e2c61b15061360706bbe29232e868d4cf5a55eb6c1d90c95e6dcfa522ccd6c6':
    raise RuntimeError('Changed concrete proposal')
if Path(sys.executable).resolve()!=Path('C:/Python314/python.exe').resolve() or Path(sysconfig.get_paths()['purelib']).resolve()!=Path('C:/Python314/Lib/site-packages').resolve():
    raise RuntimeError('Wrong development interpreter or install destination')
expected={k:v['version'] for k,v in proposal['packages'].items()}
installed={d.metadata['Name'].lower().replace('_','-'):d.version for d in metadata.distributions()}
present={k:installed[k] for k in expected if k in installed}
if present:
    raise RuntimeError('Preserve changed shared development environment: '+str(present))
if any((O/name).exists() for name in ('BEFORE.json','pip-install.stdout.txt','pip-install.stderr.txt','pip-install-report.json','INSTALL-RESULT.json')):
    raise RuntimeError('Preserve existing install evidence')
(O/'BEFORE.json').write_text(json.dumps({'interpreter':sys.executable,'purelib':sysconfig.get_paths()['purelib'],'target_packages_present':present,'product_imports':False},indent=2)+'\n')
argv=[sys.executable,'-I','-m','pip','--isolated','install','--no-input','--disable-pip-version-check','--only-binary=:all:','--require-hashes','--no-deps','--report',str(O/'pip-install-report.json'),'-r',str(O/'requirements.txt')]
with (O/'pip-install.stdout.txt').open('xb') as out,(O/'pip-install.stderr.txt').open('xb') as err:
    p=subprocess.run(argv,cwd=C,stdout=out,stderr=err)
if p.returncode:
    (O/'INSTALL-RESULT.json').write_text(json.dumps({'status':'INSTALL_FAILED_PRESERVE_ENVIRONMENT_AND_LOGS','exit':p.returncode,'source_changes':False,'product_imports':False},indent=2)+'\n')
    raise SystemExit(p.returncode)
after={d.metadata['Name'].lower().replace('_','-'):d.version for d in metadata.distributions()}
actual={k:after.get(k) for k in expected}
if actual!=expected:
    raise RuntimeError('Installed version metadata mismatch')
report=json.loads((O/'pip-install-report.json').read_bytes())
rows={r['metadata']['name'].lower().replace('_','-'):r for r in report['install']}
if set(rows)!=set(expected) or any(rows[n]['download_info']['archive_info']['hashes']['sha256']!=proposal['packages'][n]['sha256'] for n in expected):
    raise RuntimeError('Actual installed wheel/hash report mismatch')
check=subprocess.run([sys.executable,'-I','-m','pip','--isolated','check'],cwd=C,capture_output=True)
(O/'pip-check.stdout.txt').write_bytes(check.stdout)
(O/'pip-check.stderr.txt').write_bytes(check.stderr)
result={'status':'EXACT_DEVELOPMENT_DEPENDENCIES_INSTALLED_METADATA_VERIFIED','interpreter':sys.executable,'packages':actual,'actual_five_wheel_hashes_match_reviewable_dryrun':True,'pip_check_exit':check.returncode,'product_imports_or_Windows_product_tests':False,'qualified_source_native_program_or_tool_changed':False,'venv_keys_ACL_integrity_credentials_RouterOS_changed':False,'SSH_auth_or_census_executed_here':False,'qualified_b9_source_reuse_boundary':'Same source/native5053/helper72f/tool43acd; P7 alone validates official metadata transport and real fresh census. No Root ACK/retire or native acceptance.'}
(O/'INSTALL-RESULT.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
files={p.name:p.read_bytes() for p in O.iterdir() if p.is_file()}
archive=O/'C314-DEVELOPMENT-CLOCK-DEPENDENCIES.zip'
with zipfile.ZipFile(archive,'x',compression=zipfile.ZIP_DEFLATED) as z:
    for name,raw in sorted(files.items()):z.writestr(name,raw)
with zipfile.ZipFile(archive) as z:
    if z.testzip() is not None or set(z.namelist())!=set(files) or any(z.read(n)!=raw for n,raw in files.items()):
        raise RuntimeError('Archive byte/CRC verification failed')
print(json.dumps({**result,'result_sha256':hashlib.sha256((O/'INSTALL-RESULT.json').read_bytes()).hexdigest(),'archive_sha256':hashlib.sha256(archive.read_bytes()).hexdigest(),'byte_crc_members':len(files)}))
raise SystemExit(check.returncode)
