from pathlib import Path
import hashlib
import json
import subprocess
import zipfile

root=Path('C:/Users/NSDAA/CRYPTO')
tree=Path('C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO')
out=root/'.cache/continuation-20261024/linux-archives/L6-CORE16-SOURCE'
expected='2e89d0413f23af83ebfc8b78ce820a10175ac39f'
def git(*a): return subprocess.check_output(['git','-c','core.fsmonitor=false',*a],cwd=tree,text=True,encoding='utf-8').strip()
assert git('rev-parse','HEAD')==expected
assert not (out/'manifest.json').exists()
name='tests/fixtures/vault/linux_vault_v1.json'
assert git('status','--porcelain') == 'M '+name
assert not git('diff','--name-status')
before=(out/'public-kat.before-git-lf.json').read_bytes()
assert hashlib.sha256(before).hexdigest()=='dd445f21883c95a05dfbaccf79b2dd11e0b73e6174cdac24a9e95571747c675b'
data=(tree/name).read_bytes()
assert hashlib.sha256(data).hexdigest()=='e96062b023ee2f976f43f5dd4fd906833ed610d29945b494761d192d5f4b8447'
assert before.replace(b'\r\n',b'\n')==data and json.loads(before)==json.loads(data)
subprocess.run(['git','-c','core.fsmonitor=false','add','--',name],cwd=tree,check=True)
assert not git('diff','--cached','--name-status')
assert not git('status','--porcelain')
pins={}
with zipfile.ZipFile(out/'source.zip') as archive:
    for item in archive.infolist():
        if item.is_dir(): continue
        content=archive.read(item.filename)
        assert (out/'source'/item.filename).read_bytes()==content
        assert (tree/item.filename).read_bytes()==content
        pins[item.filename]=hashlib.sha256(content).hexdigest()
record={'head':expected,'files':pins,'archive_sha256':hashlib.sha256((out/'source.zip').read_bytes()).hexdigest(),'line_ending_qualifications':[{'path':name,'before_sha256':hashlib.sha256(before).hexdigest(),'git_lf_sha256':hashlib.sha256(data).hexdigest(),'only_CRLF_to_LF':True,'JSON_data_exact':True,'Git_index_stat_refreshed_no_diff':True}],'initial_freeze_assertion':'Index-stat-only M after CRLF normalization; no contentdiff. Refreshed exactlyfixture index; no HEAD/sourcechange.'}
(out/'manifest.json').write_text(json.dumps(record,indent=2),encoding='utf-8',newline='\n')
print(json.dumps({'head':expected,'files':len(pins),'out':str(out),'archive_sha256':record['archive_sha256'],'qualification':record['line_ending_qualifications']}),flush=True)
