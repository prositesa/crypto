"""Read-only production adoption observations; no tests, fixtures or file writes remotely."""
import json
from pathlib import Path
import shlex
import subprocess

program='''import datetime,hashlib,json,os,shutil,time
from pathlib import Path
entry=Path('/usr/local/sbin/trader-vps-entrypoint')
boot=Path('/data/boot.log')
st=boot.stat()
day=datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d')
names=['/data/tape/books/um/'+day+'.jsonl','/data/tape/books/cm/'+day+'.jsonl','/data/tape/depth/um/'+day+'.jsonl']
names+=['/data/tape/xv/'+v+'/'+day+'.jsonl' for v in ['binance','bybit','okx','kraken-btc-eth','kraken-other']]
def sample():
    result={}
    for name in names:
        try:
            s=Path(name).stat()
        except FileNotFoundError:
            result[name]={'exists':False}
        else:
            result[name]={'exists':True,'size':s.st_size,'mtime_ns':s.st_mtime_ns}
    return result
before=sample()
time.sleep(4)
after=sample()
with boot.open('rb') as handle:
    handle.seek(max(0,st.st_size-16384))
    lines=handle.read(16384).decode('utf-8',errors='replace').splitlines()
print(json.dumps({'observed_utc_ms':time.time_ns()//1000000,'hostname':Path('/etc/hostname').read_text().strip(),'uid':os.getuid(),'gid':os.getgid(),'entrypoint_sha256':hashlib.sha256(entry.read_bytes()).hexdigest(),'boot_log':{'uid':st.st_uid,'gid':st.st_gid,'mode':oct(st.st_mode&0o777),'size':st.st_size,'tail':lines},'software_paths':{name:shutil.which(name) for name in ['agy','claude','codex','copilot','grok','kimi','node','python3']},'tape_before':before,'tape_after':after,'load':os.getloadavg()}))
'''
result=subprocess.run(['C:/Windows/System32/OpenSSH/ssh.exe','-T','-o','BatchMode=yes','-o','ConnectTimeout=10','trader@172.31.0.2','python3 -I -c '+shlex.quote(program)],check=True,capture_output=True,text=True,encoding='utf-8',timeout=30)
data=json.loads(result.stdout)
assert data['entrypoint_sha256']=='6a3bc564e2879b21aa21da71f37187d8627be6568a3522a60af400b8a1d3cd44'
assert data['uid']==data['gid']==1000
assert data['boot_log']['uid']==data['boot_log']['gid']==1000 and data['boot_log']['mode']=='0o600'
data['grade']='READ_ONLY_OPERATIONAL_PRODUCTION_OBSERVATION; no pytest or test fixture'
data['growing_streams']=[name for name,item in data['tape_after'].items() if item.get('exists') and item['size']>data['tape_before'][name].get('size',0)]
out=Path('C:/Users/NSDAA/CRYPTO/.cache/integration/autostart-recorder-20261123')/'production-adoption-20261124.json'
with out.open('x',encoding='utf-8') as saved:
    json.dump(data,saved,indent=2)
print(json.dumps(data,indent=2))
