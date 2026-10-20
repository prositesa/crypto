from pathlib import Path
import json,hashlib,ast,subprocess
base=Path('.cache/p4-impl/R11/resume-20261019')
prior_path=base/'market-source-handover-repair/receipt.json'
prior=json.loads(prior_path.read_text(encoding='utf-8'))
out=base/'market-source-runner-identity-repair'
out.mkdir(exist_ok=False)
for f,want in prior['source_pins'].items():
    data=Path(f).read_bytes();assert hashlib.sha256(data).hexdigest()==want
    target=out/'before'/f;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(data)
p=Path('src/trader/admin/ctl/market_source.py');s=p.read_text(encoding='utf-8')
old='''        if runner.name != invocation.key[0] or runner._current is not connection:  # noqa: SLF001 - fixed native producer/controller private protocol
            return ()
        points = tuple(row for row in self._connections() if row.name == runner.name)
        if runner._current is not connection or supervisor._source_connection is not terminal:  # noqa: SLF001 - fixed native producer/controller private protocol
            return ()'''
new='''        if (
            runner.name != invocation.key[0]
            or supervisor._runners.get(runner.key) is not runner  # noqa: SLF001 - exact native runner registry identity
            or runner._current is not connection  # noqa: SLF001 - fixed native producer/controller private protocol
        ):
            return ()
        points = tuple(row for row in self._connections() if row.name == runner.name)
        if (
            supervisor._runners.get(runner.key) is not runner  # noqa: SLF001 - exact native runner registry identity
            or runner._current is not connection  # noqa: SLF001 - fixed native producer/controller private protocol
            or supervisor._source_connection is not terminal  # noqa: SLF001 - fixed native producer/controller private protocol
        ):
            return ()'''
assert s.count(old)==1
s=s.replace(old,new);p.write_bytes(s.encode('utf-8'));ast.parse(s)
(out/'first-candidate.py').write_bytes(p.read_bytes())
results=[]
for name,args in [('format-write',['ruff','format']),('ruff',['ruff','check']),('format',['ruff','format','--check']),('mypy',['mypy','--strict','--no-incremental'])]:
    command=['.venv/Scripts/python.exe','-I','-m',*args,str(p)]
    r=subprocess.run(command,capture_output=True,timeout=180)
    (out/(name+'.stdout')).write_bytes(r.stdout);(out/(name+'.stderr')).write_bytes(r.stderr)
    results.append({'tool':name,'command':command,'exit':r.returncode})
    print(name,r.returncode,r.stdout.decode('utf-8',errors='replace')[:1500])
pins={f:hashlib.sha256(Path(f).read_bytes()).hexdigest() for f in prior['source_pins']}
receipt={'source_pins':pins,'checks':results,'before_receipt':str(prior_path),'before_receipt_sha256':hashlib.sha256(prior_path.read_bytes()).hexdigest(),'change':'Actual supervisor._runners[runner.key] identity required before and after native connection output capture, in addition to current connection and terminal identity. Removed/re-added same-name/generation runner cannot complete from an overlapping old task.','provenance':'Source-read finding; no executed RED or runtime claim.','runtime':False}
(out/'receipt.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8')
print('bridge_sha',pins[str(p).replace('\\','/')]);print('receipt_sha',hashlib.sha256((out/'receipt.json').read_bytes()).hexdigest())
