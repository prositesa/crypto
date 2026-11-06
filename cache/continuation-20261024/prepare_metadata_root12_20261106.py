from pathlib import Path
import json,ast,hashlib,subprocess,sys
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-claimed-unknown-interop';E=R/'.cache/p6-full-closure/p6-account-control-H2-20261105/logout-producer/claimed-unknown-notstarted-preflight-20261106/actual-integration-20261106';F=R/'.cache/p6-full-closure/claimed-root12-20261106'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
partial=E/'root12-frozen';assert partial.exists() and not (partial/'manifest.json').exists()
(E/'ROOT12_LONG_PATH_FREEZE_STOP.json').write_text(json.dumps({'status':'PRE_NATIVE_FREEZE_STOP_INCOMPLETE','retained_partial_archive':str(partial),'failure':'Windows path exceeded supported file-open length at tests/fixtures/brain/claude_cli/login/l23-long-run-thirty-nine-chars.json','partial_is_not_inventory_or_evidence':True,'native_or_container_started':False,'short_successor':str(F),'no_files_deleted':True},indent=2)+'\n',encoding='utf-8')
assert not F.exists();subprocess.run([sys.executable,'-I','-B','-X','utf8',str(R/'.cache/p6-full-closure/frozen_native.py'),'freeze',str(W),str(F)],cwd=R,check=True)
m=json.loads((F/'manifest.json').read_text(encoding='utf-8'));assert m['head']=='580b163f8ad3a955d667a9855fd3ac12f7b8d71c'
old=R/'.cache/p6-full-closure/root_supplement_lookup29_20261106.py';new=R/'.cache/p6-full-closure/root_supplement_claimed12_20261106.py';assert not new.exists();text=old.read_text(encoding='utf-8')
needle="    'retained-lookup-rootfs': ('tests.unit.deploy.test_brain_account_operation_lifecycle', '--root-lookup29'),";assert text.count(needle)==1
text=text.replace(needle,needle+"\n    'claimed-unknown-rootfs': ('tests.unit.deploy.test_brain_account_operation_lifecycle', '--root-claimed-not-started'),")
pins={n:m['files'][n] for n in ['deploy/router/brain_account_operations.py','tests/unit/deploy/test_brain_account_operation_lifecycle.py','src/trader_safebox/attestd/account_protocol.py','src/trader_domain/brain_wire.py']}
needle='\ndef sha(path):';assert text.count(needle)==1
text=text.replace(needle,"\nif case == 'claimed-unknown-rootfs':\n    assert manifest.get('all_git_blobs_match') is True and not manifest.get('overlays')\n    for name, pin in "+repr(pins)+".items():\n        assert manifest['files'][name] == pin\n"+needle)
controls=[p+':'+s+':none' for p in ('LOGOUT','REMOVE') for s in ('START','LOGOUT_STARTED')]+['LOGOUT:START:'+d for d in ('home','reason','effect','claim','phase','partial','torn','recorded-logout')]
code="""import runpy,sys,tarfile,pathlib,json
sys.dont_write_bytecode=True
sys.path.insert(0,'/work')
module,flag=sys.argv[1:3]
assert module == 'tests.unit.deploy.test_brain_account_operation_lifecycle' and flag == '--root-claimed-not-started'
sys.argv=[module,flag]
try:
    try:
        runpy.run_module(module,run_name='__main__')
    except SystemExit as outcome:
        if type(outcome.code) is not int or outcome.code != 0:
            raise
    print(json.dumps({'status':'ROOT_CLAIMED_UNKNOWN_FS_ONLY_PASS','controls':CONTROLS,
                      'account_or_release_accepted':False,'clock_or_factory_accepted':False,
                      'uid1120_or_arm_accepted':False}),flush=True)
finally:
    roots=list(pathlib.Path('/run').glob('brain-operation-lookup-*'))
    with tarfile.open('/evidence/retained-fixtures.tar','w',format=tarfile.PAX_FORMAT) as archive:
        for fixture in sorted(roots):
            archive.add(fixture,arcname=fixture.name,recursive=True)
""".replace('CONTROLS',repr(controls))
needle='command=(gate.VENV_PYTHON';assert text.count(needle)==1;text=text.replace(needle,"if case == 'claimed-unknown-rootfs':\n    code="+repr(code)+'\n'+needle)
needle="elif case=='release-recovery':";assert text.count(needle)==1
block="""elif case=='claimed-unknown-rootfs':
    qualified = (qualified and set(native)=={'started_utc','machine','python','max_rss_kib','steps'}
                 and set(native.get('steps',{}))=={'snapshot','install','run'}
                 and all(type(step.get('exit')) is int and step['exit']==0 for step in native['steps'].values())
                 and len(reports)==1
                 and set(report)=={'status','controls','account_or_release_accepted','clock_or_factory_accepted','uid1120_or_arm_accepted'}
                 and report.get('status')=='ROOT_CLAIMED_UNKNOWN_FS_ONLY_PASS'
                 and report.get('controls')==CONTROLS
                 and report.get('account_or_release_accepted') is False
                 and report.get('clock_or_factory_accepted') is False
                 and report.get('uid1120_or_arm_accepted') is False)
""".replace('CONTROLS',repr(controls))
text=text.replace(needle,block+needle);ast.parse(text);new.write_text(text,encoding='utf-8')
test=ast.parse((F/'source/tests/unit/deploy/test_brain_account_operation_lifecycle.py').read_text(encoding='utf-8'));main=next(n for n in test.body if isinstance(n,ast.If) and isinstance(n.test,ast.Compare) and ast.unparse(n.test)=="__name__ == '__main__'");dispatch=main.body[0];assert isinstance(dispatch,ast.If) and '--root-claimed-not-started' in ast.unparse(dispatch.test)
assert ast.literal_eval(dispatch.body[0].iter)==('LOGOUT','REMOVE') and ast.literal_eval(dispatch.body[0].body[0].iter)==('START','LOGOUT_STARTED');assert ast.literal_eval(dispatch.body[1].iter)==('home','reason','effect','claim','phase','partial','torn','recorded-logout')
proof={'status':'DRIVER_DELTA_SOURCE_READY_NATIVE_UNRUN','original_driver':str(old),'original_sha256':sha(old),'driver':str(new),'driver_sha256':sha(new),'frozen_head':m['head'],'archive_sha256':m['archive_sha256'],'full_file_count':m['file_count'],'pins':pins,'controls':controls,'real_dispatch_literal_AST_checked':True,'mechanism':'Same reviewed original gate.run_container Root0 x86/source snapshot/image prepost/strict RUN5/report/retained scope; new fixed public flag and exact shipped source pins only. Original29 controls not selected/replayed.','limitations':'Synthetic terminal DATA with actual Root files/FD/flock/fsync only; never actualCLI/capturedProfile/Clock/Rootfactory/ARM/Role/release authority.','next':'Nonauthor delta review then first native12; not a pytest count/whole gate.'}
(E/'ROOT12_DRIVER_READY.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8');print(json.dumps(proof),flush=True)
