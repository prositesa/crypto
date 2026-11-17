from pathlib import Path
import hashlib,json,subprocess,sys,gzip,platform
base=Path('/src/.cache/p7-closure'); out=Path('/scratch/p7-two-build');out.mkdir()
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
inputs={n:{'size':(base/n).stat().st_size,'sha256':sha(base/n)} for n in ('manifest.json','claude-linux-arm64')}
assert inputs['manifest.json']['sha256']=='64f5abe05a43151810acf8c25169872e41293c96d3ae73d6508733a8b336e2b1'
assert inputs['claude-linux-arm64']['sha256']=='24caa9e6ff13bf227049a2626f1c816fc895023050f0ec3b12dbf14d897367e0'
reports=[];verified=[]
for i in (1,2):
 bundle=out/f'bundle{i}.tar.gz'
 cmd=[sys.executable,'-I','scripts/deploy/build_claude_bundle.py','--manifest',str(base/'manifest.json'),'--artifact',str(base/'claude-linux-arm64'),'--output',str(bundle)]
 r=subprocess.run(cmd,check=True,capture_output=True,text=True,encoding='utf-8'); report=json.loads(r.stdout)
 assert report['executed'] is False and report['installed'] is False
 assert sha(bundle)==report['bundle_sha256']
 with gzip.open(bundle,'rb') as f:tarhash=hashlib.file_digest(f,'sha256').hexdigest()
 assert tarhash==report['tar_sha256']
 r=subprocess.run([sys.executable,'-I','scripts/deploy/verify_claude_bundle.py','--bundle',str(bundle)],check=True,capture_output=True,text=True,encoding='utf-8');v=json.loads(r.stdout)
 assert v['tar_sha256']==report['tar_sha256']
 reports.append(report);verified.append(v)
assert reports[0]==reports[1]
assert inputs=={n:{'size':(base/n).stat().st_size,'sha256':sha(base/n)} for n in inputs}
print('P7_LINUX_TWO_BUILD_RESULT '+json.dumps({'format':'p7.linux-two-build.v1','machine':platform.machine(),'python':platform.python_version(),'inputs':inputs,'reports':reports,'verified':verified,'equal':True,'executed':False,'installed':False},sort_keys=True),flush=True)
