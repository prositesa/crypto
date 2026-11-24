"""Compare software-path metadata in the verified image and running product; no credential reads."""
import gzip
import json
from pathlib import Path
import shlex
import subprocess
import tarfile

canonical=Path('C:/Users/NSDAA/CRYPTO')
evidence=canonical/'.cache/integration/autostart-recorder-20261123'
programs=['agy','claude','codex','copilot','grok','kimi','node','npm','npx']
keys={f'usr/local/bin/{name}' for name in programs}
image=canonical/'.cache/router/trader-vps-0.1.2-autostart.1-arm64.tar'
metadata={}
with tarfile.open(image,'r:') as archive:
    index=json.load(archive.extractfile('index.json'))
    manifest_digest=index['manifests'][0]['digest']
    manifest=json.load(archive.extractfile('blobs/sha256/'+manifest_digest.split(':')[1]))
    for layer in manifest['layers']:
        blob=archive.extractfile('blobs/sha256/'+layer['digest'].split(':')[1])
        with gzip.GzipFile(fileobj=blob) as raw,tarfile.open(fileobj=raw,mode='r|') as files:
            for member in files:
                name=member.name.removeprefix('./').rstrip('/')
                if name in keys:
                    metadata[name]={'type':'symlink' if member.issym() else 'regular' if member.isreg() else str(member.type),
                        'size':member.size,'link':member.linkname,'mode':oct(member.mode)}
source='''import json,os
from pathlib import Path
names=['agy','claude','codex','copilot','grok','kimi','node','npm','npx']
result={}
for name in names:
    path=Path('/usr/local/bin')/name
    if path.exists() or path.is_symlink():
        st=path.lstat()
        result[name]={'type':'symlink' if path.is_symlink() else 'regular' if path.is_file() else 'other',
            'size':st.st_size,'link':os.readlink(path) if path.is_symlink() else '',
            'uid':st.st_uid,'gid':st.st_gid,'mode':oct(st.st_mode&0o777)}
print(json.dumps(result))
'''
result=subprocess.run(['C:/Windows/System32/OpenSSH/ssh.exe','-T','-o','BatchMode=yes','-o','ConnectTimeout=10',
    'trader@172.31.0.2','python3 -I -c '+shlex.quote(source)],check=True,capture_output=True,text=True,encoding='utf-8',timeout=30)
running=json.loads(result.stdout)
proof={'grade':'READ_ONLY_SOFTWARE_METADATA_NO_CREDENTIAL_READS','image_manifest':manifest_digest,
    'image_software_metadata':metadata,'running_software_metadata':running,
    'running_tools_absent_from_image':[name for name in running if 'usr/local/bin/'+name not in metadata],
    'rootfs_preservation_status':'MEASUREMENT_ONLY; no production change'}
with (evidence/'production-software-metadata-20261124.json').open('x',encoding='utf-8') as saved:
    json.dump(proof,saved,indent=2)
print(json.dumps(proof))
