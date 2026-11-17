"""Bounded R4 runtime metadata derivation and primitive parser proof only."""
from pathlib import Path
import ast
import difflib
import hashlib
import json
R=Path(r"\\?\C:\Users\NSDAA\CRYPTO")
E=Path(__file__).parent
OLD=E.parent.parent/"runtime-one-preparation-v1"
sha=lambda x:hashlib.sha256(x).hexdigest()
def save(name,obj):
 p=E/name
 assert not p.exists(),p
 p.write_text(json.dumps(obj,indent=2)+"\n",encoding="utf-8")
 return {"path":str(p),"sha256":sha(p.read_bytes())}
def node_map(raw):
 return {n.name:ast.dump(n,include_attributes=False) for n in ast.parse(raw).body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))}
def replace(raw,changes):
 text=raw.decode("utf-8")
 for a,b in changes:
  assert text.count(a)>=1,a
  text=text.replace(a,b)
 reversed_text=text
 for a,b in reversed(changes):
  assert reversed_text.count(b)>=1,b
  reversed_text=reversed_text.replace(b,a)
 assert reversed_text.encode("utf-8")==raw
 return text.encode("utf-8")
changes=[
 ("p5-candle-observer-r3-healthy1","p5-candle-observer-r4-healthy1"),
 ("DIAG-P5-CANDLE-OBSERVER-R3-HEALTHY1-A","DIAG-P5-CANDLE-OBSERVER-R4-HEALTHY1-A"),
 ("'fd2c2f9e9d2e72e7224a8021f2f274b46160b50d3d56ce5bc17ea7e77497f8d9'","'24f5528f42e64967fa2f2acfefd8ecc728342b743bc71a754c75367934ddc89d'"),
 ("INTEGRATION['after_sha256']=='24f5528f42e64967fa2f2acfefd8ecc728342b743bc71a754c75367934ddc89d'","INTEGRATION['after_sha256']=='97493cba4df6f3046a159c0b51c40a4ffade58bbb4ab12cbadfcea6d1e16b200'"),
 ("3ed00c2cc254c7a4823e3f813a8fc806873429e621b5a4c280985dab32af07e0","5520dd9f2971c801fe2fa5a863a59ea91e3699b6701915bb879a3a092bcd10e9"),
 ("b6abbf59803eca3e44edf77b1638c85152c6fd7a01b71d1746c4e13e7c1b54e2","e6607c25759e36c5898c03fd61bd642f01fae01a3971b2bc4012152df035489e"),
 ("ab3b993b150f8f42ab9f127855d8a100a432858028b123582cad266d6630ddaa","a6504899f41e141197b90b086154e73751a941205bab4e74bdc8b1185e4f622a"),
]
# Sequential before/after literals overlap; invert using the exact original line instead.
runner_old=(OLD/"run_candle_observer_r3_healthy1.py").read_bytes()
assert sha(runner_old)=="c2a334a7e94c36709ccbf63d5888cd75b650db7bdf7b43bd7f1f474e14321294"
text=runner_old.decode("utf-8")
for a,b in changes:
 assert text.count(a)==1 or a.startswith("p5-") or a.startswith("DIAG-"),(a,text.count(a))
 text=text.replace(a,b)
runner=text.encode("utf-8")
assert node_map(runner_old)==node_map(runner)
# Explicit whole inverse uses one original before/after assertion block.
old_block="assert INTEGRATION['before_sha256']=='fd2c2f9e9d2e72e7224a8021f2f274b46160b50d3d56ce5bc17ea7e77497f8d9'\nassert INTEGRATION['after_sha256']=='24f5528f42e64967fa2f2acfefd8ecc728342b743bc71a754c75367934ddc89d'"
new_block="assert INTEGRATION['before_sha256']=='24f5528f42e64967fa2f2acfefd8ecc728342b743bc71a754c75367934ddc89d'\nassert INTEGRATION['after_sha256']=='97493cba4df6f3046a159c0b51c40a4ffade58bbb4ab12cbadfcea6d1e16b200'"
rev=text.replace(new_block,old_block)
for a,b in reversed(changes):
 if a.startswith("'fd2") or a.startswith("INTEGRATION['after_sha256']"):continue
 rev=rev.replace(b,a)
assert rev.encode("utf-8")==runner_old
archive_old=(OLD/"archive_candle_observer_r3_healthy1.py").read_bytes()
assert sha(archive_old)=="276e1234f48d58503e59b3f45863d6c8589c36ae20f88e9da32d7eed73df7ee6"
a=archive_old.decode("utf-8")
for left,right in changes[:2]:a=a.replace(left,right)
start=a.index("# Only literal repr")
stop=a.index("# Compile-only frozen source")
old_parser=a[start:stop]
parser=r"""# Only explicit post-cleanup diagnostic lines are decoded; no assertion repr fallback.
def valid(row):
 return (type(row) is tuple and len(row)==4 and type(row[0]) is str and len(row[0])<=256
  and type(row[1]) is int and row[1]>=0 and type(row[2]) is tuple and len(row[2])<=8
  and all(type(x) is str and len(x)<=512 for x in row[2])
  and (row[3] is None or (type(row[3]) is tuple and len(row[3])==2
   and all(type(x) is int and x>=0 for x in row[3]))))

def parse_rows(line):
 marker='CANDLE_HISTORY_RAISE_ROWS '
 assert line.startswith(marker) and len(line)<=262144
 parsed=ast.literal_eval(line[len(marker):])
 assert type(parsed) is list and len(parsed)<=32
 assert all(valid(row) for row in parsed)
 return parsed

rows=[];errors=[];markers=0;overflow=False
for line_number,line in enumerate(log.splitlines(),1):
 if not line.startswith('CANDLE_HISTORY_RAISE_ROWS '):continue
 markers+=1
 try:
  parsed=parse_rows(line)
  for row in parsed:
   if len(rows)>=32:
    overflow=True;break
   rows.append({'log_line':line_number,'qualname':row[0],'raise_offset':row[1],'args':list(row[2]),'last_branch':None if row[3] is None else list(row[3])})
 except (SyntaxError,ValueError,TypeError,AssertionError) as error:
  if len(errors)<32:errors.append({'log_line':line_number,'error_type':type(error).__name__})
"""
a=a[:start]+parser+a[stop:]
a=a.replace("'bounded_parse_errors':errors,", "'bounded_parse_errors':errors,'explicit_marker_lines':markers,'rows_overflow':overflow,")
a=a.replace("First occurrence has no earlier branch. Only subsequent same Code occurrence may supply last branch; missing or truncated rows stay unknown.","Explicit post-cleanup rows only. First occurrence has no earlier branch. Only subsequent same Code occurrence may supply last branch; absent/invalid/overflowed rows stay unknown.")
archive=a.encode("utf-8")
rev=a.replace(parser,old_parser).replace("'bounded_parse_errors':errors,'explicit_marker_lines':markers,'rows_overflow':overflow,", "'bounded_parse_errors':errors,")
rev=rev.replace("Explicit post-cleanup rows only. First occurrence has no earlier branch. Only subsequent same Code occurrence may supply last branch; absent/invalid/overflowed rows stay unknown.","First occurrence has no earlier branch. Only subsequent same Code occurrence may supply last branch; missing or truncated rows stay unknown.")
for left,right in reversed(changes[:2]):rev=rev.replace(right,left)
assert rev.encode("utf-8")==archive_old
# Preserve original artifact, source identity, cleanup, and compile-only mapping algorithm exactly.
oldmap,newmap=node_map(archive_old),node_map(archive)
assert oldmap['valid']==newmap['valid']
for raw in (runner,archive):compile(raw,"metadata_preparation_only","exec",dont_inherit=True)
# Test only the standalone parser on synthetic primitive strings. No product or file execution.
pure=ast.parse(parser)
functions=ast.Module(body=[n for n in pure.body if isinstance(n,ast.FunctionDef)],type_ignores=[])
ns={'ast':ast};exec(compile(functions,'synthetic_parser_only','exec'),ns)
row=('scope.context',2674,('PAPER_CONTRACT_ORIGINAL_SOURCE_REQUIRED',),(2500,2674))
assert ns['parse_rows']('CANDLE_HISTORY_RAISE_ROWS '+repr([row]*32))==[row]*32
for bad in ['CANDLE_HISTORY_RAISE_ROWS '+repr([row]*33),'CANDLE_HISTORY_RAISE_ROWS [__import__("os")]', 'E assert '+repr([row]), 'CANDLE_HISTORY_RAISE_ROWS [...]']:
 try:ns['parse_rows'](bad)
 except (SyntaxError,ValueError,TypeError,AssertionError):pass
 else:raise AssertionError('invalid primitive accepted')
receipt=R/'.cache/claude-85437152/p5-primary-receiver/root-takeover-20261113/candle-observer-r4-test1-integration-20261117-v1/SOURCE_INTEGRATION.json'
rr=receipt.read_bytes();assert sha(rr)=='1ae9801fef989bd59d360fd2cdd3752583ed3eb20c1b7835907cb8c90e4d4105'
x=json.loads(rr);assert x['source_head']=='2699135acb8d87adbea002dcaac759a7df9e771b' and x['source_tree']=='096ca1117d182c727b72c7165afd22da66ec2f2a'
assert x['static2112_map_sha256']=='3e8cf62d77ddfffdc79bf7c7cb821c42c60952391c4838e6c8eedd02232a3cd1'
for name,data in [('run_candle_observer_r4_healthy1.py',runner),('archive_candle_observer_r4_healthy1.py',archive)]:
 p=E/name;assert not p.exists();p.write_bytes(data)
 old=runner_old if name.startswith('run_') else archive_old
 patch=E/(name+'.patch');patch.write_text(''.join(difflib.unified_diff(old.decode('utf-8').splitlines(True),data.decode('utf-8').splitlines(True),fromfile='a/R3',tofile='b/R4')),encoding='utf-8',newline='\n')
proof=save('RUNTIME_DERIVATION_PROOF.json',{'status':'PREPARATION_SOURCE_ONLY_NO_RUNTIME_YET','runner_whole_RAW_inverse':True,'runner_functions_AST_exact':True,'runner_changes':'exact source/review/type pins plus unique label/path only','archive_whole_RAW_inverse':True,'archive_changes':'unique label/path; parse explicit bounded list diagnostic rather than abbreviated assertion repr; result fields/limit note','parser_standalone_synthetic_32_rows':True,'invalid_over32/expression/ellipsis/source_echo':'refused','artifact_identity_and_cleanup':'original unchanged bodies; no dependent qualification after metadata failure','source_head':x['source_head'],'source_tree':x['source_tree'],'integration_receipt_sha256':sha(rr),'runtime':'UNRUN'})
prep=save('PREPARATION_R4.json',{'status':'SOURCE_PREPARATION_COMPLETE_FOR_ROOT_AUTHORIZED_ONE_EXECUTION','runner':{'path':str(E/'run_candle_observer_r4_healthy1.py'),'sha256':sha(runner)},'archive':{'path':str(E/'archive_candle_observer_r4_healthy1.py'),'sha256':sha(archive)},'proof':proof,'integration_receipt':{'path':str(receipt),'sha256':sha(rr)},'label':'DIAG-P5-CANDLE-OBSERVER-R4-HEALTHY1-A','expected_cases':1,'request':0,'old_runtime':'a1afb668ab9db808faa187a49142606d57db01b7d221266b0fa7f58ecad385c6 preserved','old_limit':'a8c173faff27db9d98bd30afdfad38292f2cc36d64729ad2b50f06fd47e113e1 preserved','runtime':'UNRUN'})
print(json.dumps({'preparation':prep,'runner':sha(runner),'archive':sha(archive),'proof':proof},indent=2))
