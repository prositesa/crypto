import ast,importlib.util,json,pathlib,subprocess
b=pathlib.Path(r'C:/Users/NSDAA/CRYPTO/.cache/integration/p6-core-trade-native-01a20b61');ruff=r'C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe';config=r'C:/Users/NSDAA/CRYPTO/.cache/integration/p7-native55-source-81dd-20261124/pyproject.toml';results=[]
for name in ('linux_core_trade_control.py','linux_gate.py','linux_si9_root_control.py'):
    p=b/'proposal-v1/scripts'/name
    f=subprocess.run([ruff,'format','--no-cache','--config',config,'--stdin-filename','scripts/'+name,'-'],input=p.read_bytes(),capture_output=True,check=True);p.write_bytes(f.stdout)
    r=subprocess.run([ruff,'check','--no-cache','--config',config,'--stdin-filename','scripts/'+name,'--output-format','json','-'],input=p.read_bytes(),capture_output=True);(b/'prep'/('ruff-'+name+'.json')).write_bytes(r.stdout);errors=json.loads(r.stdout);results.append({'file':name,'ruff_exit':r.returncode,'findings':[(x['location']['row'],x['code'],x['message']) for x in errors]})
    ast.parse(p.read_bytes())
(b/'prep/static-first-results.json').write_text(json.dumps(results,indent=2)+'\n',encoding='utf-8');print(json.dumps(results,indent=2))
p=b/'proposal-v1/scripts/linux_core_trade_control.py';spec=importlib.util.spec_from_file_location('_static_core_trade',p);module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
rows=[]
for name in module.WHEELS:
    members=module.wheel_files(name,(b/'wheels'/name).read_bytes());rows.append({'name':name,'members':len(members),'expanded_bytes':sum(map(len,members.values())),'elf':[n for n in members if n.endswith('.so')]})
(b/'prep/wheel-static-validation.json').write_text(json.dumps({'kind':'static pinned ZIP/ELF bytes only; no project imports or execution','rows':rows,'runtime':'UNRUN'},indent=2)+'\n',encoding='utf-8');print('WHEEL_DATA_VALIDATED',len(rows))
