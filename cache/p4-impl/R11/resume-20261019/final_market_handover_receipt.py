from pathlib import Path
import ast,subprocess,json,hashlib
base=Path('.cache/p4-impl/R11/resume-20261019');out=base/'market-source-handover-repair'
files=json.loads((out/'changes.json').read_text(encoding='utf-8'))['files']
for f in files:
    p=Path(f);data=p.read_bytes();text=data.decode('utf-8')
    if 'M\u0622\u00a7' in text:
        copy=out/'locale-regression'/f;copy.parent.mkdir(parents=True,exist_ok=True);copy.write_bytes(data)
        p.write_bytes(text.replace('M\u0622\u00a7','M\u00a7').encode('utf-8'))
equal=all(ast.dump(ast.parse((out/'before-comment-repair'/f).read_text(encoding='utf-8')),include_attributes=False)==ast.dump(ast.parse(Path(f).read_text(encoding='utf-8')),include_attributes=False) for f in files)
assert equal
results=[]
for name,args in [('final-ruff',['check']),('final-format',['format','--check'])]:
    cmd=['.venv/Scripts/python.exe','-I','-m','ruff',*args,*files];r=subprocess.run(cmd,capture_output=True,timeout=90)
    (out/(name+'.stdout')).write_bytes(r.stdout);(out/(name+'.stderr')).write_bytes(r.stderr)
    results.append({'tool':name,'command':cmd,'exit':r.returncode});print(name,r.returncode,r.stdout.decode('utf-8',errors='replace'))
pins={f:hashlib.sha256(Path(f).read_bytes()).hexdigest() for f in json.loads((base/'market-source-callback-repair/receipt.json').read_text(encoding='utf-8'))['source_pins']}
report={'source_pins':pins,'checks':results,'mypy':'first-statics.json strict3PASS; subsequent only comment/directive edits, complete AST identical','AST_same_since_mypy':equal,'locale_note':'Comment-only script used a locale-default read; exact temporary bad bytes preserved. UTF8 original section signs restored before this full-AST proof. No product runtime.','runtime':False}
(out/'receipt.json').write_text(json.dumps(report,indent=2),encoding='utf-8');print('receipt_sha',hashlib.sha256((out/'receipt.json').read_bytes()).hexdigest());print(json.dumps({f:pins[f] for f in files},indent=2))
