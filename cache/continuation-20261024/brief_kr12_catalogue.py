from pathlib import Path
import json
root=Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/kr12-implementation')
data=json.loads((root/'mutations-v3/catalogue.json').read_bytes())
for row in data['mutations']:
    a=row['application'];review=row['primary_causal_review']
    print(json.dumps({'id':row['id'],'path':row['path'],'scope':a['scope'],'old':a['old'],'new':a['new'],'primary':row['primary_nodes'],'assertions':review['assertions'],'oracle':review['oracle']},ensure_ascii=True))
