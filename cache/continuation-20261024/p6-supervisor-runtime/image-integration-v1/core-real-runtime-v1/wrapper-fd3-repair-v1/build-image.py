from pathlib import Path
import subprocess,json,hashlib,sys
R=Path('C:/Users/NSDAA/CRYPTO'); B=Path(__file__).parent; OUT=B/'actual-image-build'; OUT.mkdir()
A=R/'.cache/continuation-20261024/linux-archives/L9-WRAPPER-FD3-FIXED-SOURCE'; M=json.loads((A/'manifest.json').read_text(encoding='utf-8'));C=A/'source/deploy/router'
old=json.loads((B.parent/'context-input-qualification.json').read_text(encoding='utf-8'))['context']
pins={n:hashlib.sha256((C/Path(n).name).read_bytes()).hexdigest() for n in old}
assert [n for n in pins if pins[n]!=old[n]['actual']]==['deploy/router/supervisor_image.py']
cs=hashlib.sha256(json.dumps(pins,sort_keys=True,separators=(',',':')).encode()).hexdigest();tag='trader-vps:l9-fd3-'+M['head'][:9]
argv=['docker','buildx','build','--platform','linux/arm64','--pull=false','--load','--label','trader.source.head='+M['head'],'--label','trader.image-context.sha256='+cs,'--tag',tag,'--file',str(C/'Dockerfile'),str(C)]
request={'head':M['head'],'context_pins':pins,'context_sha256':cs,'argv':argv,'changed_context_input':['supervisor_image.py'],'reason':'ActualnativeFD3inheritancefix ONEline requiresnewimage; 9otherinputsheld, nooldimagecontrolreplay/reinstall'}
(OUT/'request.json').write_text(json.dumps(request,indent=2),encoding='utf-8')
with (OUT/'build.log').open('w',encoding='utf-8') as h: result=subprocess.run(argv,stdout=h,stderr=subprocess.STDOUT,check=False)
held=all(hashlib.sha256((C/Path(n).name).read_bytes()).hexdigest()==s for n,s in pins.items())
record={'build_exit':result.returncode,'context_held':held,'log_sha256':hashlib.sha256((OUT/'build.log').read_bytes()).hexdigest(),'phase_complete':False}
if result.returncode==0:
 info=subprocess.run(['docker','image','inspect',tag],capture_output=True,check=True);doc=json.loads(info.stdout)[0]
 assert doc['Os']=='linux' and doc['Architecture']=='arm64'
 record['image']=doc['Id'];record['image_source_label']=doc['Config']['Labels']['trader.source.head'];assert record['image_source_label']==M['head']
(OUT/'result.json').write_text(json.dumps(record,indent=2),encoding='utf-8');print(json.dumps(record),flush=True)
raise SystemExit(result.returncode if held else 1)
