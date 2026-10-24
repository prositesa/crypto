from pathlib import Path
import copy
import hashlib
import json
import subprocess
import sys
import difflib
root=Path('C:/Users/NSDAA/CRYPTO')
base=root/'.cache/continuation-20261024/h4-execution'
sha=lambda b:hashlib.sha256(b).hexdigest()
old=base/'harness-v2'
new=base/'harness-v2-scratch-only'
assert not new.exists()
new.mkdir()
for name in ['common.py','host.py','inner.py','fresh_pytest.py']:
    raw=(old/name).read_bytes()
    if name=='inner.py':
        anchor=b'        # Preserve gate recorder/verbosity/leg semantics; isolate basetemp per fresh child.\n'
        assert raw.count(anchor)==1
        raw=raw.replace(anchor,b'        inside(Path("/scratch"), label).mkdir(parents=True, exist_ok=False)\n'+anchor)
    compile(raw,name,'exec',dont_inherit=True)
    (new/name).write_bytes(raw)
delta=''.join(difflib.unified_diff((old/'inner.py').read_text().splitlines(True),(new/'inner.py').read_text().splitlines(True),fromfile='v2/inner.py',tofile='scratch-only/inner.py'))
assert delta.count('+        inside(Path("/scratch"), label).mkdir(parents=True, exist_ok=False)')==1
pack=json.loads((base/'bundles/R0-R8-169-CEF/catalogue.json').read_bytes())
row=copy.deepcopy(next(r for r in pack['mutations'] if r['id']=='R0.M7'))
row.update(id='H4-VALIDATION-SCRATCH-PARENT',description='Harmless metadata comment probes tmp_path scratch parent creation only',
    disposition='Harness validation only: original failed38-node baseline plus harmless comment must remain green, source restored, zero H4 credit.',
    requirement='Cache driver must create a per-child basetemp parent before pytest tmp_path setup; no product change')
row['origin']={'task':'harness-validation','id':'scratch-parent','catalogue':str(old/'inner.py'),'sha256':sha((old/'inner.py').read_bytes()),'row_index':0}
row['application']={'kind':'scoped_replace','expected_matches':1,'scope':None,'old':'[build-system]\n','new':'# harmless H4 scratch-parent validation\n[build-system]\n'}
row['expected_assertion']={'any_message_contains':[]}
row['recheck_restored']=True
pack.update(pack_id='SCRATCH-PARENT-VALIDATION',mutations=[row],fresh_credit=0)
out=base/'packs/scratch-parent-validation'
out.mkdir()
(out/'catalogue.json').write_text(json.dumps(pack,indent=2)+'\n',encoding='utf-8')
reference=json.loads((base/'bundles/R0-R8-169-CEF/bundle.json').read_bytes())
archive=root/'.cache/continuation-20261024/linux-archives/P4-H4-041-BOUNDARY'
bundle=base/'bundles/SCRATCH-PARENT-VALIDATION'
subprocess.run([sys.executable,'-I',str(new/'host.py'),'prepare','--source',str(archive/'source'),'--manifest',str(archive/'manifest.json'),'--archive',str(archive/'source.zip'),'--catalogue',str(out/'catalogue.json'),'--bundle-dir',str(bundle),'--image-id',reference['image_id'],'--purpose','harness-validation'],check=True)
raw=(bundle/'bundle.json').read_bytes()
review={'release':'BOUNDED_H4_PACK','bundle_sha256':sha(raw),'source_head':reference['source_head'],'ready_rows':1,'purpose':'harness-validation',
    'root_source_review':'Exact one-line scratch parent creation inside private /scratch. Path resolved with existing canonical containment helper; exist_ok=False rejects stale child scratch. All host/resource/classifier/origins/collection/private/source restore policies unchanged. Harmless pyproject comment must survive all38 originally selected contract tests, followed by restored-source recheck. Zero H4 credit.',
    'driver_delta':delta,'unchanged_files':{name:sha((new/name).read_bytes()) for name in ['common.py','host.py','fresh_pytest.py']},'H4_full_acceptance':False,'phase_acceptance':False}
(bundle/'root-frozen-review.json').write_text(json.dumps(review,indent=2)+'\n',encoding='utf-8')
(new/'root-scratch-review.json').write_text(json.dumps(review,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'bundle_sha256':sha(raw),'delta':delta,'ready':1,'H4credit':0}),flush=True)
