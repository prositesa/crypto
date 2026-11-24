"""Join one explicitly returned delta; preserve documentation and exact unrelated source."""
from pathlib import Path
import argparse,hashlib,json,subprocess,zipfile
C=Path('C:/Users/NSDAA/CRYPTO');R=C/'.claude/worktrees/p6-phase-join-01a20b61'
p=argparse.ArgumentParser();p.add_argument('--prior',required=True);p.add_argument('--kind',choices=['h3','default'],required=True);a=p.parse_args()
def git(*args):return subprocess.check_output(['git','-C',str(R),*args])
sha=lambda b:hashlib.sha256(b).hexdigest()
assert git('rev-parse','HEAD').decode().strip()==a.prior and not git('status','--porcelain')
if a.kind=='h3':
    incoming='26ec2fa8590aebd5ee2009617cbb8df39c734580';pins={'tests/hardening/h3/test_write_paths.py':'25754e7580bfa8cf039a343bf37a50d0d521349e7a068a48b95e2671ac5abd57'}
    evidence='P5 explicitlease RETURN/currentf3ce; before3885/all112assertions+fixture suffix held; qualification on P5 context separate'
else:
    f=C/'.cache/integration/p6-default-native-control-01a20b61/v2-resource-causal/FINAL-DELIVERY.json';assert sha(f.read_bytes())=='9dfd4ae9ab96463d7e2eb298975c59223ae5aa596310b88ed42dd90ca275f6df';m=json.loads(f.read_bytes());incoming=m['head'];pins={path:row['sha256'] for path,row in m['source9'].items()};assert len(pins)==9
    evidence='Explicitall9RETURN cb89/source70c SAMEreviewfd55/16GREEN673e/genuineFDmutantkilled6fba; Source17/None/Root180 held'
O=C/('.cache/integration/p6-phase-join-01a20b61/returned-'+a.kind+'-join-v1');assert not O.exists();O.mkdir(parents=True)
merged=subprocess.run(['git','-C',str(R),'merge','--no-commit','--no-ff',incoming],capture_output=True)
(O/'merge.stdout').write_bytes(merged.stdout);(O/'merge.stderr').write_bytes(merged.stderr)
assert merged.returncode in (0,1) and git('rev-parse','HEAD').decode().strip()==a.prior and git('rev-parse','MERGE_HEAD').decode().strip()==incoming
docs={'docs/HANDOFF.md','docs/spec/mistakes-ledger.md','docs/spec/lessons.md'};conflicts=git('diff','--name-only','--diff-filter=U').decode().splitlines();assert set(conflicts)<=docs
saved={}
for path in conflicts:
    for i in (1,2,3):saved[path+'.stage'+str(i)]=git('show',f':{i}:'+path)
    raw=(R/path).read_bytes();saved[path+'.working']=raw;t=raw.decode();lines=t.splitlines(keepends=True);out=[];i=0
    while i<len(lines):
        if lines[i].startswith('<<<<<<< '):
            ours=[];theirs=[];i+=1
            while i<len(lines) and not lines[i].startswith('======='):ours.append(lines[i]);i+=1
            assert i<len(lines);i+=1
            while i<len(lines) and not lines[i].startswith('>>>>>>> '):theirs.append(lines[i]);i+=1
            assert i<len(lines);i+=1;out.extend(ours);out.extend(theirs)
        else:out.append(lines[i]);i+=1
    result=''.join(out);assert not any(x.startswith(('<<<<<<< ','=======','>>>>>>> ')) for x in result.splitlines());(R/path).write_bytes(result.encode());git('add','--',path)
with zipfile.ZipFile(O/'CONFLICT-STAGES.zip','x',compression=zipfile.ZIP_DEFLATED) as z:
    for name,raw in saved.items():z.writestr(name,raw)
assert not git('diff','--name-only','--diff-filter=U')
changed=set(git('diff','--cached','--name-only',a.prior).decode().splitlines());assert changed-set(pins)<=docs
for path,pin in pins.items():
    raw=git('show',incoming+':'+path);assert sha(raw)==pin and (R/path).read_bytes()==git('show',':'+path)==raw
proof={'status':'EXACT_RETURNED_COMPONENT_ORDINARY_JOIN','prior':a.prior,'incoming':incoming,'kind':a.kind,'source_pins':pins,'all_other_product_and_test_bytes_held':True,'docs_conflicts_preserved':conflicts,'evidence':evidence,'claim':'main67d61e/earlierRoot9ownership andexplicitreturns','claim_sync':'67381 TERMINAL LOCK_HELD exit1 preserved','next':'Full official preGate/tool-selected affectedB+requiredA on joined source, boundedbasee7; native/default/whole notaccepted'}
pr=(json.dumps(proof,indent=2,sort_keys=True)+'\n').encode();(O/'SOURCE-GUARD.json').write_bytes(pr)
hf=R/'docs/HANDOFF.md';raw=hf.read_bytes();row='- **P6-RETURNED-'+a.kind.upper()+'-EXACT-CURRENT-JOIN-20261124:** Ordinaryjoin '+incoming+' onto'+a.prior+'; exact '+str(len(pins))+' returned source/test paths held by proof'+sha(pr)+', ALLother product/test bytes unchanged. Documentation conflicts archivedall3stages+working and BOTHcompletehistories retained. '+evidence+'. Current actualsharedtool15fdb/88/C00ab4; Root nextONE full shared preGate/affectedB/requiredA on actualclean joinedhead boundedbasee7; all11+17/PAPER/defaultIMAGE/productionNone/finaltrain/release/deployOPEN.\n\n';hf.write_bytes(row.encode()+raw);git('add','--','docs/HANDOFF.md');git('diff','--cached','--check')
print(json.dumps({'kind':a.kind,'prior':a.prior,'incoming':incoming,'proof_sha256':sha(pr),'staged':git('diff','--cached','--name-only').decode().splitlines()}))
