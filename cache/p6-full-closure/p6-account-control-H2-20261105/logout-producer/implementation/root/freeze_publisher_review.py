from pathlib import Path
import hashlib
import json
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO');HERE=Path(__file__).resolve().parent
def sha(data):return hashlib.sha256(data).hexdigest()
old=HERE/'preformat/deploy/router/supervisor_image.py'
result=subprocess.run([str(ROOT/'.venv/Scripts/python.exe'),'-I','-m','ruff','format','--stdin-filename','deploy/router/supervisor_image.py','-'],input=old.read_bytes(),cwd=ROOT,capture_output=True,check=True)
assert sha(result.stdout)=='b185cb68757520a31ea9909d21e4e41ca0f599ceb20095cbfbb16dd0c67c70d2'
target=HERE/'publisher-original-b185.py';assert not target.exists();target.write_bytes(result.stdout)
names=['deploy/router/supervisor_image.py','deploy/router/Dockerfile','scripts/deploy/build_image_context.py','tests/unit/deploy/test_account_operation_policy_projection.py']
proof={'state':'FROZEN_REMEDY_SOURCE_FOR_INDEPENDENT_REVIEW; TESTS_NATIVE_UNRUN; NOT_PRODUCT_READY',
 'pins':{n:sha((HERE/'files'/n).read_bytes()) for n in names},'original_publisher_sha256':sha(result.stdout),
 'original_review_sha256':'8ce6ff14e9b779b1cf8a8ff9126b39798d8f573ccb1f5c00889bc0f4318672a0',
 'claimed_remedy':'Actual same coordinator _publication_parent Root-RW custody+sharedflock held pre-read/write/postread/common; conditional exact-byte retirement on latefailure; genuine expectedNone absence+retirement under same lock; known module helper/ValueError fixedImageError boundary, no malformedNone fallback.',
 'static':'Ruff+format2source GREEN writer-retirement; mypy2source GREEN; WHOLE policytests Ruff/format+mypy2 GREEN round2; all earlier errors preserved',
 'tests':'15 ordinary DATA cases +6 separately explicit nativeRoot x86 FS controls UNRUN. Metadata/coordinator/release/clockfacades areDATA not actual approvedinstallation/source/topology. Oldexistingmethod4arg causal IDs exist, no new-API witness.',
 'open':'Native causal/remedy/oldaffected checks, independentsourcefindings/currentarchitecture/SIclassification/release/deploy/fullphase. Existing test_image_context original retainedpending actualbuilder/newRootmoduleintegration.'}
out=HERE/'DRAFT_FREEZE_FOR_REVIEW.json';assert not out.exists();out.write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
print(json.dumps(proof),flush=True)
