"""Read-only local OCI/TAR metadata and digest proof; never extracts/builds/executes."""

from pathlib import Path
import gzip
import hashlib
import json
import tarfile

IMAGE=Path('C:/Users/NSDAA/CRYPTO/.cache/router/trader-test-autostart-0.1.3-arm64.tar')
OUT=Path(__file__).resolve().parent
PARENTS={'usr','usr/local','usr/local/lib','opt','run'}

class DigestReader:
    def __init__(self, source):
        self.source=source
        self.hash=hashlib.sha256()
    def read(self,count=-1):
        chunk=self.source.read(count)
        self.hash.update(chunk)
        return chunk
    def drain(self):
        while self.read(1024*1024):pass
        return self.hash.hexdigest()

before=IMAGE.stat()
with IMAGE.open('rb') as source:
    full_sha=hashlib.file_digest(source,'sha256').hexdigest()
assert full_sha=='bd45de8ef26c94aa18c7ab685bcf4187323a955d4b14b58479bfb1d0937f5f6b'
layers=[]
with tarfile.open(IMAGE,'r:') as outer:
    manifest=json.load(outer.extractfile('manifest.json'))[0]
    config_raw=outer.extractfile(manifest['Config']).read()
    assert hashlib.sha256(config_raw).hexdigest()==manifest['Config'].split('/')[-1]
    config=json.loads(config_raw)
    for index,name in enumerate(manifest['Layers']):
        packed=DigestReader(outer.extractfile(name))
        raw=DigestReader(gzip.GzipFile(fileobj=packed))
        selected=[];whiteouts=[]
        with tarfile.open(fileobj=raw,mode='r|') as layer:
            for member in layer:
                parts=member.name.split('/')
                while parts and parts[0]=='.':parts.pop(0)
                normalized='/'.join(parts).rstrip('/')
                if normalized in PARENTS:
                    selected.append({'name':normalized,'type':member.type.decode(),'uid':member.uid,'gid':member.gid,'mode':oct(member.mode),'size':member.size,'link':member.linkname,'pax_names':sorted(member.pax_headers)})
                if '.wh.' in normalized and (normalized.startswith('usr/') or normalized.startswith('.wh.usr')):
                    whiteouts.append(normalized)
        diff_id=raw.drain()
        packed_sha=packed.drain()
        assert packed_sha==name.split('/')[-1]
        assert 'sha256:'+diff_id==config['rootfs']['diff_ids'][index]
        layers.append({'index':index,'layer':name,'compressed_sha256':packed_sha,'diff_id':diff_id,'parent_headers':selected,'usr_whiteouts':whiteouts})
after=IMAGE.stat()
fields=('st_dev','st_ino','st_size','st_mtime_ns','st_ctime_ns')
assert all(getattr(before,key)==getattr(after,key) for key in fields)
usr=[row for layer in layers for row in layer['parent_headers'] if row['name']=='usr']
assert usr and all((row['uid'],row['gid'],row['mode'],row['type'])==(0,0,'0o755','5') for row in usr)
assert not any(row['usr_whiteouts'] for row in layers)
assert not layers[-1]['parent_headers'] and not layers[-2]['parent_headers']
builders={}
for name in ['scripts/router_test_image.py','scripts/router_autostart_image.py','deploy/router/autostart-services.sh','deploy/router/entrypoint.sh','deploy/router/Dockerfile']:
    raw=Path(name).read_bytes()
    builders[name]=hashlib.sha256(raw).hexdigest()
result={'status':'ACTUAL_LOCAL_ARTIFACT_PARENT_HEADERS_SAFE_NATIVE_USR777_CAUSE_UNPROVED','image':str(IMAGE),'bytes':before.st_size,'sha256':full_sha,'config':manifest['Config'],'runtime_config_id_matches_prior_test3_print':'b261aab6ca8b26b6b69a552c7a52454f614aa08703ac269c78bbf7eb03875edf','repo_tags':manifest['RepoTags'],'layers':layers,'all_compressed_and_diff_id_hashes_verified':True,'usr_explicit_headers':len(usr),'all_usr_headers':'root:root0755','usr_whiteouts':[],'autostart_and_test_last_two_layers_have_usr_headers':False,'builder_source_sha256':builders,'source_contract':'router_autostart_image.overlay_layer adds only entrypoint preserving owner/mode; router_test_image.LAYER_PATHS only etc, etc/shadow, etc/ssh, etc/ssh/sshd_config, scratch; no parent/usr chmod.','actual_native_current_fact':{'path':'/usr','uid':0,'gid':0,'mode':'0777','dev':21,'ino':1705640,'source':'actual-owned-facts.json original _role_parent refusal'},'limits':'Cannot attribute artifact755→native777 to RouterOS import or later runtime mutation without evidence. No guard/mode waiver or speculative builder edit. No remote operation/extraction/build/ARM execution.'}
target=OUT/'image-parent-modes.json'
assert not target.exists()
target.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8',newline='\n')
print(json.dumps({'receipt':str(target),'sha256':hashlib.sha256(target.read_bytes()).hexdigest(),'image_sha256':full_sha,'verified_layers':len(layers),'usr_header_count':len(usr),'all_usr_mode':'0755','native_usr':'0777','upstream_cause':'UNKNOWN'},indent=2))
