from pathlib import Path
import hashlib
import importlib.util
import io
import json
import stat
import subprocess
import sys
import zipfile

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/run-si9-8e96-native'
B = R / '.cache/p6-full-closure/claude-si9-operating-inventory-20261109'
C = R / '.cache/p6-full-closure/sbox-role-installed-cohort-20261106'
head = '8e96edfe40701ad4d4504073d46d5d563a830023'
archive = C / 'archive-8e96-route-a-v1'
out = C / 'packet-8e96-route-a-v1'
def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()
def git(*args: str) -> bytes:
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=W)
review_bytes = (B / 'RECON_SI9_8E96_COFACTOR_REVIEW.json').read_bytes()
assert sha(review_bytes) == 'f044600a58f775c42f06481336916c85886ae6c4c4534a5d8ec506b495fb96e7'
review = json.loads(review_bytes)
assert review['disposition'] == 'CLOSED0_SOURCE_ONLY' and review['head'] == head and not review['findings']
assert not W.exists() and not archive.exists() and not out.exists()
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'worktree', 'add', '--detach', str(W), head], cwd=R, check=True, stdout=subprocess.DEVNULL)
assert git('rev-parse', 'HEAD').decode().strip() == head and not git('status', '--porcelain')
raw = git('archive', '--format=zip', head)
with zipfile.ZipFile(io.BytesIO(raw)) as source_zip:
    assert source_zip.comment.decode('ascii') == head
    contents: dict[str, bytes] = {}
    for info in source_zip.infolist():
        if info.is_dir():
            continue
        path = Path(info.filename)
        assert not path.is_absolute() and '..' not in path.parts
        assert not stat.S_ISLNK(info.external_attr >> 16) and info.filename not in contents
        contents[info.filename] = source_zip.read(info)
assert all((W/name).read_bytes() == data for name, data in contents.items())
manifest = {'head': head, 'files': {name: sha(data) for name, data in contents.items()}, 'archive_sha256': sha(raw)}
manifest_raw = json.dumps(manifest, indent=2).encode('utf-8')
archive.mkdir()
(archive/'source.zip').write_bytes(raw)
(archive/'manifest.json').write_bytes(manifest_raw)
for name, data in contents.items():
    path = archive/'source'/name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
producer = C/'cohort_arm_artifacts_v2.py'
producer_raw = producer.read_bytes()
assert sha(producer_raw) == '48405605057305266a179fde3c2a5554ee9fa85a1f99729a0972d2ea4972313a'
producer_review = json.loads((C/'INDEPENDENT_ARM_ARTIFACT_PRODUCER_REVIEW_UID.json').read_text(encoding='utf-8'))
assert producer_review['status'] == 'CLOSED' and producer_review['producer_sha256'] == sha(producer_raw)
assert not producer_review['blocking_findings']
namespace = {'__name__': '_reviewed_8e96_artifact_producer', '__file__': str(producer)}
exec(compile(producer_raw, str(producer), 'exec'), namespace)
packet = namespace['prepare'](archive, out, archive_format='git-source-v1', expected_head=head,
                              expected_zip_sha256=sha(raw), expected_inventory_sha256=sha(manifest_raw))
assert packet['source_head'] == head and len(packet['files']) == 7
spec = importlib.util.spec_from_file_location('_root_8e96_distribution_gate', W/'scripts/linux_gate.py')
assert spec and spec.loader
gate = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = gate
spec.loader.exec_module(gate)
gate._role_verify_distributions(contents, {name: (out/name).read_bytes() for name in packet['files']})
assert all((W/name).read_bytes() == data for name, data in contents.items())
assert git('rev-parse', 'HEAD').decode().strip() == head and not git('status', '--porcelain')
proof = {'grade': 'CURRENT_SOURCE_BOUND_SEVEN_ARTIFACTS_PREPARED_NATIVE_UNRUN', 'head': head,
         'worktree': str(W), 'source_files': len(contents), 'archive': str(archive), 'packet': str(out),
         'source_zip_sha256': sha(raw), 'inventory_sha256': sha(manifest_raw),
         'producer_sha256': sha(producer_raw), 'packet_sha256': sha((out/'ARTIFACT_PACKET.json').read_bytes()),
         'original_current_distribution_verifier': True, 'physical_source_held': True,
         'retained_ARM4_no_download_rebuild_retest': True, 'canonical_packet_replaced': False,
         'next': 'Independent actual packet/caller qualification then publish exact7 preserving09ef before native installed retry; no RouteB/initialization/phase acceptance.'}
(B/'ROOT_8E96_FRESH_PACKET_PREPARATION.json').write_text(json.dumps(proof, indent=2)+'\n', encoding='utf-8')
print(json.dumps(proof))
