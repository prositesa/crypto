from pathlib import Path
import json, subprocess, sys
packet=Path('C:/Users/NSDAA/CRYPTO/.cache/p7-claude-provider/continuation-20261124/activation-build-web-source')
paths=('scripts/deploy/build_sbox_bootstrap.py','scripts/deploy/build_image_context.py','tests/unit/deploy/test_safebox_bootstrap_context.py','tests/unit/deploy/test_image_context.py','tests/unit/deploy/test_entrypoint_static.py','scripts/container_checks.py','tests/unit/deploy/test_container_checks.py','tests/unit/deploy/test_image_registry_metadata.py','scripts/deploy/build_si9b_no_healthcheck.py','tests/unit/deploy/test_si9b_no_healthcheck.py')
args=['C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe','-I','-m','mypy','--strict','--no-incremental','--cache-dir',str(packet/'mypy-cache')]
for name in paths: args.extend(('--shadow-file',name,str(packet/'candidate'/name)))
args.extend(paths)
r=subprocess.run(args,cwd='C:/Users/NSDAA/CRYPTO/.cache/integration/p7-brain-cli-source-4177-20261124',capture_output=True,text=True,encoding='utf-8')
(packet/'build-mypy.json').write_text(json.dumps({'command':args,'exit_code':r.returncode,'stdout':r.stdout,'stderr':r.stderr},indent=2)+'\n',encoding='utf-8')
print(r.stdout+r.stderr);sys.exit(r.returncode)