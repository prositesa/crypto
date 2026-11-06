from pathlib import Path
import ast, hashlib, json, subprocess, zipfile
R=Path('C:/Users/NSDAA/CRYPTO')
C=R/'.cache/p6-full-closure/sbox-role-installed-cohort-20261106'
V=C/'native-driver-v3'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(V/'SOURCE_READY.json')=='dbe6daf3f2d53c98abe9892ffc29beb6d0b45811cee60e8794017e316f6cd167'
ready=json.loads((V/'SOURCE_READY.json').read_text(encoding='utf-8'))
for n,h in ready['files'].items(): assert sha(V/n)==h
O=R/'.cache/continuation-20261024/linux-archives/P6-SBOX-ROLE-ARCH-FAILED24-20261106'
N=Path(ready['source_archive']).parent
a=json.loads((O/'manifest.json').read_text(encoding='utf-8'))
b=json.loads((N/'manifest.json').read_text(encoding='utf-8'))
assert sha(N/'manifest.json')==ready['source_manifest_sha256']
assert sha(N/'source.zip')==b['archive_sha256']==ready['source_zip_sha256']
assert set(a['files'])==set(b['files']) and len(b['files'])==2354
changed={n for n in a['files'] if a['files'][n]!=b['files'][n]}
assert changed=={'docs/HANDOFF.md','tests/unit/deploy/test_safebox_role.py'}
assert set(subprocess.check_output(['git','diff','--name-only',a['head'],b['head']],cwd=R,encoding='utf-8').splitlines())==changed
rows=subprocess.check_output(['git','ls-tree','-rz',b['head']],cwd=R).split(b'\0')
blobs={x.split(b'\t')[1].decode('utf-8'):x.split(b'\t')[0].split()[2].decode('ascii') for x in rows if x}
with zipfile.ZipFile(N/'source.zip') as z:
    assert z.comment.decode('ascii')==b['head'] and {i.filename for i in z.infolist() if not i.is_dir()}==set(b['files'])==set(blobs)
    for n,h in b['files'].items():
        d=z.read(n)
        assert hashlib.sha1(b'blob '+str(len(d)).encode()+b'\0'+d).hexdigest()==blobs[n]
        assert hashlib.sha256(d).hexdigest()==h==sha(N/'source'/n)
OP=C/'packet-9d6-actual-v1'
NP=C/'packet-34f648-reused-v1'
assert sha(OP/'ARTIFACT_PACKET.json')==ready['original_packet_sha256']
assert sha(NP/'ARTIFACT_PACKET.json')==ready['new_packet_sha256']
p=json.loads((OP/'ARTIFACT_PACKET.json').read_text(encoding='utf-8'))
q=json.loads((NP/'ARTIFACT_PACKET.json').read_text(encoding='utf-8'))
assert q['head']==b['head'] and q['source_zip_sha256']==b['archive_sha256'] and q['source_inventory_sha256']==sha(N/'manifest.json')
assert q['original_source_head']==a['head'] and q['reused_original_packet_sha256']==sha(OP/'ARTIFACT_PACKET.json')
assert p['files']==q['files'] and len(q['files'])==7
inputs={n for n in a['files'] if n.startswith('src/trader_safebox/')}|{'scripts/deploy/build_sbox_bootstrap.py','deploy/router/release_manifest.py','deps/locks/safebox.lock'}
assert len(inputs)==156 and set(q['byte_input_equality'])==inputs
for n in inputs: assert a['files'][n]==b['files'][n]==q['byte_input_equality'][n]
for n,row in q['files'].items():
    assert sha(NP/n)==sha(OP/n)==row['sha256']
    assert (NP/n).stat().st_size==(OP/n).stat().st_size==row['size']
mapping={b['head']:a['head'],b['archive_sha256']:a['archive_sha256'],sha(N/'manifest.json'):sha(O/'manifest.json'),ready['new_packet_sha256']:ready['original_packet_sha256'],ready['files']['installed_role_inner.py']:sha(C/'native-driver-v2/installed_role_inner.py'),ready['whole_fixture_sha256']:'a18a2a2d2428611d5b5499cc948c6c42642b162d353cfaec621df714b54a68df','P6-SBOX-INSTALLED-34F648-X86-COMPONENT-V3':'P6-SBOX-INSTALLED-9D6-X86-COMPONENT-V2'}
for x,y in [('native-driver-v3','native-driver-v2'),('packet-34f648-reused-v1','packet-9d6-actual-v1')]:
    mapping['.cache/p6-full-closure/sbox-role-installed-cohort-20261106/'+x]='.cache/p6-full-closure/sbox-role-installed-cohort-20261106/'+y
mapping['.cache/continuation-20261024/linux-archives/P6-SBOX-ROLE-FIXTURE-34F648-20261106']='.cache/continuation-20261024/linux-archives/P6-SBOX-ROLE-ARCH-FAILED24-20261106'
class Inverse(ast.NodeTransformer):
    def visit_Constant(self,n):
        if isinstance(n.value,str) and n.value in mapping: n.value=mapping[n.value]
        return n
for n in ['run_installed_role_checked.py','installed_role_inner.py']:
    assert ast.dump(ast.parse((C/'native-driver-v2'/n).read_text(encoding='utf-8')))==ast.dump(Inverse().visit(ast.parse((V/n).read_text(encoding='utf-8')))),n
review={'status':'CLOSED_ZERO_SOURCE_FINDINGS_V3_DELTA_ONLY_NATIVE_UNRUN','reviewer':'Root01a187fc nonauthor','ready_sha256':sha(V/'SOURCE_READY.json'),'source_head':b['head'],'files':2354,'source_zip_sha256':b['archive_sha256'],'packet_sha256':sha(NP/'ARTIFACT_PACKET.json'),'all2354_zip_git_physical_bytes_verified':True,'changed_scope':sorted(changed),'all156_input_bytes_equal':True,'all7_artifact_bytes_equal':True,'both_whole_driver_inner_inverse_ast_exact':True,'review':'Binding script read; independently recomputed source/package/archive/artifact provenance, explicit originalproducer plus current sourcebinding. No rebuild/download/retest/Target override/oldacceptance transfer. Actual18Rootoracles/strictoriginalRUN5/180s/MAX6/source-image-CIDcleanup unchanged; FDmetadata is not authority.','next':'Root FIRSTcurrentfailedmanual installed X86 component only. No ARM/factory/IMAGE/init/slot/release/phase acceptance.'}
out=V/'INDEPENDENT_DELTA_REVIEW_ROOT.json'
assert not out.exists()
out.write_text(json.dumps(review,indent=2)+'\n',encoding='utf-8')
print(sha(out))
