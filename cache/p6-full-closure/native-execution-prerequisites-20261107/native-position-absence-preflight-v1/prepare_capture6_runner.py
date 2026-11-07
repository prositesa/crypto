import ast,hashlib,json
from pathlib import Path
C=Path(__file__).parent
q=json.loads((C/'PROJECTION_AND_BATCH_WIP_PROOF.json').read_text(encoding='utf-8'));selectors=q['source_selectors']
s=(C/'run_source_first2.py').read_text(encoding='utf-8');tree=ast.parse(s);lines=s.splitlines()
for n in reversed(tree.body):
 if isinstance(n,ast.Assign) and len(n.targets)==1 and isinstance(n.targets[0],ast.Name) and n.targets[0].id=='SELECTORS':lines[n.lineno-1:n.end_lineno]=['SELECTORS='+repr(selectors)]
s='\n'.join(lines)+'\n'
s=s.replace('absence-source-24903-20261107','recon-capture-e8bed-20261107').replace('P5-ABSENCE-SOURCE-PROVENANCE2-24903-X86','P5-CAPTURE-PROJECTION6-E8BED-X86').replace("startswith('2490379fe')","startswith('e8bed0065')").replace('literal_cases=2','literal_cases=6').replace("'SOURCE_FIRST2_OUTER_RESULT.json'","'CAPTURE_FIRST6_OUTER_RESULT.json'").replace("{'passed':2}","{'passed':6}").replace('new Source derived-absence refusal1 plus affected native local read1','new account/preparation negatives4 plus affected actual observer/refusal2')
p=C/'run_capture_first6.py';assert not p.exists();ast.parse(s);p.write_text(s,encoding='utf-8')
(C/'CAPTURE_RUNNER_BINDING.json').write_text(json.dumps({'source':'e8bed0065','selectors':selectors,'cases':6,'new':4,'affected_old':2,'runner_sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'guards':'original immutable Source/HEAD/index/physical/helper/archive/image/strict result/own CID','limits':['Not complete Source financial adoption','Financial batch and Guard authentic consumer remain unqualified','Windows fcntl limitation needs genuine Linux import qualification']},indent=2)+'\n',encoding='utf-8');print(p)
