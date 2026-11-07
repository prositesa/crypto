from pathlib import Path
import json
import subprocess

r=Path('C:/Users/NSDAA/CRYPTO')
numbers=[83,85,87,89,97]
query='query { repository(owner:"prositesa",name:"crypto") {'+' '.join(f'p{n}:pullRequest(number:{n}) {{ number title state headRefOid baseRefOid headRefName files(first:100) {{ totalCount nodes {{ path }} }} }}' for n in numbers)+' } }'
raw=json.loads(subprocess.check_output(['C:/Program Files/GitHub CLI/gh.exe','api','graphql','-f','query='+query],cwd=r,text=True,encoding='utf-8'))
assert not raw.get('errors')
rows=[]
for n in numbers:
    v=raw['data']['repository'][f'p{n}'];assert v['files']['totalCount']==len(v['files']['nodes'])
    rows.append(v)
q=r/'.cache/p6-full-closure/phase56-pr-closure-20261107/legacy-port-inclusion-v1';q.mkdir(exist_ok=True)
(q/'ACTUAL_PR_FILES.json').write_text(json.dumps(rows,indent=2)+'\n',encoding='utf-8')
for v in rows:print(json.dumps({'pr':v['number'],'head':v['headRefOid'],'files':[x['path'] for x in v['files']['nodes']]},ensure_ascii=False))
