import hashlib
import ipaddress
import json
import re
import subprocess
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
OUT = ROOT / '.cache/anyio416-x86-4e84/hostmap-diagnostic-v2'
IMAGE = 'sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba'
NAME = 'crypto-anyio416-hostmap-20261112-01'
OWNER = 'codex-anyio-hostmap-20261112-01'
CODE = r'''
import json, platform, socket, ssl, threading, time
from pathlib import Path
started = time.monotonic()
def emit(kind, **values):
    print(json.dumps({'kind':kind,'elapsed_seconds':round(time.monotonic()-started,3),**values},sort_keys=True),flush=True)
def resolve(host, family):
    box = {}
    def worker():
        try:
            box['addresses'] = sorted({item[4][0] for item in socket.getaddrinfo(host,443,family=family,type=socket.SOCK_STREAM)})
        except BaseException as e:
            box['error_type'] = type(e).__name__
            box['errno'] = getattr(e,'errno',None)
    thread=threading.Thread(target=worker,daemon=True)
    thread.start(); thread.join(8)
    emit('getaddrinfo',host=host,family=family.name,timed_out=thread.is_alive(),**box)
    return box.get('addresses',[]) if not thread.is_alive() else []
emit('platform',system=platform.system(),machine=platform.machine(),python=platform.python_version())
emit('resolver',lines=[line for line in Path('/etc/resolv.conf').read_text().splitlines() if line.startswith(('nameserver ','options '))])
emit('owned_host_mapping',lines=[line for line in Path('/etc/hosts').read_text().splitlines() if 'pypi.org' in line.split()])
for host,path in (('pypi.org','/simple/anyio/'),('files.pythonhosted.org','/')):
    a=resolve(host,socket.AddressFamily.AF_INET)
    both=resolve(host,socket.AddressFamily.AF_UNSPEC)
    ipv4=next((address for address in a if ':' not in address),None)
    if ipv4 is None:
        emit('https_head',host=host,path=path,status='NOT_ATTEMPTED_NO_IPV4');continue
    try:
        with socket.create_connection((ipv4,443),timeout=5) as raw:
            with ssl.create_default_context().wrap_socket(raw,server_hostname=host) as tls:
                tls.settimeout(5)
                tls.sendall(('HEAD '+path+' HTTP/1.1\r\nHost: '+host+'\r\nConnection: close\r\n\r\n').encode('ascii'))
                data=tls.recv(4096)
                line=data.split(b'\r\n',1)[0].decode('ascii','replace')
                emit('https_head',host=host,path=path,ip=ipv4,status_line=line,tls_version=tls.version(),certificate_verified=True,server_hostname=host)
    except BaseException as e:
        emit('https_head',host=host,path=path,ip=ipv4,error_type=type(e).__name__,errno=getattr(e,'errno',None),verify_code=getattr(e,'verify_code',None))
emit('finished',scope='EPHEMERAL_MAPPING_AND_VERIFIED_HTTPS_ONLY_NO_PACKAGE_RESOLUTION')
'''

def run(*argv, timeout=15):
    return subprocess.run(argv,cwd=ROOT,check=True,capture_output=True,timeout=timeout)

def save(name,value):
    data=value if isinstance(value,bytes) else (json.dumps(value,sort_keys=True,indent=2)+'\n').encode('utf-8')
    with (OUT/name).open('xb') as handle: handle.write(data)

OUT.mkdir(exist_ok=False)
image=json.loads(run('docker','image','inspect','--format','{{json .Id}}',IMAGE).stdout)
assert image==IMAGE
save('container_code.py',CODE.encode())
dns_command="$ErrorActionPreference='Stop'; @(Resolve-DnsName pypi.org -Type A -Server 8.8.8.8 -DnsOnly -QuickTimeout -ErrorAction Stop | Where-Object {$_.IPAddress -and $_.Type -eq 1} | Select-Object Name,IPAddress,TTL) | ConvertTo-Json -Depth 3 -Compress"
query_started=datetime.now(timezone.utc)
query_clock=time.monotonic()
answer=run('powershell','-NoProfile','-NonInteractive','-Command',dns_command,timeout=15)
query_finished=datetime.now(timezone.utc)
save('HOST_DNS_RAW.json',answer.stdout)
save('HOST_DNS_STDERR.log',answer.stderr)
rows=json.loads(answer.stdout.decode('utf-8-sig'))
if isinstance(rows,dict): rows=[rows]
assert rows
for row in rows:
    assert row['Name']=='pypi.org'
    assert ipaddress.IPv4Address(row['IPAddress']).is_global
    assert isinstance(row['TTL'],int) and row['TTL']>0
chosen=rows[0]
mapping='pypi.org:'+chosen['IPAddress']
expiry=query_started+timedelta(seconds=chosen['TTL'])
save('RELEASE.json',{'utc':query_finished.isoformat(),'image':IMAGE,'container_name':NAME,'maximum_running_seconds':50,'dns':'8.8.8.8','add_host':mapping,'host_dns_query_started_utc':query_started.isoformat(),'host_dns_query_finished_utc':query_finished.isoformat(),'host_dns_answers':rows,'selected_ttl_seconds':chosen['TTL'],'conservative_expiry_utc':expiry.isoformat(),'code_sha256':hashlib.sha256(CODE.encode()).hexdigest(),'scope':'ONE_CONTAINER_EPHEMERAL_HOST_MAPPING_VERIFIED_HTTPS_ONLY','no_package_resolution':True,'persistent_configuration_edits':False})
assert time.monotonic()-query_clock<chosen['TTL'], 'fresh A answer expired before container creation'
created=run('docker','create','--pull=never','--name',NAME,'--label','crypto.owner='+OWNER,'--read-only','--cap-drop=ALL','--security-opt=no-new-privileges','--memory=128m','--cpus=0.5','--dns=8.8.8.8','--add-host',mapping,'--entrypoint','/opt/venv/bin/python',IMAGE,'-I','-B','-u','-c',CODE)
cid=created.stdout.strip().decode('ascii')
assert re.fullmatch('[0-9a-f]{64}',cid)
save('CREATED.json',{'id':cid,'name':NAME,'image':IMAGE})
def inspect():
    raw=json.loads(run('docker','inspect',cid).stdout)[0]
    assert raw['Id']==cid and raw['Name']=='/'+NAME and raw['Image']==IMAGE
    assert raw['Config']['Labels']['crypto.owner']==OWNER
    return {'id':cid,'name':raw['Name'],'image':raw['Image'],'state':raw['State'],'dns':raw['HostConfig']['Dns'],'extra_hosts':raw['HostConfig']['ExtraHosts'],'network_mode':raw['HostConfig']['NetworkMode'],'mounts':raw['Mounts']}
before=inspect();save('CONTAINER_BEFORE.json',before)
assert before['dns']==['8.8.8.8'] and before['extra_hosts']==[mapping] and before['mounts']==[]
with (OUT/'stdout.jsonl').open('xb') as stdout, (OUT/'stderr.log').open('xb') as stderr:
    proc=subprocess.Popen(['docker','start','-a',cid],cwd=ROOT,stdout=stdout,stderr=stderr)
    print('HOSTMAP_DIAGNOSTIC_RUNNING',cid,flush=True)
    timed_out=False
    try: code=proc.wait(timeout=50)
    except subprocess.TimeoutExpired:
        timed_out=True
        before_stop=inspect()
        if before_stop['state']['Running']: run('docker','stop','-t','1',cid,timeout=10)
        code=proc.wait(timeout=10)
after=inspect();save('CONTAINER_AFTER.json',after)
assert after['state']['Running'] is False
end_utc=datetime.now(timezone.utc)
save('RESULT.json',{'id':cid,'client_exit':code,'container_exit':after['state']['ExitCode'],'timed_out':timed_out,'captured_utc':end_utc.isoformat(),'conservative_expiry_utc':expiry.isoformat(),'within_selected_ttl_at_capture':end_utc<expiry,'scope':'EPHEMERAL_MAPPING_AND_VERIFIED_HTTPS_ONLY_NO_PACKAGE_RESOLUTION'})
run('docker','rm',cid)
save('RETIREMENT.json',{'id':cid,'removed_after_verified_terminal':True,'other_containers_untouched':True})
print('HOSTMAP_DIAGNOSTIC_FINISHED',json.dumps({'id':cid,'client_exit':code,'container_exit':after['state']['ExitCode'],'timed_out':timed_out,'retired':True,'mapping':mapping,'ttl_seconds':chosen['TTL'],'conservative_expiry_utc':expiry.isoformat()}),flush=True)
