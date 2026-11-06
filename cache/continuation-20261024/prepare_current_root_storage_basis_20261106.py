from pathlib import Path
import hashlib
import json
import os
import shutil
import zipfile

R=Path('C:/Users/NSDAA/CRYPTO')
A=R/'.cache/continuation-20261024/linux-archives/P6-CURRENT-MAIN-STORAGEFIX-20261106'
T=R/'.cache/p6-full-closure/p6-account-control-H2-20261105/logout-producer/implementation/p6/v3/native-preparation/root-manual-current-f324'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
m=json.loads((A/'manifest.json').read_text(encoding='utf-8'))
assert m['head']=='f32470978c839e2dc3ec0c548294e58fe0cbd9ea' and len(m['files'])==2309
assert sha(A/'source.zip')==m['archive_sha256']=='fc0426268054fe0e286153d675dc066405ab3d76b4374bbdd165704b0fe9ab6d'
fixture='tests/unit/deploy/test_brain_account_operation_lifecycle.py'
assert m['files'][fixture]=='e8c3fcd143733965405bb42b231ba045819589ac6cbead61f5fdbb8fa27e5554'
with zipfile.ZipFile(A/'source.zip') as z:
    files=[i.filename for i in z.infolist() if not i.is_dir()]
    assert len(files)==2309 and set(files)==set(m['files'])
    assert all(hashlib.sha256(z.read(n)).hexdigest()==h for n,h in m['files'].items())
assert not T.exists();T.mkdir()
for n,h in m['files'].items():
    original=A/'source'/n;copy=T/'source'/n
    assert sha(original)==h;copy.parent.mkdir(parents=True,exist_ok=True);os.link(original,copy)
    assert sha(copy)==h
shutil.copyfile(A/'source.zip',T/'frozen.zip')
m.update(file_count=2309,format_translation_only=True,original_manifest_sha256=sha(A/'manifest.json'),
 original_archive=str(A),source_qualification='EXACT_COMMITTED_GIT_CURRENT_MAIN_F324; ALL2309; NO_OVERLAY_OR_OMISSION; FORMAT_TRANSLATION_ONLY')
(T/'manifest.json').write_text(json.dumps(m,indent=2)+'\n',encoding='utf-8')
driver=R/'.cache/p6-full-closure/root_supplement_v2_20261106.py'
assert sha(driver)=='74c483e44953654183a2957b2f269163d8e0548fd290ad403a79fadb6220e58b'
proof={'head':m['head'],'files':2309,'archive_sha256':m['archive_sha256'],'manifest_sha256':sha(T/'manifest.json'),
 'driver_sha256':sha(driver),'fixture':m['files'][fixture],'scope':'Same original2Root storage/replay controls ONLY; no ordinary/helper/policy replay or ARMfactory/phaseapproval',
 'original_Root_RED':'27b9 source896/imageheld/retained84ff preserved; exact1line fixture-only reviewed IRd880',
 'native':'UNRUN; next explicit nativeX86Root supplemental runner'}
(T/'ROOT_BASIS_PREFLIGHT.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
print(json.dumps(proof),flush=True)
