"""Publish the actual bounded writer source, without claiming runtime or independent review."""
from pathlib import Path
import hashlib,json,subprocess,zipfile
C=Path('C:/Users/NSDAA/CRYPTO');R=C/'.claude/worktrees/p6-scaffold-reconcile-01a20b61';O=C/'.cache/integration/p6-scaffold-reconcile-01a20b61/actual-adoption-v1';P=O.parent/'v1';H='094bb59116130a7d53c606bc67415e689aac84be'
def git(*a):return subprocess.check_output(['git','-C',str(R),*a])
sha=lambda b:hashlib.sha256(b).hexdigest()
assert git('rev-parse','HEAD').decode().strip()==H and not git('status','--porcelain');assert git('rev-parse','refs/remotes/origin/codex/p6-scaffold-reconcile-01a20b61').decode().strip()==H
proof=(O/'ACTUAL-SOURCE-GUARD.json').read_bytes();m=json.loads(proof);paths=list(m['files']);assert len(paths)==4
for path,pin in m['files'].items():assert sha(git('show',H+':'+path))==pin['after_sha256'] and (R/path).read_bytes()==git('show',H+':'+path)
record={'status':'ACTUAL_CLEAN_PUSHED_STATIC_GREEN_SAME_REVIEW_AND_RUNTIME_PENDING','head':H,'base':'4c2399027f0b965601146b8a547e6bbeddbb40fd','writer_claim':'ddefadf71b77b79f2583dc0d4a9474ff846a54e9','root_claim':'b2dbbe69457d71820af63df3e6fe9075d4ec4f39','branch':'codex/p6-scaffold-reconcile-01a20b61','worktree':str(R),'source_guard_sha256':sha(proof),'source4':m['files'],'production_delta':'Exact5IMAGECOPY0644 rows added toROLE_LIBRARY_MODES; original17 plus5=22, derivedrequiredsourceautoextends. EveryotherproductionAST/P7native55program held.','tests':'Retiredobsoletewholefunctionhash snapshots only; historicalCLEANpin+allsemanticS2/S3/order/route/job checks held; S3fixeddefaultadapter, lambdaactualkwargs, purepairsdependency, newduplicateJSONnegative','case_renames':{'test_s1_is_untouched_and_s2_s3_sit_before_their_effects':'test_s2_s3_preconditions_sit_before_their_effects','test_clean_fence_success_path_and_other_cases_are_unchanged':'test_historical_clean_program_and_closed_retirement_routes_hold'},'static_actual':{'Ruff_check4':'GREEN','Ruff_format4':'GREEN','normal_strict_Mypy4':'GREEN'},'independent_source_review':'PENDING; Root assigns SAME integrated reviewer, none created by writer','runtime':'UNRUN: Rootfull4cB still running; no DIAG/full/native/SSH/producttestsWindows. WaitRootexactfailedsubset afterterminalarchive.','source_owner_return':'Root may inspect/review/adopt under existing boundedlease; no further source writes by writer untilRootinstructions','preserved_cache_delivery_sha256':'169e7a575f747b0704ccdd873ba08d71018f07eca7b974899d5cbea8c7cef9af'}
raw=(json.dumps(record,indent=2,sort_keys=True)+'\n').encode();f=O/'SOURCE-DELIVERY.json';assert not f.exists();f.write_bytes(raw)
patch=git('diff','--full-index','--binary','4c2399027f0b965601146b8a547e6bbeddbb40fd',H,'--',*paths);(O/'ACTUAL-FOUR.full-index.patch').write_bytes(patch)
members={}
for path in paths:members['source/'+path]=git('show',H+':'+path)
for name in ('SOURCE-DELIVERY.json','ACTUAL-SOURCE-GUARD.json','SOURCE-GUARD-PREPARED.json','ACTUAL-FOUR.full-index.patch'):members[name]=(O/name).read_bytes()
for name in ('SOURCE-GUARD-v2.json','RUFF.json','MYPY.json'):members['cache-proof/'+name]=(P/name).read_bytes()
zpath=O/'SOURCE-DELIVERY.zip'
with zipfile.ZipFile(zpath,'x',compression=zipfile.ZIP_DEFLATED) as z:
    for name,data in sorted(members.items()):z.writestr(name,data)
with zipfile.ZipFile(zpath) as z:assert z.testzip() is None and set(z.namelist())==set(members) and all(z.read(n)==d for n,d in members.items())
print(json.dumps({'head':H,'source_guard_sha256':sha(proof),'delivery_sha256':sha(raw),'patch_sha256':sha(patch),'archive_sha256':sha(zpath.read_bytes()),'crc_members':len(members)}))
