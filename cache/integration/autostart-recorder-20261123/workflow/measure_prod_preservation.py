"""Read only named executable metadata and mount points, never credentials."""
import gzip
import hashlib
import json
from pathlib import Path
import shlex
import subprocess
import tarfile

canonical = Path('C:/Users/NSDAA/CRYPTO')
area = canonical / '.cache/integration/autostart-recorder-20261123'
program = '''import hashlib,json,os,shutil
from pathlib import Path
names=['agy','claude','codex','copilot','grok','kimi','node','npm','npx','python3','ssh','curl','flock','gzip','setpriv']
tools={}
for name in names:
    found=shutil.which(name)
    if found:
        p=Path(found); target=p.resolve(strict=True); st=target.stat()
        tools[name]={'path':str(p),'resolved':str(target),'size':st.st_size,'mode':oct(st.st_mode&0o777),'uid':st.st_uid,'gid':st.st_gid,'sha256':hashlib.sha256(target.read_bytes()).hexdigest()}
mounts=[]
for line in Path('/proc/self/mountinfo').read_text().splitlines():
    fields=line.split()
    if fields[4] in ['/','/home/trader','/data','/etc/ssh/keys']:
        mounts.append({'root':fields[3],'mount':fields[4],'type':fields[fields.index('-')+1]})
print(json.dumps({'tools':tools,'mounts':mounts}))
'''
remote = subprocess.run(['C:/Windows/System32/OpenSSH/ssh.exe','-T','-o','BatchMode=yes','-o','ConnectTimeout=10',
    'trader@172.31.0.2','python3 -I -c '+shlex.quote(program)],check=True,capture_output=True,text=True,encoding='utf-8',timeout=60)
running = json.loads(remote.stdout)
wanted = {entry['resolved'].lstrip('/') for entry in running['tools'].values()}
image_files = {}
with tarfile.open(canonical / '.cache/router/trader-vps-0.1.2-autostart.1-arm64.tar','r:') as outer:
    index = json.load(outer.extractfile('index.json'))
    manifest = json.load(outer.extractfile('blobs/sha256/'+index['manifests'][0]['digest'].split(':')[1]))
    for layer in manifest['layers']:
        with gzip.GzipFile(fileobj=outer.extractfile('blobs/sha256/'+layer['digest'].split(':')[1])) as raw, tarfile.open(fileobj=raw,mode='r|') as contents:
            for member in contents:
                name = member.name.removeprefix('./').lstrip('/')
                if name in wanted and member.isreg():
                    image_files[name] = {'sha256':hashlib.sha256(contents.extractfile(member).read()).hexdigest(),'size':member.size}
comparison={}
for name, entry in running['tools'].items():
    item=image_files.get(entry['resolved'].lstrip('/'))
    comparison[name] = 'PRESERVED_MOUNT' if entry['resolved'].startswith(('/home/trader/','/data/')) else 'IDENTICAL_IN_IMAGE' if item and item['sha256']==entry['sha256'] else 'ROOT_DIFFERENCE_REQUIRES_PRESERVATION'
proof={'grade':'READ_ONLY_NAMED_EXECUTABLE_AND_MOUNT_MEASUREMENT','running':running,'image_files':image_files,'comparison':comparison,'production_changed':False}
with (area/'production-preservation-paths-20261124.json').open('x',encoding='utf-8') as saved:
    json.dump(proof,saved,indent=2)
print(json.dumps(proof,indent=2))
