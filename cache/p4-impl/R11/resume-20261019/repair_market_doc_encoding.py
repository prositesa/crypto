from pathlib import Path
import ast,hashlib,json,collections,subprocess
base=Path('.cache/p4-impl/R11/resume-20261019')
oldreceipt=base/'market-source-source-freeze.json'
pins=json.loads(oldreceipt.read_text())['source_pins']
out=base/'market-source-doc-encoding-repair'
out.mkdir(exist_ok=False)
inventory=[]
for f,want in pins.items():
    p=Path(f);data=p.read_bytes();assert hashlib.sha256(data).hexdigest()==want
    prior=base/'market-source-root-baseline'/f
    actual=collections.Counter(c for c in data.decode() if ord(c)>127)
    original=collections.Counter(c for c in prior.read_text(encoding='utf-8') if ord(c)>127) if prior.exists() else collections.Counter()
    inventory.append({'path':f,'introduced_nonascii_counts':{hex(ord(c)):n for c,n in (actual-original).items()},'removed_nonascii_counts':{hex(ord(c)):n for c,n in (original-actual).items()}})
p=Path('src/trader/marketdata/book_sync.py');before=p.read_bytes();(out/'book_sync-before.py').write_bytes(before)
old=before.decode('utf-8');assert old.count('M\u0622\u00a7')==2
new=old.replace('M\u0622\u00a7','M\u00a7');p.write_bytes(new.encode())
class Docs(ast.NodeTransformer):
    def generic_visit(self,node):
        super().generic_visit(node)
        if isinstance(node,(ast.Module,ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef)) and node.body and isinstance(node.body[0],ast.Expr) and isinstance(node.body[0].value,ast.Constant) and isinstance(node.body[0].value.value,str):node.body.pop(0)
        return node
assert ast.dump(Docs().visit(ast.parse(old)),include_attributes=False)==ast.dump(Docs().visit(ast.parse(new)),include_attributes=False)
results=[]
for name,args in [('ruff',['check']),('format',['format','--check'])]:
    cmd=['.venv/Scripts/python.exe','-I','-m','ruff',*args,str(p)];r=subprocess.run(cmd,capture_output=True,timeout=90)
    (out/(name+'.stdout')).write_bytes(r.stdout);(out/(name+'.stderr')).write_bytes(r.stderr);results.append({'tool':name,'command':cmd,'exit':r.returncode})
pins[str(p).replace('\\','/')]=hashlib.sha256(p.read_bytes()).hexdigest()
result={'source_pins':pins,'all12_original_encoding_inventory':inventory,'change':'exact two module-docstring M§ references restored, no executable change','semantic_AST_equal_ignoring_docstrings':True,'mypy_reused':'market-source-statics-repaired/receipt.json','prior_frozen_receipt':str(oldreceipt),'prior_frozen_receipt_sha256':hashlib.sha256(oldreceipt.read_bytes()).hexdigest(),'checks':results,'runtime':False}
(out/'receipt.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
print('book_sha',pins[str(p).replace('\\','/')]);print('receipt_sha',hashlib.sha256((out/'receipt.json').read_bytes()).hexdigest());print(json.dumps(results))
