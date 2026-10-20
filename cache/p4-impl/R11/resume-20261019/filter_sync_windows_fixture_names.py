from pathlib import Path
import copy,hashlib,html,json,re,sys,xml.etree.ElementTree as ET
root=Path(__file__).resolve().parents[4];here=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
from scripts.sync_state import SECRET_PATTERNS,content_reason
sha=lambda b:hashlib.sha256(b).hexdigest()
p=here/'sync-boundary-windows.xml';raw=p.read_bytes();assert sha(raw)=='1521afc64edceddb694d5ad1251bf8be5e00ef45c974afcd5121e7824cf0539c'
original=ET.fromstring(raw);cases=original.findall('.//testcase');rows=[];mapping={}
for index,case in enumerate(cases):
 name=case.get('name','');matches=[label for label,pat in SECRET_PATTERNS if pat.search(name.encode())]
 if not matches:continue
 assert case.get('classname')=='tests.unit.scaffold.test_sync_state'
 assert name.split('[')[0]=='test_every_content_pattern_is_found'
 assert not any(case.find(tag) is not None for tag in ('failure','error','skipped'))
 safe='test_every_content_pattern_is_found[filtered-positive-fixture-'+sha(name.encode())[:16]+']'
 mapping[name]=safe;rows.append({'index':index,'class':case.get('classname'),'function':name.split('[')[0],'originalNameSha256':sha(name.encode()),'filteredName':safe,'labels':matches})
assert len(rows)==7
changed=[]
def replace(m):
 name=html.unescape(m.group(2).decode())
 if name not in mapping:return m.group()
 changed.append(name);return m.group(1)+mapping[name].encode()+m.group(3)
filtered=re.sub(rb'(<testcase\b[^>]*?\bname=")([^"]*)(")',replace,raw)
assert len(changed)==7 and set(changed)==set(mapping)
assert content_reason(filtered,assignments=True) is None
safe_tree=ET.fromstring(filtered);safe_cases=safe_tree.findall('.//testcase');assert len(safe_cases)==len(cases)
restored=copy.deepcopy(safe_tree);restored_cases=restored.findall('.//testcase')
for name,safe in mapping.items():
 found=[case for case in restored_cases if case.get('name')==safe];assert len(found)==1
 found[0].set('name',name)
assert ET.tostring(restored)==ET.tostring(original)
assert p.read_bytes()==raw
out=here/'sync-boundary-windows-fixture-filtered.xml'
with out.open('xb') as stream:stream.write(filtered)
receipt={'schema':'junit-positive-fixture-name-filter-v1','original':{'path':p.relative_to(root).as_posix(),'bytes':len(raw),'sha256':sha(raw),'retainedUnchangedLocal':True,'publication':'BLOCKED_BY_UNCHANGED_SECRET_FILTER_TEST_FIXTURE_SPELLINGS'},'derivative':{'path':out.relative_to(root).as_posix(),'bytes':len(filtered),'sha256':sha(filtered),'actualScannerReason':None},'caseNameReplacements':rows,'onlySevenNameAttributeByteSpansReplaced':True,'treeExactAfterRestoringThoseNames':True,'caseElements':len(cases),'interruptedCaseWarning':'Original partial Windows attempt:99 namedPASS/3FAIL/1SKIP plus1 anonymous interrupted element, NOT104 passes;71 named cases unfinished. Derivative changes no outcome or count.','helper_sha256':sha(Path(__file__).read_bytes()),'scope':'No scanner policy change/allowlist, no overwrite/delete of raw, no rerun/tests, no encoded bypass. Original raw intentionally remains blocked.'}
with (here/'sync-boundary-windows-fixture-filtered-receipt.json').open('x',encoding='utf8',newline='\n') as stream:json.dump(receipt,stream,indent=2);stream.write('\n')
print(json.dumps({'replaced':len(rows),'originalRetained':p.read_bytes()==raw,'scannerReason':None,'receipt':str(here/'sync-boundary-windows-fixture-filtered-receipt.json')}))
