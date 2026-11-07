"""Independent read-only immutable Git/AST review. No project imports or shell/test execution."""
from pathlib import Path
from datetime import datetime, timezone
import ast
import copy
import hashlib
import json
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-reconciliation-runtime')
Q=Path('C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/train7-pr142-inherited-repair-v1')
OLD142='cc4451e7e'
NEW142='42d81c91d9976ee83c3349ee8a9e50305a681f0d'
OLD136='ca92efbe1a07511ab1fde8a491534d5e72c6840b'
NEW136='d7831991acc32cd96aef9c5c04cfb45b042df9fd'

def git(*args): return subprocess.check_output(['git',*args],cwd=R)
def raw(rev,path): return git('show',rev+':'+path)
def text(rev,path): return raw(rev,path).decode('utf-8')
def digest(data): return hashlib.sha256(data).hexdigest()
def dumped(node): return ast.dump(node,include_attributes=False)
def module(rev,path): return ast.parse(text(rev,path))
def definitions(tree):
 result={}
 for n in tree.body:
  if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)):
   result[n.name]=n
   if isinstance(n,ast.ClassDef):
    result.update({n.name+'.'+m.name:m for m in n.body if isinstance(m,(ast.FunctionDef,ast.AsyncFunctionDef))})
 return result
def literal(tree,name):
 for n in tree.body:
  if isinstance(n,(ast.AnnAssign,ast.Assign)):
   targets=[n.target] if isinstance(n,ast.AnnAssign) else n.targets
   if any(isinstance(t,ast.Name) and t.id==name for t in targets): return ast.literal_eval(n.value)
 raise AssertionError(name)

review={
 'recorded_utc':datetime.now(timezone.utc).isoformat(),
 'reviewer':'/root/recon_takeover / nonauthor / Root01a187fc / win-naji',
 'claim_before_work':'072ea332bb4e3cdf50d6249c7b59ddb71c0f22e2',
 'grade':'INDEPENDENT_IMMUTABLE_SOURCE_AND_STDLIB_VALUE_REVIEW_ONLY',
 'targets':{'142':NEW142,'142_before':git('rev-parse',OLD142).decode().strip(),'136':NEW136,'136_before':OLD136,'136_actual_dependency142':NEW142},
 'runtime':{'native':0,'Docker':0,'build':0,'merge':0,'source_edits':0,'actual_after_repair_native':'UNRUN'},
 'scope':'Only Root declared TRAIN7 repair delta; inherited code outside this delta is not re-reviewed or upgraded.',
 'checks':{},'boundaries':[], 'findings':[],
}

paths142=git('diff','--name-only',OLD142,NEW142).decode().splitlines()
review['checks']['142_changed_paths']=paths142
products142=[p for p in paths142 if not p.startswith(('tests/','docs/')) and p!='AGENTS.md']
assert products142==['src/trader_domain/brain_specs.py']
old=module(OLD142,products142[0]); new=module(NEW142,products142[0])
newpin=literal(new,'DECIDERS_PROFILE_SHA256')
oldpin=literal(old,'DECIDERS_PROFILE_SHA256')
assert digest(raw(NEW142,'src/trader_safebox/attestd/data/deciders.toml'))==newpin
class PinInverse(ast.NodeTransformer):
 def visit_Constant(self,node):
  return ast.copy_location(ast.Constant(oldpin),node) if node.value==newpin else node
assert dumped(PinInverse().visit(copy.deepcopy(new)))==dumped(old)
review['checks']['142_only_product_change']='Exact original whole brain_specs AST after inverse ONE current actual decider-profile bytes literal.'

pin_rows=[]
for path in ('tests/unit/deploy/test_brain_clock_daemon_relay.py','tests/unit/deploy/test_brain_status_cancel_native.py'):
 oldtree,newtree=module(OLD142,path),module(NEW142,path)
 oldmap,newmap=literal(oldtree,'_PINS'),literal(newtree,'_PINS')
 assert oldmap.keys()==newmap.keys()
 replacements={}
 for name,pin in newmap.items():
  assert digest(raw(NEW142,'deploy/router/'+name))==pin,(path,name)
  if oldmap[name]!=pin:
   replacements[pin]=oldmap[name];pin_rows.append({'test':path,'supplier':'deploy/router/'+name,'new_sha256':pin})
 class Inverse(ast.NodeTransformer):
  def visit_Constant(self,node):
   return ast.copy_location(ast.Constant(replacements[node.value]),node) if isinstance(node.value,str) and node.value in replacements else node
 assert dumped(Inverse().visit(copy.deepcopy(newtree)))==dumped(oldtree),path
assert len(pin_rows)==6
testspec=module(NEW142,'tests/unit/brain/test_specs.py')
assert dumped(PinInverse().visit(copy.deepcopy(testspec)))==dumped(module(OLD142,'tests/unit/brain/test_specs.py'))
review['checks']['eight_pin_only_changes']={'6_supplier_pins':pin_rows,'product_and_oracle_profile_pin':newpin,'supplier_bytes_current':True,'whole_AST_inverse_exact':True}

# These tests already isolate downstream fake Root/Kernel/release DATA. New
# upstream role metadata stays explicit and does not alter their old oracles.
path='tests/unit/deploy/test_image_release_coupling.py'
old_defs=definitions(module(OLD142,path)); new_defs=definitions(module(NEW142,path))
changed=[]
for name,node in old_defs.items():
 assert name in new_defs
 current=copy.deepcopy(new_defs[name])
 if dumped(node)==dumped(current): continue
 decorators=current.decorator_list
 kept=[d for d in decorators if not (isinstance(d,ast.Call) and isinstance(d.func,ast.Attribute) and d.func.attr=='usefixtures' and [ast.literal_eval(a) for a in d.args]==['role_input_data'])]
 assert len(kept)==len(decorators)-1
 current.decorator_list=kept
 assert dumped(current)==dumped(node),name
 changed.append(name)
assert len(changed)==4 and set(new_defs)-set(old_defs)=={'role_input_data'}
review['checks']['role_fixture']={'four_old_functions_and_oracles_exact_after_only_fixture_decorator_inverse':changed,'cases':12,'fixture':'role_input_data explicitly DATA only; enforces vps and actual fake Kernel identity; retirement closed==opened; production _role_live/_require_live_role unchanged'}

# The synthetic reaper was underconstructed; only original constructor default
# is supplied, not a product getattr/default or permission.
path='tests/unit/deploy/test_brain_clock_observer_lifecycle.py'
oldt,newt=module(OLD142,path),module(NEW142,path)
helper=definitions(newt)['_synthetic_reaper']
adds=[n for n in helper.body if isinstance(n,ast.Assign) and len(n.targets)==1 and isinstance(n.targets[0],ast.Attribute) and n.targets[0].attr=='_source_migration' and isinstance(n.value,ast.Constant) and n.value.value is None]
assert len(adds)==1
helper.body.remove(adds[0]);assert dumped(newt)==dumped(oldt)
assert 'self._source_migration: _SourceMigration | None = None' in text(NEW142,'deploy/router/supervisor.py')
review['checks']['reaper']='Whole module inverse exact after ONLY actual original constructor defaultNone in synthetic scheduling fixture; all 2 test oracles exact.'

# Actual shell selectors are reviewed as string values only. Never run dash,
# product Python, helper commands or substituted payload from this probe.
entry=text(NEW142,'deploy/router/entrypoint.sh')
test=text(NEW142,'tests/unit/deploy/test_entrypoint_static.py')
fd=definitions(ast.parse(test))['test_synthetic_actual_dash_fd3_is_fifo_and_child_env_is_clean']
env={}
for node in fd.body:
 if isinstance(node,ast.Assign):
  name=node.targets[0].id if isinstance(node.targets[0],ast.Name) else None
  if name=='key_copy': key_copy=ast.literal_eval(node.value)
assert entry.count(key_copy)==1
first=entry.index('current=${_trader_current}\n')
end=entry.index('VAULT_PAYLOAD\n',first)+len('VAULT_PAYLOAD\n')
selected=entry[first:end]
intended='current=${_trader_current}\nnext=${_trader_next}\nVAULT_PAYLOAD\n'
assert selected!=intended and 'SBOX_KEY_PAYLOAD\n' in selected
assert entry.count('\n'+intended)==1
probe={
 'grade':'EXACT_ORIGINAL_COMMITTED_STRING_SLICE_VALUE_CAUSE_ONLY_NO_SHELL_OR_NATIVE',
 'target':NEW142,'file':'tests/unit/deploy/test_entrypoint_static.py','function':fd.name,'line':fd.lineno,
 'fixture_file_sha256':digest(test.encode()),'actual_entrypoint_sha256':digest(entry.encode()),
 'original_global_first_payload_offset':first,'original_first_line':entry[:first].count('\n')+1,
 'original_selected_bytes':len(selected.encode()),'intended_bytes':len(intended.encode()),
 'selected_sha256':digest(selected.encode()),'intended_sha256':digest(intended.encode()),
 'contains_wrong_SBOX_terminator':True,'contains_unrelated_command_substitutions':'$(' in selected,
 'selected_literal_source_bytes':selected,
 'expected_unique_whole_vps_payload_matches':entry.count('\n'+intended),
 'subject':'Original global .index selects SBOX current first; ending at VPS VAULT_PAYLOAD includes intervening product script. Here-doc data/digest and expansion scope are wrong. No shell was executed.',
 'no_product_or_fixture_edit':True,'native_after':'UNRUN',
}
probe_path=Q/'root-image-fixtures/INDEPENDENT_R1_ORIGINAL_PAYLOAD_SLICE_VALUE_CAUSE.json'
probe_path.write_text(json.dumps(probe,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')
review['findings'].append({'id':'T7-R1','severity':'P1','status':'OPEN','target':NEW142,'file':probe['file'],'function':fd.name,'line':fd.lineno,'finding':'Global payload .index selects the SBOX payload before the VPS payload; new top key-copy repair does not repair this remaining selector. The synthetic fd3 here-doc includes unrelated original product script, so it no longer exercises the intended two-line FIFO payload safely or satisfies its original digest oracle.','cause_grade':probe['grade'],'cause_path':str(probe_path),'cause_sha256':digest(probe_path.read_bytes()),'repair_owner':'Root; reviewer does not edit. Exact unique full VPS payload boundary plus preserved original assertions is the bounded remedy.'})

# The brain forbidden-name gate now ends at its own exact unique closed block
# before key copy and the mandatory external role preparer.
brain_test=definitions(module(NEW142,'tests/unit/deploy/test_brain_image.py'))['test_pid1_builtin_gate_refuses_before_copy_or_external_command']
boundary=ast.literal_eval(next(n.value for n in brain_test.body if isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Name) and n.targets[0].id=='boundary'))
assert entry.count(boundary)==1
brain_end=entry.index(boundary)+len(boundary)
assert brain_end==entry.index(key_copy)+1
assert entry[brain_end:].startswith("unset _trader_current _trader_next\n")
assert brain_end<entry.index('--prepare-role "$ROLE"')
review['checks']['brain28']='Unique complete brain builtin gate boundary ends before original key-copy/role preparer. ROLE=brain excludes SBOX branch; original 28 params/return78/no-output assertions retained. No native shell run by reviewer.'

# Consumer delta is exactly bounded. Everything else in container_checks,
# including network/privilege/secret/runtime/judging guards, remains original.
path='scripts/container_checks.py';oldt,newt=module(OLD136,path),module(NEW136,path)
olddefs,newdefs=definitions(oldt),definitions(newt)
changed136=[name for name,n in olddefs.items() if dumped(n)!=dumped(newdefs[name])]
assert changed136==['_context_baked','_report_context']
assert set(olddefs)==set(newdefs)
oldsource,newsource=literal(oldt,'SOURCE_FILES'),literal(newt,'SOURCE_FILES')
assert newsource==(*oldsource,'deploy/router/safebox_state.py')
oldbaked,newbaked=literal(oldt,'BAKED_FILES'),literal(newt,'BAKED_FILES')
assert newbaked=={**oldbaked,'/usr/local/lib/trader-vps/safebox_state.py':'deploy/router/safebox_state.py'}
review['checks']['136_existing_source_guards_exact']={'only_changed_functions':changed136,'all_other_function_class_AST_exact':True,'old_entire_SOURCE_FILES_exact_prefix':True,'old_v1_first13_exact':newsource[:13]==oldsource[:13],'old_BAKED_mappings_exact':True,'new_source':'deploy/router/safebox_state.py','new_generated_copy':'/opt/sbox-bootstrap/core-builder-subsets.json'}

# Inspect original producer and consumer linkage. Producer bytes in the union
# must be actual142 bytes, not reimplemented/patched to accept a favourable flag.
producer='scripts/deploy/build_image_context.py'
assert raw(NEW136,producer)==raw(NEW142,producer)
for p in ('deploy/router/Dockerfile','deploy/router/.dockerignore','deploy/router/entrypoint.sh','deploy/router/wrappers.sh','deploy/router/supervisor.py','deploy/router/supervisor_image.py','deploy/router/safebox_state.py'):
 assert raw(NEW136,p)==raw(NEW142,p),p
review['checks']['136_actual_dependency_source_exact']={p:digest(raw(NEW136,p)) for p in (producer,'deploy/router/Dockerfile','deploy/router/.dockerignore','deploy/router/safebox_state.py')}

# The ordinary merge may synthesize only the explicitly scoped source/tests
# and coordination files. Every other file is exact one existing parent.
def blobs(rev):
 result={}
 for row in git('ls-tree','-r','--full-tree',rev).decode().splitlines():
  meta,p=row.split('\t',1);result[p]=meta
 return result
a,b,m=blobs(OLD136),blobs(NEW142),blobs(NEW136)
synth=[p for p,v in m.items() if v!=a.get(p) and v!=b.get(p)]
assert set(synth)=={'AGENTS.md','docs/HANDOFF.md','scripts/container_checks.py','tests/unit/deploy/test_container_checks.py'}
review['checks']['136_ordinary_union_synthesized_paths_only']=synth

review['boundaries']=[
 'No new product guard relaxation:142 all products exact except actual decider pin;136 only two closed expected-census functions plus additive source/map constants. Original network, capability, secret, role, parser/duplicate/COPY/oracle checks outside this delta exact.',
 'Declared role fixture does not prove native role owner/permissions; original guards remain in production. All old four function bodies/assertions exact, only explicit fixture decorator added; lease retirement assertion introduced.',
 'Control refusal distinguishes actual fallback prefix failure from audit durable-void failure, with stronger no-write/no-RAM assertions. Admin read names this-process flags exactly; no authority code changed.',
 'Actual context consumer _verified_context verifies held Git inventory/archive/producer bytes, calls original context_files against held source and wheels, and requires whole files==expected plus reread equality. That original producer recomputes CORE_SUBSETS by closed source AST; appended COPY/report census does not trust caller assertion or a generated artifact alone.',
 'Missing core subset test is a real missing-input refusal in original COPY parser; original missing bootstrap/unmeasured COPY controls and full observed==expected census remain. Public fixture artifact bytes are DATA, not image/build/native permission proof.',
 '142 R1 is inherited into136 through exact142 dependency; bounded container census source has zero additional findings, but the integrated batch remains OPEN1 until Root exact fixed142 dependency is qualified.',
]
review['checks']['file_sha256']={
 '142':{p:digest(raw(NEW142,p)) for p in paths142},
 '136':{p:digest(raw(NEW136,p)) for p in ('scripts/container_checks.py','tests/unit/deploy/test_container_checks.py')},
}
review['disposition']='OPEN1_SOURCE (T7-R1);136 bounded census delta SOURCE_CLOSED0 independently, inherited142 R1 still applies to union.'
review['next']='Root exact R1 remedy at immutable new142 head; reviewer qualifies only released delta in same batch and preserves all prior source review evidence. Current after-native remains UNRUN.'
path=Q/'INDEPENDENT_ROOT142_136_SOURCE_REVIEW_RECON_TAKEOVER.json'
path.write_text(json.dumps(review,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')
print(json.dumps({'review':str(path),'sha256':digest(path.read_bytes()),'disposition':review['disposition'],'R1_probe':str(probe_path),'R1_probe_sha256':digest(probe_path.read_bytes()),'native':0},indent=2))
