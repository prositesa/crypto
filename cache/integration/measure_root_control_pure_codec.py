from pathlib import Path
import cProfile
import hashlib
import json
import platform
import pstats
import statistics
import subprocess
import sys
import time

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-private-vault-migration-source'
Q=R/'.cache/p6-full-closure/train7-pr142-inherited-repair-v1/root-container-union/control-fallback-default500-cause-v1';Q.mkdir(parents=True,exist_ok=True)
prior=Q/'HOST_CODEC_CPU.json'
if prior.exists() and json.loads(prior.read_text(encoding='utf-8')).get('status')=='BEFORE_TARGET_IMPORT_UNQUALIFIED':
    retained=Q/'HOST_CODEC_IMPORT_FAILURE.json'
    if retained.exists():assert retained.read_bytes()==prior.read_bytes()
    else:retained.write_bytes(prior.read_bytes())
head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=W).decode().strip()
paths=['src/trader/sys/service/control_fallback_codec.py','src/trader_domain/canonical_json.py']
pins={p:hashlib.sha256((W/p).read_bytes()).hexdigest() for p in paths}
report={'grade':'HOST_PURE_CODEC_CPU_DIAGNOSTIC_ONLY_NOT_NATIVE_ARM_OR_DEFAULT500_ACCEPTANCE','source_head':head,'source_sha256':pins,'host':platform.platform(),'python':sys.version.split()[0],'fixed_public_data':{'capacity_bytes':16*1024*1024,'rows':2048},'no_product_mutation':True,'no_router_or_file_custody_measurement':True}
sys.path.insert(0,str(W/'src'))
try:
    from trader.sys.service.control_fallback_codec import decode,encode_note,initial
    from trader_domain.canonical_json import canonical_bytes
except ImportError as exc:
    report['status']='BEFORE_TARGET_IMPORT_UNQUALIFIED';report['missing_module']=getattr(exc,'name',None)
    (Q/'HOST_CODEC_CPU.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({'status':report['status'],'missing_module':report['missing_module']}))
    raise SystemExit(2)
capacity=16*1024*1024;head_data=initial(1,1,capacity);chunks=[]
for i in range(2048):
    row,raw=encode_note(head_data,'control.user_stop_trip',{'index':i,'at_utc_ns':0},'TEST.DATA',0)
    chunks.append(raw);head_data={**head_data,'seq':row['seq'],'head':row['hash'],'end':int(head_data['end'])+len(raw)}
prefix=b''.join(chunks);data=prefix+bytes(capacity-len(prefix));raw=canonical_bytes(head_data)+b'\n'
def original():
    result=decode(raw,data,device=1,inode=1,capacity=capacity,now=0)
    assert result[0]==head_data and len(result[1])==2048
    return result
times=[]
for _ in range(3):
    started=time.perf_counter_ns();original();times.append(time.perf_counter_ns()-started)
prof=cProfile.Profile();prof.runcall(original);stats=pstats.Stats(prof)
rows=[]
for (filename,line,name), (primitive,total,own,cumulative,callers) in stats.stats.items():
    if ('control_fallback_codec.py' in filename or 'canonical_json.py' in filename or name=='<built-in method builtins.any>'):
        rows.append({'file':Path(filename).name,'line':line,'name':name,'primitive_calls':primitive,'total_calls':total,'own_s':own,'cumulative_s':cumulative})
rows.sort(key=lambda x:x['cumulative_s'],reverse=True)
end=len(prefix);comparisons=[]
for label,fn in [('original_any_tail',lambda:any(data[end:])),('equivalent_zero_count_tail',lambda:data.count(0,end)!=len(data)-end)]:
    values=[]
    for _ in range(5):
        started=time.perf_counter_ns();assert fn() is False;values.append(time.perf_counter_ns()-started)
    comparisons.append({'expression':label,'median_ns':int(statistics.median(values)),'all_ns':values})
equivalences=0
for size in (0,1,2,17,256):
    for offset in sorted({0,size//2,size}):
        variants=[bytes(size)]
        for at in sorted({0,max(0,size-1),min(offset,max(0,size-1))}):
            if at<size:
                for nonzero in (1,255):
                    changed=bytearray(size);changed[at]=nonzero;variants.append(bytes(changed))
        for variant in variants:
            assert any(variant[offset:])==(variant.count(0,offset)!=len(variant)-offset);equivalences+=1
assert {p:hashlib.sha256((W/p).read_bytes()).hexdigest() for p in paths}==pins
assert subprocess.check_output(['git','rev-parse','HEAD'],cwd=W).decode().strip()==head
report.update({'status':'MEASURED_HOST_ONLY_FIXED_PUBLIC_CODEC','prefix_bytes':len(prefix),'original_decode_ns':times,'original_decode_median_ns':int(statistics.median(times)),'profile_fixed_source_functions':rows[:24],'profile_truncated':len(rows)>24,'tail_expression_microbenchmark':comparisons,'bounded_tail_equivalence_cases':equivalences,'qualification':'Host x86Windows pureCPU preflight only. SyntheticDATA uses originalcodec but no Linuxcustody/I/O/fsync/realSTOP/ARM/deadline evidence. No productfix selected; actualARM baseline andnativephasecause stillrequired.'})
out=Q/'HOST_CODEC_CPU.json';out.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'status':report['status'],'median_original_decode_ms':report['original_decode_median_ns']/1e6,'tail_comparison_ms':[(a['expression'],a['median_ns']/1e6) for a in comparisons],'top_profile':rows[:5],'sha256':hashlib.sha256(out.read_bytes()).hexdigest()}))
