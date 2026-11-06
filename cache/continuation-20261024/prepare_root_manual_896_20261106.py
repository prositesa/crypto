from pathlib import Path
import ast
import hashlib
import json
import os
import shutil
import zipfile

R=Path('C:/Users/NSDAA/CRYPTO')
A=R/'.cache/continuation-20261024/linux-archives/P6-CHECKPOINT-896D-AFFECTED-20261106'
P=R/'.cache/p6-full-closure/p6-account-control-H2-20261105/logout-producer/implementation/p6/v3/native-preparation/root-supplement-review'
T=P.parent/'root-manual-source896'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(P/'INDEPENDENT_DELTA_REVIEW_UID.json')=='701ba4f02832c13bcac78b063b28b1560f4dfbcee7801f88eb4c9f7335f28c40'
assert sha(P/'root_supplement.PROPOSAL.py')=='74c483e44953654183a2957b2f269163d8e0548fd290ad403a79fadb6220e58b'
assert sha(R/'.cache/p6-full-closure/root_supplement.py')=='036ac2e2ef38e720a8b25c57ebec9a6d4e2f89ee0cb11fb246b28920029d2aa2'
assert sha(A/'manifest.json')=='e18a5030875359834634f997bb8faca05826bf8a7cf131cef1a7845d8608b02d'
m=json.loads((A/'manifest.json').read_text(encoding='utf-8'))
assert m['head']=='896d459aa1c227ff41249963f71053e9616aa23c'
assert len(m['files'])==2284 and sha(A/'source.zip')==m['archive_sha256']=='3193c693236599caec7295b8e1a005d432dcf15f349ca9f251970a2473bafdc4'
with zipfile.ZipFile(A/'source.zip') as z:
    zip_files=[i.filename for i in z.infolist() if not i.is_dir()]
    assert len(zip_files)==2284 and set(zip_files)==set(m['files'])
    assert all(hashlib.sha256(z.read(n)).hexdigest()==h for n,h in m['files'].items())
assert not T.exists();T.mkdir()
# Exact immutable files, hard-linked to the already guarded frozen archive. No overlays.
for n,h in m['files'].items():
    original=A/'source'/n;copy=T/'source'/n
    assert sha(original)==h
    copy.parent.mkdir(parents=True,exist_ok=True);os.link(original,copy)
    assert sha(copy)==h
shutil.copyfile(A/'source.zip',T/'frozen.zip')
m.update(file_count=2284,format_translation_only=True,
    original_manifest_sha256=sha(A/'manifest.json'),
    original_archive=str(A),
    source_qualification='EXACT_COMMITTED_GIT896_SOURCE; FULL2284; NO_OVERLAYS_OR_FILE_OMISSIONS; ARTIFACT_FORMAT_TRANSLATION_ONLY')
(T/'manifest.json').write_text(json.dumps(m,indent=2)+'\n',encoding='utf-8')
driver=R/'.cache/p6-full-closure/root_supplement_v2_20261106.py'
assert not driver.exists();driver.write_bytes((P/'root_supplement.PROPOSAL.py').read_bytes())
ast.parse(driver.read_text(encoding='utf-8'))
assert sha(driver)=='74c483e44953654183a2957b2f269163d8e0548fd290ad403a79fadb6220e58b'
proof={'state':'ROOT_ADOPTED_DRIVER_DELTA_SOURCE_ONLY; FOUR_NATIVE_CONTROLS_UNRUN',
    'target':str(T),'driver':str(driver),'driver_sha256':sha(driver),
    'review_sha256':sha(P/'INDEPENDENT_DELTA_REVIEW_UID.json'),
    'head':m['head'],'file_count':2284,'full_archive_sha256':sha(T/'frozen.zip'),
    'manifest_sha256':sha(T/'manifest.json'),
    'original_queued_driver_held':sha(R/'.cache/p6-full-closure/root_supplement.py'),
    'new_cases':['helper-no-start','account-root-storage'],
    'scope':'NATIVE_X86_ROOT_SUPPLEMENT_ONLY; NOT_ARM_FACTORY_RELEASE_OR_PHASE_APPROVAL'}
(T/'ROOT_ADOPTION.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
print(json.dumps(proof),flush=True)
