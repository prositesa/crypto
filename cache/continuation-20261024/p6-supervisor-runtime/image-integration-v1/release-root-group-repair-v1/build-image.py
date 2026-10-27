from pathlib import Path
import json,hashlib,subprocess,ast
R=Path('C:/Users/NSDAA/CRYPTO');B=Path(__file__).parent;O=B/'actual-image-build';O.mkdir()
A=R/'.cache/continuation-20261024/linux-archives/L9-RELEASE-GROUP-FIXED-SOURCE';M=json.loads((A/'manifest.json').read_text(encoding='utf-8'));C=A/'source/deploy/router'
oldbase=R/'.cache/continuation-20261024/p6-supervisor-runtime/image-integration-v1/core-real-runtime-v1/wrapper-fd3-repair-v1/actual-image-build'
old=json.loads((oldbase/'request.json').read_text(encoding='utf-8'))['context_pins'];pins={n:hashlib.sha256((C/Path(n).name).read_bytes()).hexdigest() for n in old};changed=[n for n in pins if pins[n]!=old[n]]
assert set(changed)=={'deploy/router/entrypoint.sh','deploy/router/supervisor_image.py'}
oldcode=(R/'.cache/continuation-20261024/linux-archives/L9-WRAPPER-FD3-FIXED-SOURCE/source/deploy/router/supervisor_image.py').read_text(encoding='utf-8');assert ast.dump(ast.parse(oldcode))==ast.dump(ast.parse((C/'supervisor_image.py').read_text(encoding='utf-8')))
cs=hashlib.sha256(json.dumps(pins,sort_keys=True,separators=(',',':')).encode()).hexdigest();tag='trader-vps:l9-release-group-'+M['head'][:9]
args=['docker','buildx','build','--platform','linux/arm64','--pull=false','--load','--label','trader.source.head='+M['head'],'--label','trader.image-context.sha256='+cs,'--tag',tag,'--file',str(C/'Dockerfile'),str(C)]
(O/'request.json').write_text(json.dumps({'head':M['head'],'image_tag':tag,'argv':args,'context_pins':pins,'changed_inputs':changed,'supervisor_image_execution_AST_held':True,'remaining8inputs_byte_exact':True,'reason':'ActualnativeReceiverroot GID binding repair; noacceptedC6/C7or37wheelinstall replay'},indent=2),encoding='utf-8')
with (O/'build.log').open('w',encoding='utf-8') as h:q=subprocess.run(args,stdout=h,stderr=subprocess.STDOUT,check=False)
record={'build_exit':q.returncode,'context_held':all(hashlib.sha256((C/Path(n).name).read_bytes()).hexdigest()==s for n,s in pins.items()),'raw_sha256':hashlib.sha256((O/'build.log').read_bytes()).hexdigest(),'phase_complete':False}
if q.returncode==0:
 info=json.loads(subprocess.check_output(['docker','image','inspect',tag]))[0];assert info['Architecture']=='arm64' and info['Os']=='linux';record['image']=info['Id'];assert info['Config']['Labels']['trader.source.head']==M['head']
(O/'result.json').write_text(json.dumps(record,indent=2),encoding='utf-8');print(json.dumps(record),flush=True);raise SystemExit(q.returncode if record['context_held'] else 1)
