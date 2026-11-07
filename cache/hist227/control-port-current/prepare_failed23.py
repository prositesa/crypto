from pathlib import Path
import ast
import hashlib
import json
import subprocess
import zipfile

q = Path(__file__).parent / 'failed23'
q.mkdir(exist_ok=False)
head = subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip()
subprocess.run(['git','archive','--format=zip','--output='+str(q/'current.zip'),head],check=True)
oids={}
for row in subprocess.check_output(['git','ls-tree','-r','-z',head]).split(b'\0'):
    if row:
        meta,p=row.split(b'\t');mode,kind,oid=meta.decode().split()
        assert kind=='blob' and mode in ('100644','100755')
        oids[p.decode()]=oid
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
with zipfile.ZipFile(q/'current.zip') as z:
    manifest={p:hashlib.sha256(z.read(p)).hexdigest() for p in oids}
f=dict(head=head,source_zip_sha256=sha(q/'current.zip'),git_blob_oids=oids,manifest=manifest)
(q/'CURRENT_FREEZE.json').write_text(json.dumps(f,indent=2)+'\n',encoding='utf-8')
proof=json.loads((q.parent/'FAILED19_REMEDY_SOURCE_PROOF.json').read_text(encoding='utf-8'))
selectors=tuple(proof['selectors'])
s=Path('C:/Users/NSDAA/CRYPTO/.cache/hist227/raf49/run_failed_once.py').read_text(encoding='utf-8')
a,b=s.index('W = Path('),s.index('\ndef sha')
header='\n'.join([
 'W = Path('+repr(str(Path.cwd()))+')','OUTER = '+repr(head),
 "IMAGE = 'trader-linux-test:c4c2f8cdce5c'",
 "IMAGE_ID = 'sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba'",
 'INPUTS = '+repr({'remedy':('CURRENT_FREEZE.json',sha(q/'CURRENT_FREEZE.json'),'current.zip',f['source_zip_sha256'],head)}),
 'REMEDY_SELECTORS = '+repr(selectors),
 "STAGES = (('remedy','f','P5-CONTROL-F472-FAILED19-AFFECTED4-X86',REMEDY_SELECTORS,23),)",
])+'\n'
s=s[:a]+header+s[b:]
a,b=s.index('def selectors_preflight('),s.index('\ndef run_stage')
preflight='''def selectors_preflight(archive, selectors, expected):
    assert selectors == REMEDY_SELECTORS and expected == 23
    count = 0
    with zipfile.ZipFile(archive) as z:
        for sel in selectors:
            p, name = sel.split('::')
            tree = ast.parse(z.read(p).decode('utf-8'))
            node = next(n for n in tree.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name == name.split('[')[0])
            cases = 1
            for d in node.decorator_list:
                if isinstance(d,ast.Call) and isinstance(d.func,ast.Attribute) and d.func.attr == 'parametrize':
                    names=ast.literal_eval(d.args[0]);names=names.split(',') if isinstance(names,str) else names
                    assert 'request' not in [x.strip() for x in names]
                    if '[' not in name:
                        assert isinstance(d.args[1],(ast.List,ast.Tuple))
                        cases *= len(d.args[1].elts)
            count += cases
    assert count == expected, count
'''
s=s[:a]+preflight+s[b:]
s=s.replace('Causal/negative/new-history component only; no full gate/Root/native epoch/factory/deployment/phase acceptance.','Original failed19 plus concretely affected4 only; no whole H1-H5 or full gate acceptance.')
compile(s,'caller','exec')
(q/'run_failed23_once.py').write_text(s,encoding='utf-8')
print(head,f['source_zip_sha256'],len(manifest))
