"""Actual version-qualified public stdlib source DATA under original governed Linux run."""
from pathlib import Path
import ast
import hashlib
import json
import os
import stat
import subprocess
import sys

R=Path('C:/Users/NSDAA/CRYPTO')
HEAD='728eb914894c75f79c0d9c050ecfb8d3e88b5c27'
TREE='e25caceb26b34b9a9eba975dc77f6fa4f8b6ac95'
F=R/'.claude/worktrees/p5-native-bootstrap-data-b'
N=R/'.cache/p5-native-bootstrap-data/DIAG-P5-NATIVE-BOOTSTRAP-DATA-B'
LABEL='DIAG-P5-NATIVE-BOOTSTRAP-DATA-B'
WRAPPER=R/'_wf/claude-85437152/run_with_receipt.py'
WSHA='845695485b40e79b69cfa258260bb698f6058bab58610603cee364f03132d3db'
GATE_SHA='f1084718a26a97e6b8dd25d10110e58a47904b47a158337b33c40cb8e904dcee'
PROTECTED='deploy/router/bootstrap.toml'
OID='007735c8c2f6a76bc7e5788597dbf8b32228b47f'
MODULE='tests/unit/boundary/test_hygiene_rule.py'
env=dict(os.environ,GIT_OPTIONAL_LOCKS='0')
sha=lambda raw:hashlib.sha256(raw).hexdigest()
def git(root,*args):
    return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=root,env=env)
def dump(name,obj):
    p=N/name
    with p.open('xb') as f:f.write(json.dumps(obj,sort_keys=True,ensure_ascii=False,indent=2).encode('utf-8'))
    return sha(p.read_bytes())
assert sys.executable.lower().replace('\\','/')=='c:/python314/python.exe'
# Complete fixed snapshot NAME/OID aliases BEFORE any source/helper content IO.
preflight_entries={}
for value in git(R,'ls-tree','-r','-z',HEAD).split(b'\0'):
    if not value:continue
    raw,name=value.split(b'\t',1);mode,kind,oid=raw.decode('ascii').split()
    name=name.decode('utf-8')
    assert name not in preflight_entries and kind=='blob' and mode in ('100644','100755')
    assert '\\' not in name and not name.startswith('/') and all(x not in ('','.','..') for x in name.split('/'))
    assert all(ord(c)>=32 and ord(c)!=127 for c in name)
    preflight_entries[name]={'mode':mode,'git_blob':oid}
assert len(preflight_entries)==2593
assert preflight_entries[PROTECTED]['git_blob']==OID
assert [n for n,row in preflight_entries.items() if row['git_blob']==OID]==[PROTECTED]
assert git(R,'rev-parse',HEAD+'^{tree}').decode().strip()==TREE
assert sha(WRAPPER.read_bytes())==WSHA
assert not N.exists() and not F.exists()
N.mkdir(parents=True)
# A normal worktree add would materialize the protected blob. Never checkout it.
subprocess.run(['git','-c','core.fsmonitor=false','worktree','add','--detach','--no-checkout',str(F),HEAD],cwd=R,env=env,check=True,stdout=subprocess.DEVNULL)
# Index population is metadata only; checkout explicitly authenticated PUBLIC names.
subprocess.run(['git','-c','core.fsmonitor=false','read-tree',HEAD],cwd=F,env=env,check=True,stdout=subprocess.DEVNULL)
# Metadata omission is explicit: protected file is absent, never a public source byte.
subprocess.run(['git','-c','core.fsmonitor=false','update-index','--skip-worktree','--',PROTECTED],cwd=F,env=env,check=True)
flags=git(F,'ls-files','-t','-z')
assert [v for v in flags.split(b'\0') if v.startswith(b'S ')]==[b'S '+PROTECTED.encode('utf-8')]
public_names=tuple(name for name,row in preflight_entries.items() if name!=PROTECTED and row['git_blob']!=OID)
assert len(public_names)==2592 and PROTECTED not in public_names
assert all(preflight_entries[name]['git_blob']!=OID for name in public_names)
public_checkout=b''.join(name.encode('utf-8')+b'\0' for name in public_names)
subprocess.run(['git','-c','core.fsmonitor=false','checkout-index','--stdin','-z'],cwd=F,env=env,input=public_checkout,check=True,stdout=subprocess.DEVNULL)
def capture():
    assert git(F,'rev-parse','HEAD').decode().strip()==HEAD
    assert git(F,'rev-parse','HEAD^{tree}').decode().strip()==TREE
    assert not git(F,'branch','--show-current').strip()
    assert not git(F,'status','--porcelain','--','.',':(exclude)'+PROTECTED).strip()
    entries={}
    for value in git(F,'ls-tree','-r','-z',HEAD).split(b'\0'):
        if not value:continue
        raw,name=value.split(b'\t',1);mode,kind,oid=raw.decode('ascii').split()
        name=name.decode('utf-8')
        assert name not in entries and kind=='blob' and mode in ('100644','100755')
        assert '\\' not in name and not name.startswith('/') and all(x not in ('','.','..') for x in name.split('/'))
        assert all(ord(c)>=32 and ord(c)!=127 for c in name)
        entries[name]={'mode':mode,'git_blob':oid}
    index={}
    for value in git(F,'ls-files','--stage','-z').split(b'\0'):
        if not value:continue
        raw,name=value.split(b'\t',1);mode,oid,stage=raw.decode('ascii').split();name=name.decode('utf-8')
        assert stage=='0' and name not in index
        index[name]={'mode':mode,'git_blob':oid}
    assert entries==index and len(entries)==2593
    assert entries[PROTECTED]['git_blob']==OID
    # Complete name/OID pass BEFORE any source Path/stat/read. No alias gets byte credit.
    assert [n for n,r in entries.items() if r['git_blob']==OID]==[PROTECTED]
    rows={}
    for name,row in entries.items():
        if name==PROTECTED:
            rows[name]={**row,'physical':'UNREAD_UNQUALIFIED_NO_HASH_CREDIT'}
            continue
        path=F/name
        assert path.resolve().is_relative_to(F.resolve()) and stat.S_ISREG(path.lstat().st_mode) and not path.is_symlink()
        raw=path.read_bytes()
        assert hashlib.sha1(b'blob '+str(len(raw)).encode('ascii')+b'\0'+raw).hexdigest()==row['git_blob'],name
        rows[name]={**row,'bytes':len(raw),'sha256':sha(raw)}
    assert rows['scripts/linux_gate.py']['sha256']==GATE_SHA
    assert rows[MODULE]['sha256']=='36f0a57cf7c702e8b1c002b418eff5924ccb678c97c6c643d0b23fb1a9b0d952'
    assert rows['tests/architecture/rules/hygiene.py']['sha256']=='1307a17cb381f45fa4ab5886de9ffc5baf9da9cbf42286d6dea23afd5ea9bad6'
    assert sha(WRAPPER.read_bytes())==WSHA
    return {'head':HEAD,'tree':TREE,'metadata_count':len(rows),'public_RAW_count':len(rows)-1,'files':rows,'protected':'NAME_OID_ONLY_UNREAD_NO_CREDIT','detached_public_clean':True}
before=capture();bsha=dump('BEFORE.json',before)
CHILD = "import sys,builtins\nassert sys.version_info[:3]==(3,14,8) and sys.implementation.name=='cpython'\nnative_type=().__class__.__class__\nnative_dict={}.__class__\nmodule_kind=native_type(sys)\nassert native_type(module_kind) is native_type and module_kind.__mro__==(module_kind,object)\nassert module_kind.__flags__ & (1<<8) and not module_kind.__flags__ & (1<<9)\nmodule_storage=module_kind.__dict__['__dict__']\nsys_home=module_storage.__get__(sys,module_kind)\nbuiltins_home=module_storage.__get__(builtins,module_kind)\nassert native_type(sys_home) is native_dict and native_type(builtins_home) is native_dict\ncache=sys_home['modules'];assert native_type(cache) is native_dict\nboot=cache['_frozen_importlib'];assert native_type(boot) is module_kind\nboot_home=module_storage.__get__(boot,module_kind)\nspec_kind=boot_home['ModuleSpec'];loader=boot_home['BuiltinImporter']\nassert native_type(spec_kind) is native_type and spec_kind.__mro__==(spec_kind,object)\nassert all(base.__dict__.get('__getattribute__',object.__getattribute__) is object.__getattribute__ and '__getattr__' not in base.__dict__ and '_initializing' not in base.__dict__ for base in spec_kind.__mro__)\nspec=sys_home['__spec__'];assert native_type(spec) is spec_kind\nspec_home=object.__getattribute__(spec,'__dict__');assert native_type(spec_home) is native_dict\nimporter=builtins_home['__import__'];assert native_type(importer) is native_type([].append)\nassert importer.__self__ is builtins and importer.__name__=='__import__'\ninitial_present='_initializing' in spec_home\ninitial=spec_home.get('_initializing',False)\nassert native_type(initial) is bool and initial is False\ninitial_importing_builtins=globals()['__builtins__']\nassert initial_importing_builtins is builtins or initial_importing_builtins is builtins_home\nassert cache['sys'] is sys and cache['builtins'] is builtins and cache['_frozen_importlib'] is boot\nassert sys_home['__loader__'] is spec_home['loader'] is loader\nassert spec_home['name']=='sys' and spec_home['origin']=='built-in'\nassert sys.flags.isolated==1 and sys.flags.ignore_environment==1\nargv=tuple(sys.orig_argv)\nassert len(argv)==8 and argv[1:7]==('-I','-S','-B','-X','utf8','-c')\nxoptions=sys_home['_xoptions'];assert native_type(xoptions) is native_dict and all(native_type(k) is str for k in xoptions)\nassert 'importtime' not in xoptions\nassert sys.flags.no_site==1 and sys.flags.dont_write_bytecode==1\nassert xoptions.get('utf8') is True\nassert all(native_type(k) is str for raw in (sys_home,builtins_home,cache,boot_home,spec_home) for k in raw)\ngil=sys_home['_is_gil_enabled'];assert native_type(gil) is native_type(importer) and gil.__name__=='_is_gil_enabled' and gil.__self__ is sys\ngil_state=gil();assert gil_state is True and sys_home['abiflags']==''\nbefore=(module_kind,sys_home,builtins_home,cache,boot,boot_home,spec_kind,loader,spec,spec_home,importer,initial_present,initial,initial_importing_builtins,tuple(xoptions))\n# Native metadata capture above precedes non-bootstrap standard-library provisioning.\nimport json,platform\nassert platform.machine()=='x86_64'\nafter=(native_type(sys),module_storage.__get__(sys,module_kind),module_storage.__get__(builtins,module_kind),sys_home['modules'],cache['_frozen_importlib'],module_storage.__get__(boot,module_kind),boot_home['ModuleSpec'],boot_home['BuiltinImporter'],sys_home['__spec__'],object.__getattribute__(spec,'__dict__'),builtins_home['__import__'],'_initializing' in spec_home,spec_home.get('_initializing',False),globals()['__builtins__'],tuple(sys_home['_xoptions']))\nassert all(a is b for a,b in zip(before[:14],after[:14],strict=True)) and before[14]==after[14]\nassert cache['sys'] is sys and cache['builtins'] is builtins and sys_home['__loader__'] is spec_home['loader'] is loader\nassert spec_home['name']=='sys' and spec_home['origin']=='built-in'\nassert sys_home['_is_gil_enabled'] is gil and gil() is gil_state and sys_home['abiflags']==''\nassert all(base.__dict__.get('__getattribute__',object.__getattribute__) is object.__getattribute__ and '__getattr__' not in base.__dict__ and '_initializing' not in base.__dict__ for base in spec_kind.__mro__)\nassert all(native_type(k) is str for raw in (sys_home,builtins_home,cache,boot_home,spec_home) for k in raw)\nfacts={'no_site':sys.flags.no_site,'dont_write_bytecode':sys.flags.dont_write_bytecode,'gil_enabled':gil_state,'regular_abi_empty':True,'native_gil_query_kind_name_self_and_identity':True,'all_selected_native_dictionary_keys_str_before_after':True,'observations_before_json_platform_imports':True,'isolated':sys.flags.isolated,'ignore_environment':sys.flags.ignore_environment,'fixed_argv_prefix':list(argv[1:3]),'fixed_argv_length':len(argv),'xoption_keys':sorted(xoptions),'importtime_present':False,'native_module_kind_mro_immutable':True,'native_import_kind_name_self':True,'native_cache_original_sys_builtins_frozen':True,'importing_builtins_original':True,'native_original_module_spec_class_mro':True,'spec_original_object_getattribute_no_getattr_initializing_descriptor':True,'initializing_present':initial_present,'initializing_value':initial,'spec_name':'sys','spec_origin':'built-in','original_builtin_importer_spec_loader_join':True,'all_metadata_pointer_joins_before_after_exact':True}\nprint('NATIVE_BOOTSTRAP_METADATA_DATA '+json.dumps({'python':list(sys.version_info[:3]),'implementation':sys.implementation.name,'machine':platform.machine(),'facts':facts,'limits':'DATA-only fresh -I -S -B -X utf8 bootstrap observation before JSON/platform imports, plus selected joins after; initial sys/builtins prerequisite imports are explicit. No experimental importer/initializer/audit probe or product/scanner/test. -S is DATA extraction only, no product/gate flag change. Not C effect, declaration, ARM or phase acceptance.'},sort_keys=True))\n"
compile(CHILD,'<fixed-stdlib-source-data-command>','exec')
dump('START.json',{'head':HEAD,'tree':TREE,'label':LABEL,'command_sha256':sha(CHILD.encode('utf-8')),'scope':'ADDITIONAL_NATIVE_BOOTSTRAP_METADATA_SOURCE_DATA_ONLY_NOT_EFFECT_PROOF','wrapper_sha256':WSHA,'gate_sha256':GATE_SHA,'modules':['sys/builtins/frozen-bootstrap metadata','importlib/_bootstrap.py source only'],'no_project_imports':True,'target':'Actual governed x86_64 Linux CPython3.14.8'})
with (N/'OUTER.stdout.log').open('xb') as out,(N/'OUTER.stderr.log').open('xb') as err:
    child=subprocess.Popen([sys.executable,'-I','-B','-X','utf8',str(WRAPPER),str(F),LABEL,'--diagnostic','run','--label',LABEL,'--','python','-I','-S','-B','-X','utf8','-c',CHILD],cwd=R,env=env,stdout=out,stderr=err)
    dump('PROCESS.json',{'workflow_pid':os.getpid(),'receipt_pid':child.pid})
    print('RUNNING',LABEL,child.pid,flush=True)
    code=child.wait()
after=capture();asha=dump('AFTER.json',after)
exact=before==after and sha(WRAPPER.read_bytes())==WSHA
dump('OUTER_RESULT.json',{'head':HEAD,'tree':TREE,'label':LABEL,'process_exit':code,'all2593metadata2592public_RAW_before_after_exact':exact,'before_sha256':bsha,'after_sha256':asha,'wrapper_sha256':WSHA,'stdout_sha256':sha((N/'OUTER.stdout.log').read_bytes()),'stderr_sha256':sha((N/'OUTER.stderr.log').read_bytes()),'scope':'DIAGNOSTIC_NOT_QUALIFYING','phase5':'OPEN','target_file':'ADDITIONAL early native bootstrap/GIL metadata only; A bootstrap source reused','protected_aliases_before_content_io':[PROTECTED],'protected_index_metadata_omission':'skip-worktree; absent; no physical or source byte credit; original wrapper clean guard unchanged','original_governed_runner_unchanged':True})
print('TERMINAL',code,'ALL_PUBLIC_IDENTITY',exact,flush=True)
print('ORIGINAL_STDOUT_ARCHIVED',sha((N/'OUTER.stdout.log').read_bytes()))
print((N/'OUTER.stderr.log').read_text(encoding='utf-8')[-1000:])
assert exact
raise SystemExit(code)
