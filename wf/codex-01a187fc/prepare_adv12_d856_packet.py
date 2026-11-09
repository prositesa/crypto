from pathlib import Path
import hashlib
import importlib.util
import io
import json
import stat
import subprocess
import sys
import zipfile

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/c85-si9-d856'
B=R/'.cache/p6-full-closure/claude-si9-operating-inventory-20261109'
C=R/'.cache/p6-full-closure/sbox-role-installed-cohort-20261106'
head='d85690a4d2616d9f32f6f43169dc632eb55cfcda'
def sha(data):return hashlib.sha256(data).hexdigest()
def git(*a):return subprocess.check_output(['git',*a],cwd=W)
assert git('rev-parse','HEAD').decode().strip()==head and not git('status','--porcelain')
spec=importlib.util.spec_from_file_location('_root_adv12_packet_gate',W/'scripts/linux_gate.py')
assert spec and spec.loader
gate=importlib.util.module_from_spec(spec);sys.modules[spec.name]=gate;spec.loader.exec_module(gate)
pack=R/'.cache/linux-gate/ROOT-SI9-ADV12-D856-ARM-A/run-0001/courier/router-pack.tar.gz'
source,_rows=gate._role_pack_inputs(pack)
try:
    gate._role_fresh_artifacts(source,R/'.cache')
except gate.InfraError as exc:
    assert str(exc)=='installed-role current producer source binding refused',str(exc)
    (B/'ROOT_D856_COURIER_INFRA_CAUSE.json').write_text(json.dumps({
        'grade':'ACTUAL_HOST_COURIER_CURRENT_SOURCE_BINDING_REFUSAL_NATIVE_UNRUN',
        'source':head,'error':str(exc),'receipt':'ROOT-SI9-ADV12-D856-ARM-A',
        'protected_native_creation_or_oracle_executed':False,
        'next':'existing reviewed original captured builder produces source-bound7file packet before any native retry'
    },indent=2)+'\n',encoding='utf-8')
else:raise AssertionError('previous refusal no longer reproducible')

archive=C/'archive-d856-route-a-v1';out=C/'packet-d856-route-a-v1'
assert not archive.exists() and not out.exists()
raw=git('archive','--format=zip',head)
with zipfile.ZipFile(io.BytesIO(raw)) as z:
    assert z.comment.decode('ascii')==head
    contents={}
    for info in z.infolist():
        if info.is_dir():continue
        p=Path(info.filename)
        assert not p.is_absolute() and '..' not in p.parts and not stat.S_ISLNK(info.external_attr>>16)
        assert info.filename not in contents
        contents[info.filename]=z.read(info)
assert all((W/n).read_bytes()==d for n,d in contents.items())
manifest={'head':head,'files':{n:sha(d) for n,d in contents.items()},'archive_sha256':sha(raw)}
# Exact insertion order matches the official role source inventory.
assert list(manifest)==['head','files','archive_sha256']
manifest_raw=json.dumps(manifest,indent=2).encode('utf-8')
archive.mkdir();(archive/'source.zip').write_bytes(raw);(archive/'manifest.json').write_bytes(manifest_raw)
for n,d in contents.items():
    p=archive/'source'/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(d)
producer=C/'cohort_arm_artifacts_v2.py';producer_raw=producer.read_bytes()
assert sha(producer_raw)=='48405605057305266a179fde3c2a5554ee9fa85a1f99729a0972d2ea4972313a'
review=json.loads((C/'INDEPENDENT_ARM_ARTIFACT_PRODUCER_REVIEW_UID.json').read_text(encoding='utf-8'))
assert review['status']=='CLOSED' and review['producer_sha256']==sha(producer_raw) and not review['blocking_findings']
ns={'__name__':'_reviewed_adv12_artifact_producer','__file__':str(producer)}
exec(compile(producer_raw,str(producer),'exec'),ns)
packet=ns['prepare'](archive,out,archive_format='git-source-v1',expected_head=head,
    expected_zip_sha256=sha(raw),expected_inventory_sha256=sha(manifest_raw))
assert packet['source_head']==head and len(packet['files'])==7
gate._role_verify_distributions(source,{n:(out/n).read_bytes() for n in packet['files']})
assert all((W/n).read_bytes()==d for n,d in contents.items())
assert git('rev-parse','HEAD').decode().strip()==head and not git('status','--porcelain')
proof={'grade':'FRESH_SOURCE_BOUND_ARTIFACTS_ONLY_NATIVE_UNRUN','head':head,'files':len(contents),
    'source_zip_sha256':sha(raw),'manifest_sha256':sha(manifest_raw),'producer_sha256':sha(producer_raw),
    'packet':str(out),'packet_sha256':sha((out/'ARTIFACT_PACKET.json').read_bytes()),
    'all7_actual_role_distribution_validation':True,'source_before_after_held':True,
    'ARM4_download_rebuild_or_retest':False,'canonical_packet_replaced':False,
    'next':'review closed caller and publish7file packet preserving original; actual governed native run remains UNRUN'}
(B/'ROOT_D856_FRESH_PACKET_PREPARATION.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
print(json.dumps(proof))
