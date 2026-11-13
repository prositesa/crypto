from pathlib import Path
import json,hashlib
E=Path(__file__).parent
p=E/'PROVE_SOURCE_R1.py';t=p.read_text(encoding='utf-8')
(E/'PROVE_SOURCE_R1_FIRST.py').write_bytes(p.read_bytes())
(E/'SOURCE_PROJECTION_R1_FAILURE1.json').write_text(json.dumps({'status':'FAILED_PROOF_ASSUMPTION','actual':{'commit_primary_query_async':['dispositions'],'release_primary_query_disposition':['_query_disposition_cell','dispositions'],'_query_disposition_cell':['dispositions']},'cause':'Nested release captures the getter function in addition to same shared dict; other whole-function/class/module AST assertions had passed before this assertion. No runtime.'},indent=2)+'\n',encoding='utf-8')
t=t.replace("assert all(v==('dispositions',) for v in closures.values()),closures", "assert closures=={'commit_primary_query_async':('dispositions',),'release_primary_query_disposition':('_query_disposition_cell','dispositions'),'_query_disposition_cell':('dispositions',)},closures")
p.write_text(t,encoding='utf-8')
