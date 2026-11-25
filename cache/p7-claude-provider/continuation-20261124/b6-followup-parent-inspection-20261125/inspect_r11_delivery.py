import hashlib
import io
import json
from pathlib import Path
import subprocess
import zipfile

root=Path('C:/Users/NSDAA/CRYPTO')
folder=root/'.cache/p7-claude-provider/continuation-20261124/b6-account-v2-health-reader-adoption-r11'
out=folder.parent/'b6-followup-parent-inspection-20261125/R11_DELIVERY_PARENT_INSPECTION.json'
assert not out.exists()
sha=lambda data:hashlib.sha256(data).hexdigest()
raw=(folder/'DELIVERY.json').read_bytes()
assert sha(raw)=='8c6ae9aaa929dd78fb23aeeed837e9325c62330cdcb7ef374c3b5d12b9a03813'
delivery=json.loads(raw)
assert delivery['qualified_head']=='23d09bfdf777745afaf7e385b1282441641af979'
ret=delivery['clean_pushed_return_head']
assert ret=='545a809099f421c4051b9385b1c6bdb32b3a41ab'
assert delivery['shared_file_custody']=='RETURNED EXCLUSIVELY P6'
matches=[p for p in folder.glob('*.zip') if sha(p.read_bytes())=='1263d27a34eed70cd13a4850b5771ba2da953d2232503990e9fa30a0a13f9d19']
assert len(matches)==1
with zipfile.ZipFile(matches[0]) as z:
    names=z.namelist()
    assert len(names)==len(set(names))==25 and z.testzip() is None
    assert z.read('DELIVERY.json')==raw
    for row in delivery['files']:
        data=(folder/row['path']).read_bytes()
        assert len(data)==row['bytes'] and sha(data)==row['sha256']
        assert z.read(row['path'])==data
    for name in ('ROOT_QUALIFICATION_ARCHIVE.zip','LF_PATCH_PROOF.zip','FULL_PREGATE_STATIC.zip'):
        with zipfile.ZipFile(io.BytesIO(z.read(name))) as inner:
            assert inner.testzip() is None
            assert len(inner.namelist())==len(set(inner.namelist()))
paths=subprocess.check_output(['git','diff','--name-only',delivery['qualified_head'],ret],cwd=root,text=True).splitlines()
assert sorted(paths)==['docs/HANDOFF.md','docs/spec/lessons.md','docs/spec/mistakes-ledger.md']
blobs={}
for path,expected in {
    'tests/unit/brain/test_admin_accounts.py':'8c7a65f7b805a5898f0de61213848d92e09610183252270cbafa6f4e15ca8c4f',
    'tests/unit/brain/test_admin.py':'d7215a759f68583d887d41929e856047a6d4ffea64a9d51b2ad48b0c26c11390',
    'tests/unit/brain/test_account_properties.py':'4a4e8d2045f99d9c3329cccb6544f8ce1f89da9cdcdfa4dab546ca26e983c86a',
}.items():
    blobs[path]=sha(subprocess.check_output(['git','show',f'{ret}:{path}'],cwd=root))
    assert blobs[path]==expected
wt=root/'.claude/worktrees/p7-account-properties-01a20b62'
assert subprocess.check_output(['git','rev-parse','HEAD'],cwd=wt,text=True).strip()==ret
assert subprocess.check_output(['git','status','--porcelain'],cwd=wt,text=True)==''
assert subprocess.check_output(['git','rev-parse','@{upstream}'],cwd=wt,text=True).strip()==ret
proof={'format':'p7.r11.delivery-parent-inspection.v1','delivery_sha256':sha(raw),'delivery_zip_sha256':sha(matches[0].read_bytes()),'CRC_unique_byte_verified_members':25,'nested_zip_CRC':True,'qualified_head':delivery['qualified_head'],'clean_pushed_docs_only_return_head':ret,'docs_delta':paths,'committed_source_blobs':blobs,'shared_file_return':'EXCLUSIVELY P6','property_custody':'ROOT P7 ONLY','whole_phase_acceptance':False,'finish_sync':'writer owns terminal sidecar; no inferred sync success'}
out.write_bytes((json.dumps(proof,indent=2)+'\n').encode())
print(json.dumps({'path':str(out),'sha256':sha(out.read_bytes()),'verified':True}))
