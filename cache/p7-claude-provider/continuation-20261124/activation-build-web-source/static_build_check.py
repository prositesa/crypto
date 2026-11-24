from pathlib import Path
import ast, json, subprocess
packet=Path('C:/Users/NSDAA/CRYPTO/.cache/p7-claude-provider/continuation-20261124/activation-build-web-source')
paths=('scripts/deploy/build_sbox_bootstrap.py','scripts/deploy/build_image_context.py','tests/unit/deploy/test_safebox_bootstrap_context.py','tests/unit/deploy/test_image_context.py','tests/unit/deploy/test_entrypoint_static.py','scripts/container_checks.py','tests/unit/deploy/test_container_checks.py','tests/unit/deploy/test_image_registry_metadata.py','scripts/deploy/build_si9b_no_healthcheck.py','tests/unit/deploy/test_si9b_no_healthcheck.py')
ruff=Path('C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe')
result={}
for name in paths:
    p=packet/'candidate'/name
    raw=p.read_bytes()
    try: ast.parse(raw,filename=name)
    except SyntaxError as e: result[name]={'ast':'FAIL','error':str(e)}; continue
    fmt=subprocess.run([str(ruff),'format','--stdin-filename',name,'-'],input=raw,capture_output=True,cwd='C:/Users/NSDAA/CRYPTO/.cache/integration/p7-brain-cli-source-4177-20261124')
    if fmt.returncode: result[name]={'ast':'PASS','format':'FAIL','out':fmt.stderr.decode()};continue
    p.write_bytes(fmt.stdout)
    check=subprocess.run([str(ruff),'check','--stdin-filename',name,'-'],input=p.read_bytes(),capture_output=True,cwd='C:/Users/NSDAA/CRYPTO/.cache/integration/p7-brain-cli-source-4177-20261124')
    result[name]={'ast':'PASS','format':'PASS','ruff_exit':check.returncode,'ruff_output':check.stdout.decode()+check.stderr.decode()}
(packet/'build-static-first.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
for name,row in result.items(): print(name, json.dumps(row))