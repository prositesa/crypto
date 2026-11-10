from pathlib import Path
import hashlib
import json

root = Path('C:/Users/NSDAA/CRYPTO')
base = root / '.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b/current-coherent-6a24/postserve-repair/r2/image-data-rebind'
draft = base / 'root-kit-u0safe-1d1d08a8'
out = base / 'stage1-actual-u0-prepared-9d92eeda'
assert not out.exists()
sha = lambda raw: hashlib.sha256(raw).hexdigest()
raw = (draft / '01-setup.rsc').read_bytes()
stage_raw = (draft / 'KIT-STAGE1.json').read_bytes()
assert sha(stage_raw) == '2096853f62c39d7e48ba29b174cc653d498fbdea16d9a9c89cae7d78df96c198'
stage = json.loads(stage_raw)
assert set(stage['files']) == {'01-setup.rsc'} and stage['files']['01-setup.rsc'] == sha(raw)
assert {row['name'] for row in stage['verify']} == {'V_HC_PROPS', 'DIR_TYPE'}
bindings = {
    '<<VERIFY:DIR_TYPE>>': '"directory"',
    '<<VERIFY:V_HC_PROPS>>': 'healthcheck-cmd="/mnt/si9b-tool/hc.sh" healthcheck-interval=10s healthcheck-timeout=5s healthcheck-retries=3 healthcheck-start-period=0s stop-on-unhealthy=no'
}
text = raw.decode('utf-8')
for token,value in bindings.items():
    assert text.count(token) == 1
    text = text.replace(token,value,1)
assert '<<VERIFY:' not in text
inverse = text
for token,value in reversed(list(bindings.items())):
    assert inverse.count(value) == 1
    inverse = inverse.replace(value,token,1)
assert inverse.encode('utf-8') == raw
assert text.count('{') == text.count('}')
stage['files'] = {'01-setup.rsc': sha(text.encode('utf-8'))}
stage['verify'] = []
new_stage = (json.dumps(stage,sort_keys=True,separators=(',',':'),ensure_ascii=True)+'\n').encode('ascii')
record = {
    'status': 'FULLY_SUBSTITUTED_STAGE1_PREPARATION_ONLY_NO_ROOT_ACK_OR_TRANSPORT',
    'source': '1d1d08a8f9aa0c4bda2a0d2bba749451450e63ea',
    'image_source': 'c4cfe1240b2c5b312c74fb33971c76d1290e5776',
    'old_manifest_sha256': sha(stage_raw),
    'new_manifest_sha256': sha(new_stage),
    'original01_sha256': sha(raw),
    'rendered01_sha256': sha(text.encode('utf-8')),
    'bindings': bindings,
    'actual_user_U0_projection_sha256': '0478c8c80287932e32dc9e1f93f943d81534452893187f91c3bd69d65eebba23',
    'binding_provenance': {'DIR_TYPE': 'Actual user /file detail type=directory', 'V_HC_PROPS': 'Actual RouterOS7.25 container/add syntax exposes all six literal properties; values are original reviewed probe design, not observed healthy status'},
    'inverse': 'Whole01 exact after inverse TWO literal substitutions; no algorithms/guards/timers/census/cleanup change',
    'not_inferred': ['No STOPPED state value', 'No health success', 'No U1 role IDs/modes', 'No Root staged ACK or actual ACK size', 'No file transfer/prepare/RouterOS role effects'],
    'still_HOLD': ['Actual approved log preservation/resize/rules verification pending', 'Root full precondition disposition and exclusive window', 'Governed native transfer/prepare and O0', 'Actual U1 IDs/STOPPED/modes', 'Final render binding, PRE_U2 acceptance and role/lifecycle results']
}
out.mkdir()
(out/'01-setup.rsc').write_text(text,encoding='utf-8',newline='\n')
(out/'KIT-STAGE1.json').write_bytes(new_stage)
(out/'PREPARATION.json').write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'stage1_sha256':sha(new_stage),'setup_sha256':record['rendered01_sha256'],'proof_sha256':sha((out/'PREPARATION.json').read_bytes())}))
