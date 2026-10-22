"""Hash-only read-only local Git publication audit of new closed scopes, no old681/997 rerun."""
import hashlib
import json
from pathlib import Path
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO'); here=Path(__file__).resolve().parent
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
load=lambda p:json.loads(p.read_bytes())
git=lambda *a:subprocess.check_output(['git','--no-optional-locks','-c','core.fsmonitor=false',*a],cwd=root).decode().strip()
freeze=load(here/'combined-whole2-before.json')
def stable():
    assert git('rev-parse','HEAD')==git('rev-parse','origin/main')==freeze['head'] and not git('status','--porcelain')
    assert all(sha(root/n)==d for n,d in freeze['pins'].items())
    assert all(sha(Path(n))==d for n,d in freeze['shared_memory_pins'].items())
stable()
state=git('rev-parse','origin/sync-state'); head=freeze['head']
targets={}; source_manifests={}
def add(rel,digest=None):
    path=root/rel; digest=digest or sha(path); assert sha(path)==digest
    key='cache/'+rel.removeprefix('.cache/')
    assert key not in targets or targets[key]['sha256']==digest
    targets[key]={'sha256':digest,'local_path':rel,'kind':'new_closed_cache'}
def group(base,packet_name,inline=False):
    packet=load(root/base/packet_name)
    if inline: entries=packet['evidence_pins']
    else:
        m=packet['evidence']; manifest=root/base/m['path']; assert sha(manifest)==m['sha256']
        entries=load(manifest); add((Path(base)/m['path']).as_posix())
    source_manifests[base+'/'+packet_name]={'sha256':sha(root/base/packet_name),'rows':len(entries)}
    for n,v in entries.items():
        digest=v if isinstance(v,str) else v['sha256']; add((Path(base)/n).as_posix(),digest)
    add((Path(base)/packet_name).as_posix())
frame='.cache/brain-design/quality-uplift-20261022/canonical-frame-testproof-v1'
venue='.cache/p4-impl/R11/resume-20261019/native-quality-funding-joint15-v1/venue-guard-repair-v1'
duration='.cache/si-design/linux-vault-key-20261021/native-duration-prerequisite-v1'
group(frame,'causal-seven-completed-packet-v1.json',True)
group(venue,'packet.json'); group(duration,'packet.json')
for base,names in [(frame,['causal7-completed-root-audit-v1.json','causal-seven-completed-independent-peer-r11-v1.json']),(venue,['source-static-completed-root-review-v1.json','source-static-completed-independent-peer-r11-v1.json','actual-focused-before.json','actual-focused-host-result.json','actual-focused-host.stdout.txt','actual-focused-host.stderr.txt','actual245-completed-root-audit-v1.json','actual-focused-independent-completed-peer-r11-v1.json']),(duration,['source-static-completed-root-review-v1.json','source-static-completed-independent-peer-r11-v1.json'])]:
    for n in names: add(base+'/'+n)
cache_specs=[state+':'+n for n in targets]
main_paths=['src/trader_domain/funding_history.py','tests/architecture/test_venue_static.py','tests/unit/domain/test_funding_history.py','docs/HANDOFF.md']
other={head+':'+n:{'sha256':sha(root/n),'local_path':n,'kind':'published_actual_main'} for n in main_paths}
for absolute,digest in freeze['shared_memory_pins'].items(): other[state+':claude-memory/'+Path(absolute).name]={'sha256':digest,'local_path':absolute,'kind':'existing_shared_memory'}
specs={state+':'+k:v for k,v in targets.items()}|other
done=subprocess.run(['git','--no-optional-locks','-c','core.fsmonitor=false','cat-file','--batch'],cwd=root,input=('\n'.join(specs)+'\n').encode(),capture_output=True,check=True)
assert not done.stderr
data=done.stdout; offset=0; rows=[]
for spec,expected in specs.items():
    end=data.index(b'\n',offset); header=data[offset:end]; offset=end+1
    if header.endswith(b' missing'):
        rows.append({'spec':spec,**expected,'status':'MISSING_IN_PINNED_LOCAL_STATE','creation_vs_sync_timing':'UNKNOWN; a later ordinary sync and bounded missing-only audit may be needed'}); continue
    oid,kind,length=header.split(); assert kind==b'blob'; length=int(length)
    blob=data[offset:offset+length]; offset+=length; assert data[offset:offset+1]==b'\n'; offset+=1
    digest=hashlib.sha256(blob).hexdigest()
    rows.append({'spec':spec,**expected,'status':'RAW_EXACT' if digest==expected['sha256'] else 'DIFFERENT_IN_PINNED_LOCAL_STATE','blob_sha256':digest,'oid':oid.decode(),'bytes':length})
assert offset==len(data)
stable()
counts={status:sum(r['status']==status for r in rows) for status in ['RAW_EXACT','MISSING_IN_PINNED_LOCAL_STATE','DIFFERENT_IN_PINNED_LOCAL_STATE']}
out=here/'latest-closed-frame-venue-duration-selected-publication-root-v1.json'; assert not out.exists()
out.write_text(json.dumps({'status':'CLOSED_READ_ONLY_SELECTED_NEW_PUBLICATION_AUDIT','pinned_main':head,'pinned_local_origin_sync_state':state,'source_manifests':source_manifests,'selected_unique':len(rows),'counts':counts,'all_selected_raw_exact':counts['RAW_EXACT']==len(rows),'rows':rows,'read_operations':'Only existing immutable local Git blobs, no network/fetch/sync/refwrite/filter/config import. Source980/SAME2/HEAD/status exact before and after.','excluded':'Older681 and997 already closed, running whole2 payloads and unfinished timer/runtime/held-auth/funding candidates, complete-cache claim.','actual_whole_or_fullR11_accepted':False},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'receipt':str(out),'sha256':sha(out),'selected':len(rows),'counts':counts,'main':head,'state':state}))
