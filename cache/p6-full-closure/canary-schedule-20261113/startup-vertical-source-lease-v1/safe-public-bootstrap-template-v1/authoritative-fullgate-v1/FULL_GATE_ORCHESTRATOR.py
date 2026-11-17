from pathlib import Path
import hashlib,json,subprocess,os,sys,datetime,shutil,stat,traceback
R=Path(r'C:/Users/NSDAA/CRYPTO');G=R/'.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/safe-public-bootstrap-template-v1/authoritative-fullgate-v1'
Q=json.loads((G/'PRELAUNCH_QUALIFICATION.json').read_text(encoding='utf-8'));F=Path(Q['worktree']);H=Q['head'];LABEL=Q['label'];OLD='007735c8c2f6a76bc7e5788597dbf8b32228b47f';ENV={**os.environ,'GIT_OPTIONAL_LOCKS':'0'}
def run(*args):return subprocess.run(args,capture_output=True,check=True,env=ENV).stdout
def save(n,j):
 p=G/n;p.write_text(json.dumps(j,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');return hashlib.sha256(p.read_bytes()).hexdigest()
def identity():
 head=run('git','-C',str(F),'rev-parse','HEAD').decode().strip();assert head==H
 raw=run('git','-C',str(F),'ls-tree','-r','-z','--full-tree',H);md={}
 for v in raw.split(b'\0'):
  if not v:continue
  z,n=v.split(b'\t',1);mode,kind,oid=z.decode().split();name=n.decode('utf-8');assert oid!=OLD and name.split('/')[-1]!='bootstrap.toml';md[name]={'mode':mode,'type':kind,'oid':oid}
 assert md==Q['metadata']
 idx=run('git','-C',str(F),'ls-files','--stage','-z');rows={}
 for v in idx.split(b'\0'):
  if not v:continue
  z,n=v.split(b'\t',1);mode,oid,stage=z.decode().split();name=n.decode('utf-8');assert stage=='0' and oid!=OLD and name.split('/')[-1]!='bootstrap.toml';rows[name]={'mode':mode,'type':'blob','oid':oid}
 assert rows==md
 assert subprocess.run(['git','-C',str(F),'symbolic-ref','-q','HEAD'],capture_output=True,env=ENV).returncode==1
 physical={}
 for name in sorted(md):
  p=F.joinpath(*name.split('/'));assert not p.is_symlink() and stat.S_ISREG(p.stat().st_mode),name;b=p.read_bytes();physical[name]={'bytes':len(b),'sha256':hashlib.sha256(b).hexdigest()}
 status=run('git','-C',str(F),'status','--porcelain').decode('utf-8');assert not status.strip(),status
 return {'head':head,'tree':Q['tree'],'count':len(md),'metadata':md,'index_sha256':hashlib.sha256(idx).hexdigest(),'raw':physical,'status_porcelain':status,'detached':True}
try:
 before=identity();bs=save('BEFORE.json',before)
 assert hashlib.sha256(Path(Q['command'][2]).read_bytes()).hexdigest()==Q['wrapper_sha256']
 with (G/'OUTER.stdout.log').open('wb') as so,(G/'OUTER.stderr.log').open('wb') as se:
  child=subprocess.Popen(Q['command'],cwd=R,stdout=so,stderr=se,env=ENV,creationflags=subprocess.CREATE_NO_WINDOW)
  save('START.json',{'at':datetime.datetime.now(datetime.UTC).isoformat(),'status':'ORIGINAL_WRAPPER_STARTED_ACTUAL_GATE_JOBS_REQUIRE_OBSERVATION','workflow_pid':os.getpid(),'wrapper_pid':child.pid,'head':H,'tree':Q['tree'],'label':LABEL,'argv':Q['command'],'before_sha256':bs,'scope':'AUTHORITATIVE_FULL_HOST_GATE_NONDIAGNOSTIC'})
  rc=child.wait()
 after=identity();ars=save('AFTER.json',after);same=before==after
 src=F/'.cache/linux-gate'/LABEL;assert src.is_dir();dst=G/'actual-results';assert not dst.exists();shutil.copytree(src,dst)
 can=R/'.cache/linux-gate'/LABEL;assert not can.exists();shutil.copytree(src,can)
 artifacts={}
 for p in sorted(dst.rglob('*')):
  if p.is_file():
   rel=p.relative_to(dst).as_posix();b=p.read_bytes();assert b==(src/rel).read_bytes()==(can/rel).read_bytes();artifacts[rel]={'bytes':len(b),'sha256':hashlib.sha256(b).hexdigest()}
 receipt=json.loads((dst/'receipt.json').read_text(encoding='utf-8'));summaries=[p for p in dst.rglob('summary.json')];assert len(summaries)==1;summary=json.loads(summaries[0].read_text(encoding='utf-8'))
 clean=same and receipt['identity']=='PROVEN_CLEAN_AND_UNCHANGED' and receipt['before']['head']==H and receipt['after']['head']==H
 out={'at':datetime.datetime.now(datetime.UTC).isoformat(),'status':'TERMINAL_ACTUAL_TASK_GATE_ONLY','head':H,'tree':Q['tree'],'label':LABEL,'exit':rc,'included_RAW_and_all_metadata_before_after_exact':same,'identity':'PROVEN_CLEAN_AND_UNCHANGED' if clean else 'IDENTITY_UNPROVEN','before_sha256':bs,'after_sha256':ars,'receipt':receipt,'summary':summary,'canonical_artifact_copy':str(can),'artifact_hashes':artifacts,'source_unchanged':same,'scope':'AUTHORITATIVE_FULL_HOST_GATE_ONLY_NO_PHASE6_ACCEPTANCE'}
 save('ROOT_ACTUAL_RESULT.json',out);print(json.dumps({'exit':rc,'identity':out['identity'],'summary_verdict':summary.get('verdict'),'counts':summary.get('counts'),'findings':summary.get('findings')},ensure_ascii=False),flush=True)
 if not clean:raise RuntimeError('IDENTITY_UNPROVEN')
 sys.exit(rc)
except BaseException as exc:
 if isinstance(exc,SystemExit):raise
 save('ORCHESTRATION_FAILURE.json',{'at':datetime.datetime.now(datetime.UTC).isoformat(),'error_type':type(exc).__name__,'error':str(exc),'traceback':traceback.format_exc(),'status':'UNQUALIFIED_PRESERVE_ALL_NO_REPLAY'})
 raise
