from pathlib import Path
import ast
import hashlib
import json
import zipfile

ROOT = Path('C:/Users/NSDAA/CRYPTO')
HERE = Path(__file__).resolve().parent
BASE = ROOT/'.cache/p6-full-closure/claude-integrated-review-pr48-20261105/high1-repair/native-root-remedy-b0f'

def sha(data):
    return hashlib.sha256(data).hexdigest()

def write_json(path, data):
    assert not path.exists(), path
    path.write_text(json.dumps(data, indent=2)+'\n', encoding='utf-8')

names = ['deploy/router/supervisor_image.py', 'deploy/router/Dockerfile',
         'scripts/deploy/build_image_context.py',
         'tests/unit/deploy/test_account_operation_policy_projection.py']
new = HERE/'late-accept-v2'
new.mkdir()
pins = {}
for name in names:
    data = (HERE/'files'/name).read_bytes()
    target = new/'files'/name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    pins[name] = sha(data)
for name in ['static-late-accept.json','policy-tests-static-late-accept.json']:
    assert all(row['exit']==0 for row in json.loads((HERE/name).read_text(encoding='utf-8')))
assert json.loads((HERE/'mypy-late-accept.json').read_text(encoding='utf-8'))['exit']==0
test = names[-1]
tree = ast.parse((new/'files'/test).read_text(encoding='utf-8'))
for node in ast.walk(tree):
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr=='parametrize':
        arg=ast.literal_eval(node.args[0])
        arg=arg.split(',') if isinstance(arg,str) else arg
        assert 'request' not in [x.strip() for x in arg]
write_json(new/'SOURCE_READY.json', {
    'state':'FROZEN_CACHE_SOURCE; native tests UNRUN; NOT_PRODUCT_READY',
    'pins':pins,
    'source_review':'Prior P6 review8ce6 plus UIDaab3458fc OPEN ROOT-PUBLISHER-LATE-ACCEPT-01; remedy now exact owned-byte retirement under the same native parent lock after public accept final fence fails',
    'scope':'15 ordinary DATA cases plus7 explicit native x86 Root filesystem controls. Approval, native clock/mount topology and factory remain unproven.',
    'statics':'Ruff/format and mypy2 source + WHOLE tests GREEN; prior failures preserved',
    'ordinary_literal_cases':15,
    'native_controls':7,
    'literal_AST_preflight':True,
    'reserved_request_absent':True,
})
base = json.loads((BASE/'manifest.json').read_text(encoding='utf-8'))
assert base['head']=='b0f3b709f397889e97eae72ac3fb000170361423'
assert base['file_count']==2271
assert sha((BASE/'frozen.zip').read_bytes())==base['archive_sha256']
assert all(sha((BASE/'source'/n).read_bytes())==d for n,d in base['files'].items())
publishers = {'original-b185':HERE/'publisher-original-b185.py',
              'reviewed-c6':HERE/'publisher-reviewed-c6.py',
              'remedy':new/'files'/names[0]}
expected = {'original-b185':'b185cb68757520a31ea9909d21e4e41ca0f599ceb20095cbfbb16dd0c67c70d2',
            'reviewed-c6':'c6e5d5770b617230e0683ec0ecc35a5227646282926555738b7e14918206c124'}
for key,publisher in publishers.items():
    data=publisher.read_bytes()
    if key in expected:
        assert sha(data)==expected[key]
    out=new/('native-'+key)
    out.mkdir()
    source=out/'source'
    source.mkdir()
    overlays={names[0]:data,test:(new/'files'/test).read_bytes()}
    files={}
    with zipfile.ZipFile(out/'frozen.zip','w',compression=zipfile.ZIP_DEFLATED) as archive:
        for name in sorted(set(base['files'])|set(overlays)):
            body=overlays[name] if name in overlays else (BASE/'source'/name).read_bytes()
            dest=source/name
            dest.parent.mkdir(parents=True,exist_ok=True)
            dest.write_bytes(body)
            archive.writestr(name,body)
            files[name]=sha(body)
    assert len(files)==2272
    assert all(files[n]==d for n,d in base['files'].items() if n not in overlays)
    write_json(out/'manifest.json', {
        'head':base['head'], 'base_head':base['head'],
        'source_basis':'Explicit cache-only composed prototype: exact2271 b0f Git snapshot plus ONLY declared proposed supervisor_image and WHOLE new policy projection tests. NOT pure Git, NOT adopted production.',
        'all_git_blobs_match':False,
        'overlay_pins':{n:sha(b) for n,b in overlays.items()},
        'all_other_2270_base_files_exact':True,
        'file_count':len(files),'files':files,
        'archive_sha256':sha((out/'frozen.zip').read_bytes()),
        'authority':'SUPPLEMENTAL_X86_DATA_OR_ROOT_FS_ONLY; no real installation/Clock/mount/ARM/router/factory/release/deploy/phase acceptance',
    })
print(json.dumps({'freeze':str(new),'source_pins':pins,'prototypes':list(publishers)}),flush=True)
