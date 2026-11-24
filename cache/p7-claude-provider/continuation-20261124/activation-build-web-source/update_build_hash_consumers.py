from pathlib import Path
import hashlib, json, subprocess
p=Path('C:/Users/NSDAA/CRYPTO/.cache/p7-claude-provider/continuation-20261124/activation-build-web-source')
owned=('scripts/container_checks.py','scripts/deploy/build_image_context.py','scripts/deploy/build_sbox_bootstrap.py')
changes=[]
for name in owned:
    old=hashlib.sha256((p/'before'/name).read_bytes()).hexdigest();new=hashlib.sha256((p/'candidate'/name).read_bytes()).hexdigest()
    for consumer in ('scripts/deploy/build_si9b_no_healthcheck.py','tests/unit/deploy/test_si9b_no_healthcheck.py'):
        file=p/'candidate'/consumer;s=file.read_text(encoding='utf-8');assert s.count(old)==1,(consumer,name,old)
        oldline=s[:s.index(old)].count('\n')+1;s=s.replace(old,new)
        file.write_text(s,encoding='utf-8',newline='\n')
        changes.append({'source':name,'consumer':consumer,'line_before':oldline,'old_sha256':old,'new_sha256':new})
(p/'BUILD_READER_HASH_CONSUMER_DELTA.json').write_text(json.dumps(changes,indent=2)+'\n',encoding='utf-8')
gate=subprocess.run(['git','show','4177daafeb8bc5ec4c1b5c1b890641a857508b29:scripts/linux_gate.py'],cwd='C:/Users/NSDAA/CRYPTO',capture_output=True,check=True).stdout.decode('utf-8')
start=gate.index('    "scripts/deploy/build_sbox_bootstrap.py": (',gate.index('_ROLE_HELPER_IMPORTS'))
end=gate.index('    "deploy/router/release_manifest.py": (',start)
old=gate[start:end];new=old.replace('                "json",\n','                "json",\n                "re",\n                "tarfile",\n                "tomllib",\n')
assert new!=old and old.count('                "json",\n')==1
fromlist_old='''            if imported == "scripts.deploy.build_sbox_bootstrap" and tuple(fromlist) == (
                "WHEEL_NAME",
                "distribution",
            ):'''
fromlist_new='''            if imported == "scripts.deploy.build_sbox_bootstrap" and tuple(fromlist) == (
                "WHEEL_NAME",
                "BootstrapBuildError",
                "distribution",
                "release_distribution",
            ):'''
assert gate.count(fromlist_old)==1
proposed=gate.replace(old,new,1).replace(fromlist_old,fromlist_new,1)
record={'format':'p7.activation-build.linux-gate-consumer-delta.v1','base_head':'4177daafeb8bc5ec4c1b5c1b890641a857508b29','path':'scripts/linux_gate.py','applied':False,'fixed_sha_literal_row':None,'note':'The gate binds captured public source bytes; these are exact import-adapter edits, not an existing fixed-SHA row. P6 owns gate adoption and must reconcile its other additive registration changes.','before_source_sha256':hashlib.sha256(gate.encode()).hexdigest(),'proposed_only_source_sha256':hashlib.sha256(proposed.encode()).hexdigest(),'edits':[{'match_count':1,'line_before':gate[:start].count('\n')+1,'before':old,'after':new},{'match_count':1,'line_before':gate[:gate.index(fromlist_old)].count('\n')+1,'before':fromlist_old,'after':fromlist_new}],'unchanged_old_packet':'brain-role-native-control remains immutable','changed_reader_sha_rows':changes}
(p/'LINUX_GATE_CONSUMER_DELTA.json').write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8')
for name in owned: print(name,hashlib.sha256((p/'candidate'/name).read_bytes()).hexdigest())
print('Pinned reader source and direct consumer; recorded gate edits without writing it')