from pathlib import Path
import hashlib,ast,subprocess
R=Path('C:/Users/NSDAA/CRYPTO');sha=lambda b:hashlib.sha256(b).hexdigest();p=R/'_wf/codex-01a187fc/run_stdlib3148_typing_source_input_20261117_r3.py';b=p.read_bytes();assert sha(b)=='57bda80f92086d26f63cb44922c9d99c526cbbd898942adc01c7b6ae9db6a9c0';s=b.decode('utf-8')
child='''import ast,base64,builtins,hashlib,json,platform,stat,sys,sysconfig
from pathlib import Path
assert sys.version_info[:3]==(3,14,8) and sys.implementation.name=='cpython' and platform.machine()=='x86_64'
native_type=().__class__.__class__
native_dict={}.__class__
module_kind=native_type(sys)
assert native_type(module_kind) is native_type and module_kind.__mro__==(module_kind,object)
assert module_kind.__flags__ & (1<<8) and not module_kind.__flags__ & (1<<9)
module_storage=module_kind.__dict__['__dict__']
sys_home=module_storage.__get__(sys,module_kind)
builtins_home=module_storage.__get__(builtins,module_kind)
assert native_type(sys_home) is native_dict and native_type(builtins_home) is native_dict
cache=sys_home['modules'];assert native_type(cache) is native_dict
boot=cache['_frozen_importlib'];assert native_type(boot) is module_kind
boot_home=module_storage.__get__(boot,module_kind)
spec_kind=boot_home['ModuleSpec'];loader=boot_home['BuiltinImporter']
assert native_type(spec_kind) is native_type and spec_kind.__mro__==(spec_kind,object)
assert all(base.__dict__.get('__getattribute__',object.__getattribute__) is object.__getattribute__ and '__getattr__' not in base.__dict__ and '_initializing' not in base.__dict__ for base in spec_kind.__mro__)
spec=sys_home['__spec__'];assert native_type(spec) is spec_kind
spec_home=object.__getattribute__(spec,'__dict__');assert native_type(spec_home) is native_dict
importer=builtins_home['__import__'];assert native_type(importer) is native_type([].append)
assert importer.__self__ is builtins and importer.__name__=='__import__'
initial_present='_initializing' in spec_home
initial=spec_home.get('_initializing',False)
assert native_type(initial) is bool and initial is False
initial_importing_builtins=globals()['__builtins__']
assert initial_importing_builtins is builtins or initial_importing_builtins is builtins_home
assert cache['sys'] is sys and cache['builtins'] is builtins and cache['_frozen_importlib'] is boot
assert sys_home['__loader__'] is spec_home['loader'] is loader
assert spec_home['name']=='sys' and spec_home['origin']=='built-in'
assert sys.flags.isolated==1 and sys.flags.ignore_environment==1
argv=tuple(sys.orig_argv)
assert len(argv)==4 and argv[1:3]==('-I','-c')
xoptions=sys_home['_xoptions'];assert native_type(xoptions) is native_dict and all(native_type(k) is str for k in xoptions)
assert 'importtime' not in xoptions
before=(module_kind,sys_home,builtins_home,cache,boot,boot_home,spec_kind,loader,spec,spec_home,importer,initial_present,initial,initial_importing_builtins,tuple(xoptions))
root=Path(sysconfig.get_path('stdlib')).resolve();source_path=root/'importlib'/'_bootstrap.py'
assert stat.S_ISREG(source_path.lstat().st_mode) and not source_path.is_symlink()
assert source_path.resolve().parent==root/'importlib'
source=source_path.read_bytes();ast.parse(source.decode('utf-8'),filename=str(source_path))
after=(native_type(sys),module_storage.__get__(sys,module_kind),module_storage.__get__(builtins,module_kind),sys_home['modules'],cache['_frozen_importlib'],module_storage.__get__(boot,module_kind),boot_home['ModuleSpec'],boot_home['BuiltinImporter'],sys_home['__spec__'],object.__getattribute__(spec,'__dict__'),builtins_home['__import__'],'_initializing' in spec_home,spec_home.get('_initializing',False),globals()['__builtins__'],tuple(sys_home['_xoptions']))
assert all(a is b for a,b in zip(before[:14],after[:14],strict=True)) and before[14]==after[14]
assert cache['sys'] is sys and cache['builtins'] is builtins and sys_home['__loader__'] is spec_home['loader'] is loader
assert spec_home['name']=='sys' and spec_home['origin']=='built-in' and source_path.read_bytes()==source
facts={'isolated':sys.flags.isolated,'ignore_environment':sys.flags.ignore_environment,'fixed_argv_prefix':list(argv[1:3]),'fixed_argv_length':len(argv),'xoption_keys':sorted(xoptions),'importtime_present':False,'native_module_kind_mro_immutable':True,'native_import_kind_name_self':True,'native_cache_original_sys_builtins_frozen':True,'importing_builtins_original':True,'native_original_module_spec_class_mro':True,'spec_original_object_getattribute_no_getattr_initializing_descriptor':True,'initializing_present':initial_present,'initializing_value':initial,'spec_name':'sys','spec_origin':'built-in','original_builtin_importer_spec_loader_join':True,'all_metadata_pointer_joins_before_after_exact':True,'source_file_before_after_exact':True}
print('NATIVE_BOOTSTRAP_SOURCE_DATA '+json.dumps({'python':list(sys.version_info[:3]),'implementation':sys.implementation.name,'machine':platform.machine(),'facts':facts,'source_file':{'original_path':str(source_path),'sha256':hashlib.sha256(source).hexdigest(),'bytes':len(source),'utf8_base64':base64.b64encode(source).decode('ascii')},'limits':'Additional platform bootstrap metadata and source DATA only; no target import/importer call/audit probe/product/scanner/test execution; observations are not native/import/definition effect proof, ARM or phase acceptance'},sort_keys=True))
'''
ast.parse(child)
s=s.replace("HEAD='e9c1083dcebcb079fac68d96f582122b54e0ee4b'","HEAD='728eb914894c75f79c0d9c050ecfb8d3e88b5c27'").replace("TREE='e3645c91ec5fa29f9ca2c4ddc269f28dc6b9c87d'","TREE='e25caceb26b34b9a9eba975dc77f6fa4f8b6ac95'").replace('p5-stdlib3148-typing-input-b3','p5-native-bootstrap-data-a').replace('p5-stdlib3148-typing-input/DIAG-P5-STDLIB3148-TYPING-INPUT-B3','p5-native-bootstrap-data/DIAG-P5-NATIVE-BOOTSTRAP-DATA-A').replace('DIAG-P5-STDLIB3148-TYPING-INPUT-B3','DIAG-P5-NATIVE-BOOTSTRAP-DATA-A')
a=s.index('CHILD = ');z=s.index("compile(CHILD",a);s=s[:a]+'CHILD = '+repr(child)+'\n'+s[z:]
s=s.replace("'scope':'TYPING_ONLY_STDLIB_SOURCE_INPUT_EXTRACTION_NOT_TEST_OR_PURITY_ACCEPTANCE'","'scope':'ADDITIONAL_NATIVE_BOOTSTRAP_METADATA_SOURCE_DATA_ONLY_NOT_EFFECT_PROOF'").replace("'modules':['typing']","'modules':['sys/builtins/frozen-bootstrap metadata','importlib/_bootstrap.py source only']").replace("'target_file':'typing.py'","'target_file':'importlib/_bootstrap.py source + fixed bootstrap metadata'")
a="print((N/'OUTER.stdout.log').read_text(encoding='utf-8')[-3500:])";assert s.count(a)==1;s=s.replace(a,"print('ORIGINAL_STDOUT_ARCHIVED',sha((N/'OUTER.stdout.log').read_bytes()))")
ast.parse(s);p=R/'_wf/codex-01a187fc/run_native_bootstrap_source_DATA_20261117.py';assert not p.exists();p.write_bytes(s.encode('utf-8'));print('RUNNER',sha(p.read_bytes()),'CHILD',sha(child.encode('utf-8')),flush=True)
