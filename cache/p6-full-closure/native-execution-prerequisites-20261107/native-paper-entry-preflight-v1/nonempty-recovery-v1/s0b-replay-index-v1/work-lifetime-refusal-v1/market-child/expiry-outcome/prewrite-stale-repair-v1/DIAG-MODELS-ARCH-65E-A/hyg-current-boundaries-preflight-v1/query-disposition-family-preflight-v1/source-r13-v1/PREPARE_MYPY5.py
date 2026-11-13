from pathlib import Path
import hashlib,json
E=Path(__file__).parent;W=Path(r'\\?\C:\Users\NSDAA\CRYPTO\.claude\worktrees\wf_716d3a0b-6d1-1')
proof=json.loads((E/'SOURCE_PROJECTION_R2.json').read_text(encoding='utf-8'));assert proof['status']=='PASS_SOURCE_SCOPE_ONLY'
expected={p:hashlib.sha256((E/'candidate'/p).read_bytes()).hexdigest()for p in proof['pins']};assert all(expected[p]==v['after_sha256']for p,v in proof['pins'].items())
for p,v in proof['pins'].items():assert hashlib.sha256((W/p).read_bytes()).hexdigest()==v['before_sha256'],p
new2={p:hashlib.sha256((W/p).read_bytes()).hexdigest()for p in('tests/unit/service/test_native_paper_primary_observed.py','tests/unit/service/test_native_paper_primary_effect_receiver.py')}
assert new2['tests/unit/service/test_native_paper_primary_observed.py'].startswith('74b23b69')
assert new2['tests/unit/service/test_native_paper_primary_effect_receiver.py'].startswith('44e3f756')
marker=(W/'.git').read_text(encoding='utf-8').strip();gd=Path(marker.removeprefix('gitdir: '));head=(gd/'HEAD').read_text(encoding='utf-8').strip()
if head.startswith('ref: '):
 ref=head.removeprefix('ref: ');common=(gd/(gd/'commondir').read_text(encoding='utf-8').strip()).resolve();loose=[p for p in(gd/ref,common/ref)if p.exists()];assert loose;head=loose[0].read_text(encoding='utf-8').strip()
assert head=='abcd9d21528cb0d9dd2a666d4c29d59a6c9f8d72',head
(E/'MYPY5_PHYSICAL_CONTEXT_PREFLIGHT.json').write_text(json.dumps({'head_from_metadata':head,'tree_supplied_by_Root':'001dfeada069b61ed3aba630c815c5fd856ae060','new2_original_test_hashes':new2,'original3_unchanged':True,'candidate3':expected,'runtime':'UNRUN'},indent=2)+'\n',encoding='utf-8')
t=(E/'RUN_MYPY4.py').read_text(encoding='utf-8');a=t.index('EXPECTED=');b=t.index('def sha',a);t=t[:a]+'EXPECTED='+repr(expected)+'\n\n'+t[b:]
t=t.replace('MYPY4','MYPY5').replace('Root R13 8e043873b2 / product395082f6','abcd9d21528cb0d9dd2a666d4c29d59a6c9f8d72').replace('product4234d7','001dfeada069b61ed3aba630c815c5fd856ae060').replace('Store STATIC4','Store STATIC5').replace('maintenance and recovery_source confirmed no queued job after my Mypy3 terminal; slot free for R13 final3','Root released new abcd/001d physical context after diagnostic2 integration; all owners start-notified before Mypy5, no overlap')
(E/'RUN_MYPY5.py').write_text(t,encoding='utf-8')
print('NEW2',json.dumps(new2),'HEAD',head)
