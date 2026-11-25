import argparse,hashlib,json,subprocess
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--repo',type=Path);p.add_argument('--head');a=p.parse_args()
def git(*args):return subprocess.check_output(['git','-C',str(a.repo),*args])
assert a.head=='107031e1a08d3eeff818dd3d303dfe64fbfb73d9' and git('rev-parse','HEAD').decode().strip()==a.head
assert git('rev-parse','MERGE_HEAD').decode().strip()=='89db91dcca8d1bb004867343bc2dfe3f562a5cf6'
assert not git('diff','HEAD','--name-only','--','.',':(exclude)docs/**').strip()
r=json.loads((Path(__file__).resolve().parent/'documentation-successor-89db/RESOLUTION.json').read_text())
for item in r['files']:assert hashlib.sha256((a.repo/item['path']).read_bytes()).hexdigest()==item['sha256']
assert not git('ls-files','--others','--exclude-standard').strip()
print(json.dumps({'docs_only_source_held':True}))
