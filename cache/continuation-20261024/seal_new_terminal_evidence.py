from pathlib import Path
import hashlib
import json

root=Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024')
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def pinned(archive):
 data=json.loads((archive/'manifest.json').read_text(encoding='utf-8'))
 assert all(sha(archive/'source'/p)==digest for p,digest in data['files'].items())
 return data
archive=root/'linux-archives/P4-CLOSE-97E'
manifest=pinned(archive)
result=json.loads((archive/'gate-P4-CLOSE-V1-result.json').read_text(encoding='utf-8'))
assert result['head']==manifest['head']=='97e636807182ccfc19058232b848c98509e4faf6'
assert result['exit']==0 and result['source_unchanged'] is True
assert sha(archive/'gate-P4-CLOSE-V1.log')==result['log_sha256']
run=archive/'source/.cache/linux-gate/P4-CLOSE-V1/run-0001'
summary=json.loads((run/'summary.json').read_text(encoding='utf-8'))
assert summary['verdict']=='GREEN' and not summary['findings']
assert summary['counts']=={leg:{'collect':3,'failed':5,'passed':33493,'skipped':115} for leg in ['pytest-A','pytest-B']}
assert len(manifest['files'])==1279
v1={**result,'bound_head_from_committed_archive':manifest['head'],'raw_inner_head':'unknown (git archive has no .git; outer committed archive and all file hashes bind source)','files':1279,'archive_sha256':manifest['archive_sha256'],'summary':summary,'raw_pins':{p.name:sha(p) for p in run.iterdir() if p.is_file()},'pair_complete':False,'phase_acceptance':False,'debt':'known ledger-exact entries only, not zero failures/skips'}
out=archive/'sequential-final-pair/v1-verified.json'
with out.open('x',encoding='utf-8') as f:json.dump(v1,f,indent=2)
corpus=root/'linux-archives/P6-GROK-CORPUS27'
manifest=pinned(corpus)
result=json.loads((corpus/'P6-GROK-CORPUS27/result.json').read_text(encoding='utf-8'))
assert result['head']==manifest['head']=='7664700b49aeb6215b243d65a86b4fbc4e2a25b6'
assert result['exit']==0 and result['source_unchanged'] is True
raw=corpus/'P6-GROK-CORPUS27/run.log'
assert sha(raw)==result['log_sha256']
native=json.loads(next(line.removeprefix('LINUX-GATE-RESULT ') for line in raw.read_text(encoding='utf-8').splitlines() if line.startswith('LINUX-GATE-RESULT ')))
report=native['steps']['pytest-B']['report']
assert report['outcomes']=={'passed':97} and not report['failures'] and not report['skips']
assert len(manifest['files'])==native['steps']['snapshot']['files']==1250
old=json.loads((root/'linux-archives/P6-GROK-SOURCE/manifest.json').read_text(encoding='utf-8'))
checkpoint=json.loads((root/'phase6-grok-continuation/programming-checkpoint.json').read_text(encoding='utf-8'))
assert all(manifest['files'][p]==old['files'][p] for p in checkpoint['files'])
record={**result,'actual_passed':97,'actual_failures':0,'actual_skips':0,'files':1250,'machine':native['machine'],'python':native['python'],'native145_all13_source_paths_unchanged':True,'S09':'OPEN_NOT_EXECUTED_NOT_WAIVED','corpus_completeness':'110 of 111 required; not accepted','phase_acceptance':False}
out2=root/'phase6-grok-continuation/corpus/native-verification.json'
with out2.open('x',encoding='utf-8') as f:json.dump(record,f,indent=2)
print(json.dumps({'phase4_v1_receipt_sha256':sha(out),'phase4_counts':summary['counts'],'grok_corpus_receipt_sha256':sha(out2),'grok_corpus_actual':97,'phase_acceptance':False}),flush=True)
