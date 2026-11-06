from pathlib import Path
import ast
import hashlib
import json
import runpy
import subprocess
import tarfile

ROOT = Path('C:/Users/NSDAA/CRYPTO')
CASE = ROOT / '.cache/p6-full-closure/sbox-role-installed-cohort-20261106'
def sha(data):
    return hashlib.sha256(data).hexdigest()
def save(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False)+'\n', encoding='utf-8')
    return sha(path.read_bytes())

ack = ROOT / '.cache/p6-full-closure/p6-safebox-vault-production-binding-20261105/authenticated-init-producer-audit-20261106/ROOT_IMPORT_LEGACY_SOURCE_ACK.json'
old = ack.read_bytes()
assert sha(old) == 'a35346216ea79930749632b5eb0f6a28dc93358f6a5bb03ef0c2a1564d5ed410'
value = json.loads(old)
assert len(value['exact_paths']) == 20
value['exact_paths'].append('src/trader_safebox/gate/server.py')
value['source_lease_extension'] += ' Root exact21st server.py: start_root_maintenance must bind optional exact native ImportOwner through closed import handler; default empty table and original socket/Root owner/native admission/cleanup guards preserved. No arbitrary handler callback or private _handler bypass. Role WHOLEtest temporarily held in import branch while p6 successor repairs original PR131 native fixture, then ordinary integration preserving callback WIP0cb91.'
backup = ack.with_name('ROOT_IMPORT_LEGACY_SOURCE_ACK.before_a3534621.json')
assert not backup.exists() or backup.read_bytes() == old
backup.write_bytes(old)
assert ack.read_bytes() == old
ack_sha = save(ack, value)

tree = ROOT / '.claude/worktrees/p6-sbox-role-bootstrap'
source = (tree/'deploy/router/supervisor_image.py').read_bytes()
module = ast.parse(source.decode('utf-8'))
nodes = {n.name:n for n in module.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))}
maxenv = next(n.value for n in module.body if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id=='MAX_ENV')
assert ast.dump(maxenv) == ast.dump(ast.parse('1024*1024', mode='eval').body)
assert 'MAX_ENV' in {n.id for n in ast.walk(nodes['_regular']) if isinstance(n,ast.Name)}
assert 'MAX_META' not in {n.id for n in ast.walk(nodes['_regular']) if isinstance(n,ast.Name)}
calls = [n.func.id for n in ast.walk(nodes['_serve_sbox']) if isinstance(n,ast.Call) and isinstance(n.func,ast.Name)]
assert '_sbox_program' in calls
v2 = CASE/'native-driver-v2/P6-SBOX-INSTALLED-9D6-X86-COMPONENT-V2'
result = json.loads((v2/'result.json').read_text(encoding='utf-8'))
archive = v2/'retained/retained-role-metadata.tar'
assert sha(archive.read_bytes()) == '73b045145fc0f3a71bea5207b175fb5968023b3a55572e3cc6891be32e193084'
with tarfile.open(archive) as tar:
    members = [{'name':m.name,'uid':m.uid,'gid':m.gid,'mode':oct(m.mode),'directory':m.isdir()} for m in tar.getmembers()]
assert any(m['name'].rstrip('/').endswith('sbox-local') and m['uid']==1010 and m['mode']=='0o700' for m in members)
audit = {
    'status':'ACTUAL_FRONTIER_SOURCE_QUALIFIED_NOT_UNIQUE_CAUSE',
    'source_head':subprocess.check_output(['git','rev-parse','HEAD'],cwd=tree,encoding='utf-8').strip(),
    'supervisor_image_sha256':sha(source),
    'v2_result':result,
    'retained_members_metadata_only':members,
    'frontier':'Actual sbox-local UID1010/mode0700 was created after _sbox_program returned; installed source census therefore passed. Failure remains key intake/bootstrap or retirement, no unique FD3 reader identity observed.',
    'correction':'Root provisional MAX_META64KiB reader diagnosis was wrong and retracted before any Role product/test edit. Actual _regular uses MAX_ENV1024*1024; package files fit. No limit changes authorized.',
    'probe_raw_sha256':'3df81dff89c049eed71b860d5d9643ef9e133483ad1f527419a960aef4554327',
    'probe_scope':'Actual ordinary UID1000 Python3.14.8 confirms sameFD dup2(3,3,True) preserves CLOEXEC and explicit set_inheritable fixes exec survival; ABOVE3 already survives. General fixture bug proved, original Role run reader number remains UNKNOWN.',
    'fixture_additional_finding':'Old init body is not canonical, rejected by conn.decode_request canonical!=data before unavailable-handler oracle. Same fields sorted canonical body required, no new init authority.',
    'phase_or_role_or_image_accepted':False,
}
audit_sha = save(CASE/'ACTUAL_V2_FRONTIER_ROOT_AUDIT.json', audit)

helper = runpy.run_path(str(ROOT/'.cache/continuation-20261024/record_terminal_20261105.py'),run_name='helpers')
head = subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,encoding='utf-8').strip()
s = (ROOT/'docs/HANDOFF.md').read_text(encoding='utf-8')
role_extra = (' Root actualinstalledX86V2 TERMINAL_RED e088dec19d1874b84fd6530417471011591ab14277efe86cb66c7578f92ed219, originaldeadline/notimeout/source-image-CIDheld. Actualretainedtar73b045 sbox-local1010:700 proves _sbox_program completed; sourcecensusPASSED, failure remains keyintake/bootstrap/retirementUNKNOWN. Root false64KiB reader hypothesis RETRACTED before anysourceedit: _regular usesMAX_ENV1MiB; no size/reader waiver. Frontier audit '+audit_sha+'. OrdinaryUID1000nativeFDprobe3df81dff confirms SAME3 dup2 leavesCLOEXEC and explicitset_inheritable restoresactualexecFIFO; originalRole readernumberUNKNOWN. Root exactONEfile temporaryclaim to p6_parent successor ON EXISTING PR131cf30: WHOLEtests/unit/deploy/test_safebox_role.py, explicitFD3inheritance+validcanonicalinit body (currentbodyrejectedbeforehandler), old18assertions/nativeguards/budgets held. UID holds samefileonimport branch, callbackWIP0cb91 preserved; ordinary integrate afterready/reviewed sourcecommit. No newRole productfiles/branches, no native rerun before sourceIR. P6 agentactuallyresumed/running; source/static/freeze/RootIR then necessaryfailedmanualonly. ActualprivRole/ARM/image/factory/fullgates/mainmerge/release/deploy remainOPEN.')
import_extra = (' CurrentUID sourceWIP0cb91 explicitlyINCOMPLETE/UNRUN. ACTUALbindingfrontier: Listener.start_root_maintenance overwrites handler withserve_root({}); no import ingress until repaired. Root BEFOREsource extends exact21stpath src/trader_safebox/gate/server.py with optional exactnativeImportOwner/closedimporthandler/defaultempty/nativeowner-admission-cleanupguards exact; no arbitrarycallback/privatehandlerbypass. UpdatedACK '+ack_sha+' (old20patha353 bytespreserved). WHOLERolefixture temporarily heldfororiginalPR131 p6fix, other20importpaths active. No init/slot/restore/phaseapproval.')
replacements=[]
for prefix,extra in [('- **P6 actual sbox role bootstrap CURRENT',role_extra),('| P6 actual sbox role bootstrap |',role_extra),('- **P6 SI9 authenticated initialization and recovery CURRENT',import_extra),('| P6 SI9 authenticated initialization and recovery |',import_extra)]:
    lines=[line for line in s.splitlines() if line.startswith(prefix)]
    assert len(lines)==1
    line=lines[0]
    if prefix.startswith('|'):
        assert line.endswith(' |')
        line=line[:-2]+extra+' |'
    else:
        line+=extra
    replacements.append((prefix,line))
newhead=helper['update'](ROOT,head,'docs: preserve installed role RED and claim precise FD and import binding repairs',replacements,
    '- ROOT تشغيل الخزنة الفعلي الثاني توقف عند البدء؛ تحقق الحزمة نجح، وسبب التوقف المحدد لم يثبت. ثبت خلل وراثة قناة المفتاح في fixture، وإصلاحه جارٍ؛ ربط الاستيراد يحتاج تمرير المالك عبر مسار البدء الحقيقي. حفظ الأوامر مستمر، ولا إغلاق أو نشر نهائي.',cleanup_root_summaries=True)
save(CASE/'ROOT_FRONTIER_CLAIMS_RECORD.json',{'main':newhead,'ack_sha256':ack_sha,'audit_sha256':audit_sha})
