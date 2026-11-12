import hashlib
import json
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
OUT = ROOT / '.cache/anyio416-x86-4e84/dns-diagnostic-v1'
IMAGE = 'sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba'
NAME = 'crypto-anyio416-dns-20261112-01'
OWNER = 'codex-anyio-dns-20261112-01'
CODE = r'''
import json, platform, socket, ssl, threading, time
from pathlib import Path
started = time.monotonic()
def emit(kind, **values):
    print(json.dumps({'kind':kind,'elapsed_seconds':round(time.monotonic()-started,3),**values},sort_keys=True),flush=True)
def resolve(host):
    box = {}
    def worker():
        try:
            box['addresses'] = sorted({item[4][0] for item in socket.getaddrinfo(host,443,type=socket.SOCK_STREAM)})
        except BaseException as e:
            box['error_type'] = type(e).__name__
            box['errno'] = getattr(e,'errno',None)
    thread = threading.Thread(target=worker,daemon=True)
    thread.start(); thread.join(8)
    emit('getaddrinfo',host=host,timed_out=thread.is_alive(),**box)
    return box.get('addresses',[]) if not thread.is_alive() else []
emit('platform',system=platform.system(),machine=platform.machine(),python=platform.python_version())
emit('resolver',lines=[line for line in Path('/etc/resolv.conf').read_text().splitlines() if line.startswith(('nameserver ','options '))])
for host in ('pypi.org','files.pythonhosted.org'):
    addresses = resolve(host)
    ipv4 = next((address for address in addresses if ':' not in address),None)
    if ipv4 is None:
        emit('https_head',host=host,status='NOT_ATTEMPTED_NO_IPV4'); continue
    try:
        with socket.create_connection((ipv4,443),timeout=5) as raw:
            with ssl.create_default_context().wrap_socket(raw,server_hostname=host) as tls:
                tls.settimeout(5)
                tls.sendall(('HEAD / HTTP/1.1\r\nHost: '+host+'\r\nConnection: close\r\n\r\n').encode('ascii'))
                data=tls.recv(4096)
                line=data.split(b'\r\n',1)[0].decode('ascii','replace')
                emit('https_head',host=host,ip=ipv4,status_line=line,tls_version=tls.version(),certificate_verified=True)
    except BaseException as e:
        emit('https_head',host=host,ip=ipv4,error_type=type(e).__name__,errno=getattr(e,'errno',None),verify_code=getattr(e,'verify_code',None))
emit('finished',scope='DNS_AND_TLS_HEAD_ONLY_NO_PACKAGE_RESOLUTION')
'''

def run(*argv, timeout=15):
    return subprocess.run(argv,cwd=ROOT,check=True,capture_output=True,timeout=timeout)

def save(name,value):
    data = value if isinstance(value,bytes) else (json.dumps(value,sort_keys=True,indent=2)+'\n').encode('utf-8')
    with (OUT/name).open('xb') as handle:
        handle.write(data)

OUT.mkdir(exist_ok=False)
image=json.loads(run('docker','image','inspect','--format','{{json .Id}}',IMAGE).stdout)
assert image == IMAGE
save('RELEASE.json',{'utc':datetime.now(timezone.utc).isoformat(),'image':IMAGE,'container_name':NAME,'maximum_running_seconds':50,'dns':'8.8.8.8','dns_basis':'Host active Wi-Fi adapter configured 8.8.8.8 and 8.8.4.4; direct host A queries to both succeeded. Original no-dns container failed pypi.org DNS.','host_default_route':{'interface_index':10,'gateway':'192.168.0.1'},'host_pypi_ipv4':['151.101.0.223','151.101.64.223','151.101.128.223','151.101.192.223'],'code_sha256':hashlib.sha256(CODE.encode()).hexdigest(),'scope':'ONE_CONTAINER_DNS_AND_TLS_HEAD_ONLY','no_package_resolution':True})
save('container_code.py',CODE.encode())
created=run('docker','create','--pull=never','--name',NAME,'--label','crypto.owner='+OWNER,'--read-only','--cap-drop=ALL','--security-opt=no-new-privileges','--memory=128m','--cpus=0.5','--dns=8.8.8.8','--entrypoint','/opt/venv/bin/python',IMAGE,'-I','-B','-u','-c',CODE)
cid=created.stdout.strip().decode('ascii')
assert re.fullmatch('[0-9a-f]{64}',cid)
save('CREATED.json',{'id':cid,'name':NAME,'image':IMAGE})
def inspect():
    raw=json.loads(run('docker','inspect',cid).stdout)[0]
    assert raw['Id']==cid and raw['Name']=='/'+NAME and raw['Image']==IMAGE
    assert raw['Config']['Labels']['crypto.owner']==OWNER
    return {'id':cid,'name':raw['Name'],'image':raw['Image'],'state':raw['State'],'dns':raw['HostConfig']['Dns'],'network_mode':raw['HostConfig']['NetworkMode'],'mounts':raw['Mounts']}
save('CONTAINER_BEFORE.json',inspect())
with (OUT/'stdout.jsonl').open('xb') as stdout, (OUT/'stderr.log').open('xb') as stderr:
    proc=subprocess.Popen(['docker','start','-a',cid],cwd=ROOT,stdout=stdout,stderr=stderr)
    print('DNS_DIAGNOSTIC_RUNNING',cid,flush=True)
    timed_out=False
    try:
        code=proc.wait(timeout=50)
    except subprocess.TimeoutExpired:
        timed_out=True
        before_stop=inspect()
        if before_stop['state']['Running']:
            run('docker','stop','-t','1',cid,timeout=10)
        code=proc.wait(timeout=10)
after=inspect(); save('CONTAINER_AFTER.json',after)
assert after['state']['Running'] is False
save('RESULT.json',{'id':cid,'client_exit':code,'container_exit':after['state']['ExitCode'],'timed_out':timed_out,'scope':'DNS_AND_TLS_HEAD_ONLY_NO_PACKAGE_RESOLUTION'})
run('docker','rm',cid)
save('RETIREMENT.json',{'id':cid,'removed_after_verified_terminal':True,'other_containers_untouched':True})
print('DNS_DIAGNOSTIC_FINISHED',json.dumps({'id':cid,'client_exit':code,'container_exit':after['state']['ExitCode'],'timed_out':timed_out,'retired':True}),flush=True)
