from pathlib import Path
import ast
import hashlib
import json
import zipfile

ROOT=Path('C:/Users/NSDAA/CRYPTO')
HERE=ROOT/'.cache/p6-full-closure/claude-integrated-review-pr48-20261105/high1-repair'
BASE=HERE/'native-root-original-4dd'
TARGET=HERE/'native-root-old-4dd-fixture-v2'
NAME='tests/unit/deploy/test_brain_runner_release_access.py'
def sha(data): return hashlib.sha256(data).hexdigest()
manifest=json.loads((BASE/'manifest.json').read_text(encoding='utf-8'))
assert manifest['head']=='4dd235ac00421d0c41de40e06ccf7fef91d2163c'
assert manifest['file_count']==2265
assert sha((BASE/'frozen.zip').read_bytes())==manifest['archive_sha256']
for name,digest in manifest['files'].items():
    assert sha((BASE/'source'/name).read_bytes())==digest,name
fixed=(HERE/'v2/files'/NAME).read_bytes()
assert sha(fixed)=='275c16ed286d1e38aeb69ce6931c40405bc47c6f3b69b892037a509ff61dc7cc'
assert manifest['files'][NAME]=='044b210cacef89e99aeccc83b732dcd17fb3a974b91f244a0335e66851dd2be1'
ast.parse(fixed.decode('utf-8'),filename=NAME)
assert sha((HERE/'v2/INDEPENDENT_FIXTURE_REVIEW_P6.json').read_bytes())=='c5be378eb7e5d0b897c7f6601dfc59e88108776c7b56dc51db731e87c46f51fd'
TARGET.mkdir()
source=TARGET/'source';source.mkdir()
with zipfile.ZipFile(BASE/'frozen.zip') as original, zipfile.ZipFile(TARGET/'frozen.zip','w') as overlay:
    names=set()
    for info in original.infolist():
        data=original.read(info)
        if not info.is_dir():
            assert info.filename in manifest['files']
            assert sha(data)==manifest['files'][info.filename]
            if info.filename==NAME:data=fixed
            destination=(source/info.filename).resolve()
            assert destination.is_relative_to(source.resolve())
            destination.parent.mkdir(parents=True,exist_ok=True)
            destination.write_bytes(data)
            names.add(info.filename)
        overlay.writestr(info,data)
    assert names==set(manifest['files'])
    overlay.comment=b'BASE_4dd235ac_PLUS_SOLE_REVIEWED_FIXTURE_OVERLAY_NOT_PURE_GIT'
files={n:sha((source/n).read_bytes()) for n in sorted(names)}
changed=[n for n in files if files[n]!=manifest['files'][n]]
assert changed==[NAME]
result={**manifest,'files':files,'archive_sha256':sha((TARGET/'frozen.zip').read_bytes()),
    'all_git_blobs_match':False,'source_basis':'OLD committed 4dd235ac + sole independently reviewed whole test fixture overlay. NOT a pure Git tree; all other2264 exact base bytes.',
    'base_archive_sha256':manifest['archive_sha256'],'base_manifest_sha256':sha((BASE/'manifest.json').read_bytes()),
    'overlay':{NAME:{'old':manifest['files'][NAME],'new':files[NAME]}},
    'production_unchanged':{n:files[n] for n in ('deploy/router/supervisor_image.py','deploy/router/trader_release.py')},
    'fixture_review_sha256':'c5be378eb7e5d0b897c7f6601dfc59e88108776c7b56dc51db731e87c46f51fd',
    'claim':'PR48 7ac30e006; canonical main46878f790; Root baseline only'}
(TARGET/'manifest.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(json.dumps({k:v for k,v in result.items() if k!='files'},indent=2),flush=True)
