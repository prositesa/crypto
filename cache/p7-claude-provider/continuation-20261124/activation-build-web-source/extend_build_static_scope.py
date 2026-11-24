from pathlib import Path
p=Path('C:/Users/NSDAA/CRYPTO/.cache/p7-claude-provider/continuation-20261124/activation-build-web-source')
for file in ('static_build_check.py','check_build_mypy.py'):
    target=p/file;s=target.read_text(encoding='utf-8')
    old="'tests/unit/deploy/test_entrypoint_static.py')"
    new="'tests/unit/deploy/test_entrypoint_static.py','scripts/container_checks.py','tests/unit/deploy/test_container_checks.py','tests/unit/deploy/test_image_registry_metadata.py','scripts/deploy/build_si9b_no_healthcheck.py','tests/unit/deploy/test_si9b_no_healthcheck.py')"
    assert s.count(old)==1,file;target.write_text(s.replace(old,new),encoding='utf-8',newline='\n')