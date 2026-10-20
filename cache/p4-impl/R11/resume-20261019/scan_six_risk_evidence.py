from pathlib import Path
import sys,json,hashlib
root=Path(__file__).resolve().parents[4]
here=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
from scripts.sync_state import content_reason,name_reason,FILTER_VERSION
names=['risk-instrument-source-test-readiness.json','risk-instrument-source-implementation-review.json','risk-instrument-source-test-statics-first-2bee34d5532347fc84d7f8da7c0f79ba/result.json','risk-instrument-source-test-statics-final-1cc9241212e04e7485433b3f7ee405f1/result.json','risk-instrument-source-test-statics-class-repair-6f1d2d5911b54bdaa428a142ed58c711/result.json','risk-instrument-native-statics-isolated-3c65b3d7c00942c4a53c5ddf9eca4346/receipt.json']
rows=[]
for n in names:
 p=here/n; raw=p.read_bytes(); rows.append({'path':p.relative_to(root).as_posix(),'sha256':hashlib.sha256(raw).hexdigest(),'nameReason':name_reason(p.name),'contentReason':content_reason(raw,assignments=True)})
result={'filter':FILTER_VERSION,'allSixSelectedByActualNameAndContentRules':all(r['nameReason'] is None and r['contentReason'] is None for r in rows),'files':rows}
(here/'sync-boundary-six-actual-scan.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'filter':FILTER_VERSION,'allSixSelected':result['allSixSelectedByActualNameAndContentRules'],'reasons':[r['contentReason'] for r in rows]}))
