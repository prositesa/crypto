from pathlib import Path
import json
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO')
numbers=[48,106,128,131,135,136,140,142,25,51,68,124,150]
fields='number title state isDraft headRefName headRefOid baseRefName mergedAt mergeCommit { oid } url'
query='query { repository(owner:"prositesa", name:"crypto") { '+' '.join('pr'+str(n)+':pullRequest(number:'+str(n)+') {'+fields+'}' for n in numbers)+' } }'
d=json.loads(subprocess.check_output(['C:/Program Files/GitHub CLI/gh.exe','api','graphql','-f','query='+query],cwd=R,text=True,encoding='utf-8'))
assert not d.get('errors'),d.get('errors')
rows=[d['data']['repository']['pr'+str(n)] for n in numbers]
Q=R/'.cache/integration/p6-foundation-train-20261107'
Q.mkdir(exist_ok=True)
p=Q/'ACTUAL_GITHUB_HEADS.json'
assert not p.exists()
p.write_text(json.dumps(rows,indent=2)+'\n',encoding='utf-8')
for x in rows:
    print(json.dumps(x,ensure_ascii=False))
