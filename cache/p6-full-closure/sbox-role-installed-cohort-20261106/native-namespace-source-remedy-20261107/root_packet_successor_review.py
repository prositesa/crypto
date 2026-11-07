import ast
import hashlib
import io
import json
from pathlib import Path
import subprocess
import zipfile

ROOT = Path('C:/Users/NSDAA/CRYPTO')
Q = Path(__file__).resolve().parent
head = '859dd2cfff3fb5925b99cfb1a58686af33fd8a19'
before = '95832f053c9447cc15f29ab4bd228b69bc28102f'
old_literal = 'p6-full-closure/sbox-role-installed-cohort-20261106/packet-arm-current-v2'
new_literal = 'p6-full-closure/sbox-role-installed-cohort-20261106/packet-arm-namespace-current-v1'
def read(ref, path):
    return subprocess.check_output(['git', 'show', ref+':'+path], cwd=ROOT)
class Inverse(ast.NodeTransformer):
    count = 0
    def visit_Constant(self, node):
        if node.value == new_literal:
            self.count += 1
            return ast.Constant(value=old_literal)
        return node
proof = {}
for path in ('scripts/linux_gate.py', 'tests/unit/scaffold/test_linux_gate_router.py'):
    inverse = Inverse()
    new = read(head, path)
    tree = inverse.visit(ast.parse(new.decode('utf-8')))
    assert inverse.count == 1
    assert ast.dump(tree, include_attributes=False) == ast.dump(ast.parse(read(before, path).decode('utf-8')), include_attributes=False)
    proof[path] = {'sha256': hashlib.sha256(new).hexdigest(), 'whole_AST_exact_after_one_literal_inverse': True}
frozen = Q/'original-runner-frozen-859dd'
packet = ROOT/'.cache'/new_literal/'ARTIFACT_PACKET.json'
body = json.loads(packet.read_text(encoding='utf-8'))
assert set(body) == {'format','files','inputs','source_files','source_head','source_inventory_sha256','source_zip_sha256','target'}
assert body['source_head'] == head and body['source_files'] == 2409
assert body['target'] == {'python': 'cp314', 'platform': 'manylinux_2_41_aarch64'}
assert body['source_zip_sha256'] == hashlib.sha256((frozen/'frozen.zip').read_bytes()).hexdigest()
actual_archive = subprocess.check_output(['git', 'archive', '--format=zip', head], cwd=ROOT)
assert body['source_zip_sha256'] == hashlib.sha256(actual_archive).hexdigest()
with zipfile.ZipFile(io.BytesIO(actual_archive)) as archive:
    by_name = {i.filename: i for i in archive.infolist() if not i.is_dir()}
    original = {i.filename: archive.read(i) for i in archive.infolist() if not i.is_dir()}
    inventory = {'head': head, 'files': {name: hashlib.sha256(data).hexdigest() for name, data in original.items()}, 'archive_sha256': hashlib.sha256(actual_archive).hexdigest()}
    assert body['source_inventory_sha256'] == hashlib.sha256(json.dumps(inventory, indent=2).encode('utf-8')).hexdigest(), 'Exact unchanged producer inventory algorithm'
    for path, digest in body['inputs'].items():
        assert hashlib.sha256(read(head, path)).hexdigest() == digest, path
        assert hashlib.sha256(archive.read('source/'+path) if 'source/'+path in by_name else archive.read(path)).hexdigest() == digest, path
assert len(body['inputs']) == 164 and len(body['files']) == 7
for name, meta in body['files'].items():
    data = (packet.parent/name).read_bytes()
    assert len(data) == meta['size'] and hashlib.sha256(data).hexdigest() == meta['sha256'], name
result = {'status':'FIXED_PACKET_DIRECTORY_SUCCESSOR_REVIEW_CLOSED_ZERO_FINDINGS',
    'head':head, 'source_review':'ROOT_INTEGRATED_SOURCE_REVIEW_95832.json', 'proof':proof,
    'actual_inputs_verified_against_Git_and_frozen_zip':164, 'actual_artifact_bytes_verified':7,
    'packet_sha256':hashlib.sha256(packet.read_bytes()).hexdigest(),
    'closed_packet_fields_target_and_source_binding_match':True,
    'native_role_released':False, 'old_retirement_accepted':False, 'phase_accepted':False,
    'next':'Current affected2 and actual ARM qualification, then exact original installed-purpose driver review before one run.'}
out=Q/'ROOT_PACKET_SUCCESSOR_REVIEW_859DD_V2.json'
out.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'status':result['status'],'sha256':hashlib.sha256(out.read_bytes()).hexdigest()}))
