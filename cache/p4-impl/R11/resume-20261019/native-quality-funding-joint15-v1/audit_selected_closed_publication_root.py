"""Read-only immutable remote check of newly CLOSED packets; never read running whole raws."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import runpy
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO'); here=Path(__file__).resolve().parent
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
load=lambda p:json.loads(p.read_bytes())
git=lambda *a:subprocess.check_output(['git','-c','core.fsmonitor=false',*a],cwd=root)
freeze=load(here/'combined-whole-before.json')
inventory=runpy.run_path(str(here.parent/'native-configured-binding-v1/observe_whole_freeze_v1.py'),run_name='metadata_only')['inventory']
def stable():
    assert git('rev-parse','HEAD').decode().strip()==freeze['head'] and not git('status','--porcelain')
    assert all(sha(root/n)==d for n,d in freeze['pins'].items())
    assert all(sha(Path(n))==d for n,d in freeze['shared_memory_pins'].items())
    extra=freeze['ignored_extra_file_pins_hash_only_no_config_content']
    assert all(sha(root/n)==d for n,d in extra.items()) and inventory()==set(freeze['pins'])|set(extra)
stable()
selected={}
def cache(p,digest=None):
    assert p.is_relative_to(root/'.cache') and p.is_file()
    digest=sha(p) if digest is None else digest
    assert sha(p)==digest
    selected[('state','cache/'+p.relative_to(root/'.cache').as_posix())]=(p,digest)
native=here.parent/'native-quality-downward-binding-v1'
np=native/'candidate6-static-preparation-packet-01a16039.json'; assert sha(np)=='36d9f35c194112bb7d8ecf3ebe11551bd6deefb62092252d1a9685579147ce7a'
cache(np); manifest=native/load(np)['evidence_manifest']['path']; cache(manifest,load(np)['evidence_manifest']['sha256'])
for row in load(manifest):cache(native/row['path'],row['sha256'])
for n in ['final-source6-static-root-review.json','candidate6-final-source-statics-independent-peer-r11-v2.json']:cache(native/n)
funding=here.parent/'coin-m-funding-history-v1'
fp=funding/'candidate-packet-v6.json'; assert sha(fp)=='45961760c713e68ee8b579adc336f28280e37f999ce13b8ec8e11b5618e13cb2'
cache(fp)
for n,d in load(fp)['evidence_pins'].items():cache(funding/n,d)
for n in ['source9-static-root-review.json','source9-static-independent-peer-r11-v1.json']:cache(funding/n)
for n in ['joint15-claim.json','actual15-adoption-and-freeze.json','native-focused-host-result.json','funding-focused-host-result.json','joint-focused-host-result.json','native-focused-host.stdout.txt','native-focused-host.stderr.txt','funding-focused-host.stdout.txt','funding-focused-host.stderr.txt','joint-focused-completed-root-audit.json','native172-independent-completed-peer-r11-v1.json','funding-focused-independent-completed-audit-linux-01a16039-v1.json','oracle-repair-source-root-review.json','oracle-repair-published-claim.json','oracle7-before.json','oracle7-host-result.json','oracle7-host.stdout.txt','oracle7-host.stderr.txt','oracle7-completed-root-audit.json','oracle7-independent-completed-peer-r11-v1.json','fixed7-checkpoint-and-combined-whole-claim.json']:cache(here/n)
for folder in ['test-oracle-repair-v1','test-oracle-repair-v2']:
    packet=here/folder/'packet.json'; cache(packet); payload=load(packet)
    for n,d in payload.get('evidence_pins',payload.get('evidence',{})).items():cache(packet.parent/n,d)
for label in ['R11-DOWNWARD-NATIVE-FOCUSED','R11-FUNDING-HISTORY-FOCUSED','R11-FUNDING-ORACLE7']:
    folder=root/'.cache/linux-gate'/label/'run-0001'
    for p in folder.iterdir():
        if p.is_file() and p.suffix in {'.json','.log','.txt'}:cache(p)
for n in ['docs/HANDOFF.md',*load(here/'actual15-adoption-and-freeze.json')['paths15']]:selected[('code',n)]=(root/n,sha(root/n))
for n,d in freeze['shared_memory_pins'].items():p=Path(n);selected[('state','claude-memory/'+p.name)]=(p,d)
remote=git('ls-remote','--heads','origin','refs/heads/main','refs/heads/sync-state').decode()
refs={line.split()[1]:line.split()[0] for line in remote.splitlines()}
assert set(refs)=={'refs/heads/main','refs/heads/sync-state'} and refs['refs/heads/main']==freeze['head']
for ref in refs.values():
    result=subprocess.run(['git','cat-file','-e',ref+'^{commit}'],cwd=root,capture_output=True)
    if result.returncode:
        subprocess.run(['git','fetch','--no-write-fetch-head','origin',ref],cwd=root,capture_output=True,check=True)
def compare(item):
    (kind,name),(p,digest)=item
    assert sha(p)==digest
    ref=refs['refs/heads/main' if kind=='code' else 'refs/heads/sync-state']
    got=subprocess.run(['git','show',ref+':'+name],cwd=root,capture_output=True)
    remote_digest=hashlib.sha256(got.stdout).hexdigest() if got.returncode==0 else None
    assert sha(p)==digest
    return {'kind':kind,'remote_path':name,'sha256':digest,'present':got.returncode==0,'raw_exact':remote_digest==digest}
with ThreadPoolExecutor(max_workers=4) as executor:rows=list(executor.map(compare,sorted(selected.items())))
stable()
out=here/'selected-closed-publication-before-combined-whole-terminal.json'; assert not out.exists()
out.write_text(json.dumps({'status':'SELECTED_CLOSED_PACKETS_IMMUTABLE_REMOTE_BYTE_AUDIT','remote_refs':refs,'selected':len(rows),'exact':sum(r['raw_exact'] for r in rows),'rows':rows,'all_cache_completeness_claim':False,'running_whole_raw_files_selected_or_read':False,'source980_SAME2_inventory981_hashonly_HEAD_cleanstatus_exact':True,'no_sync_filter_or_source_memory_ref_changes':True,'scope':'New final native6/funding9 preparation closures, joint focused172/RED449/repaired7 audits and exact v1/v2 oracles, actual15+HF/SAME2. Prior accepted187/124/141 sample audits are not rerun. Any missing/mismatch remains explicit; only later ordinary sync may publish safely, never filter bypass.'},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'path':str(out),'sha256':sha(out),'selected':len(rows),'exact':sum(r['raw_exact'] for r in rows),'not_exact_paths':[r['remote_path'] for r in rows if not r['raw_exact']]}))
