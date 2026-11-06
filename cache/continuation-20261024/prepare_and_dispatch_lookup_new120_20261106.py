from pathlib import Path
import hashlib
import json
import os
import runpy
import subprocess
import sys
import zipfile

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-attestd-runkinds'
P=R/'.cache/p6-full-closure/p6-account-control-H2-20261105/logout-producer'
T=P/'implementation/root/lookup29-integrated-v4'
F=R/'.cache/continuation-20261024/linux-archives/P6-LOOKUP-METADATA-7B556-20261106'
A=T/'native-preparation/committed7b556';assert not A.exists();A.mkdir(parents=True)
def sha(b):return hashlib.sha256(b).hexdigest()
m=json.loads((F/'manifest.json').read_text(encoding='utf-8'))
assert m['head']=='7b556bdb76c3df944caf4adb5061fd8951b02677' and len(m['files'])==2309
assert sha((F/'source.zip').read_bytes())==m['archive_sha256']=='24f9353ff3d810db3db7c62ff5065c32a3a545d26dc6d36a4ab4c820bd211ed1'
blobs={}
for raw in subprocess.check_output(['git','ls-tree','-rz',m['head']],cwd=W).split(b'\0'):
 if not raw:continue
 fields,name=raw.split(b'\t',1);mode,kind,oid=fields.decode('ascii').split()
 assert kind=='blob' and mode in {'100644','100755'}
 blobs[name.decode('utf-8')]={'mode':mode,'oid':oid}
with zipfile.ZipFile(F/'source.zip') as z:
 assert z.comment.decode('ascii')==m['head']
 assert {i.filename for i in z.infolist() if not i.is_dir()}==set(blobs)==set(m['files'])
 for name,data in blobs.items():
  payload=z.read(name)
  assert hashlib.sha1(b'blob '+str(len(payload)).encode('ascii')+b'\0'+payload).hexdigest()==data['oid']
  assert sha(payload)==m['files'][name]==sha((F/'source'/name).read_bytes())
  dest=A/'source'/name;dest.parent.mkdir(parents=True,exist_ok=True)
  os.link(F/'source'/name,dest)
os.link(F/'source.zip',A/'frozen.zip')
native={**m,'file_count':2309,'all_git_blobs_match':True,
 'source_basis':'EXACT_COMMITTED_GIT_7b556_FULL2309_NO_OVERLAYS_OR_OMISSIONS',
 'format_translation_only':True,'original_manifest_sha256':sha((F/'manifest.json').read_bytes())}
(A/'manifest.json').write_text(json.dumps(native,indent=2)+'\n',encoding='utf-8')
(A/'ORIGINAL_GIT_BLOBS.json').write_text(json.dumps(blobs,indent=2)+'\n',encoding='utf-8')
selectors=(T/'NEW_ORDINARY_SELECTORS.txt').read_text(encoding='utf-8').splitlines()
assert len(selectors)==53 and all(s.startswith('tests/') and '::' in s for s in selectors)
assert sha((T/'NEW_ORDINARY_AST_PREFLIGHT.json').read_bytes())=='26b1d0717d262d218d52c0e1a553547ca8f31d5ab4ea55b4ec937de5ee6e10e8'
api=runpy.run_path(str(R/'.cache/continuation-20261024/record_terminal_20261105.py'))
lines=(R/'docs/HANDOFF.md').read_text(encoding='utf-8').splitlines()
prefix='- **P6 genuine HUMAN account LOGOUT/REMOVE producer CURRENT'
status=next(x for x in lines if x.startswith(prefix)).split(':** ',1)[1]
status=status.replace('NEXT frozenmetadata newordinary+RootFS cases,',
 'FIRSTnewordinary53functionscopes/literal120cases(AST26b1) scheduledX86B P6-LOOKUP-NEW120-7B556-X86 onexactcommitted2309/ZIP24f9353/allGitblobsverified; no220oldtest/reusedGREEN replay. Root29explicitFS cases separateUNRUN. NEXT actualordinaryresult/RootFS cases,')
assert 'scheduledX86B' in status
image=(
 'Root/UID artifact-build claim only, actual source7b556 Git2309/ZIP24f9353/inventory19f4cfb3; Sourcebuildere945/Docker8281 already20router26output, boundedold4ARMfixturee366 retainedhistorical/no rerun. '
 'Actual4ARMwheelbytes RECOVERED canonical.cache/p6-full-closure/offline-wheels/aarch64/wheels: cffi58acb8ab/crypto87e9ce85/pycparserb7274141/ws c63ff5a2 exactlylock354351; no downloads/rebuild/reinstall. '
 'UID CLAIMED official immutable build_image_context CLI after023ec004 preflight to image-context-v1/actual-arm-context-7b556-metadata32, expected26outputs; metadataRootsourcechanged makescontextregeneration necessary, notoldfixturetestreplay. '
 'No actualimageinstall/containerfactory/nativeARM/runtime/releaseapproval fromcontextgeneration. Claude owns fullchecker31 andclockprobe/rootpolicy/WHOLEimagecontext29; Rootdoesnoteditreleasedpaths. '
 'Imageaudit600528 mixeddirtysourceheaderpreservedhistoricalUNQUALIFIED; correctionaa94 +9bdfa bindall19 actual7b556Git+freezeinventory, existing7source/8bakedbindinggaps remainClaude31 scope. '
 'Actualfullfactory/RootUID/nativeClock/mounts/approvedCLI/release/deploy/fullP6 remainOPEN.')
replacements=[
 (prefix,prefix+' (Root01a187fc / win-naji; PR48DRAFT):** '+status),
 ('| P6 genuine HUMAN LOGOUT/REMOVE producer |','| P6 genuine HUMAN LOGOUT/REMOVE producer | Root01a187fc / E11Core14 / UID12 / p6Root3 / Rootserialized4 / win-naji | '+status+' |'),
 ('- **P6 Root account-operator IMAGE context CLAIM','- **P6 Root account-operator IMAGE context CLAIM (Root01a187fc / UID artifact build / win-naji):** '+image),
 ('| P6 Root account-operator IMAGE context |','| P6 Root account-operator IMAGE context | Root01a187fc / UID artifact build / win-naji | '+image+' |')]
for pfx in ['- **P5 E17 async native-job / financial facade goals CLAIM','| P5 E17 async financial publication ownership |']:
 old=next(x for x in lines if x.startswith(pfx))
 new=old.replace('imageheld/ownCIDbeforeafterempty',
 'imageheld/sourceidentitybeforeafterempty; CORRECTIONbeforeafterareSOURCEhashlists, notseparateCIDcleanupreceipt')
 assert new!=old
 replacements.append((pfx,new))
clp='| P6 full image input identity |';old=next(x for x in lines if x.startswith(clp))
new=old.replace('RESERVED AFTER Root publishes current operator/context parent.',
 'SOURCE_STACKING_RELEASED Root303493+5b986cf REACK; publishedoperator/context parent60ab andnewmetadata source7b556 available, notwaitingforparentacceptance. Root/UID nowbuildreal26filecontextfrom7b556+actual4retainedARMwheels forreuse; CLIbuildnotfullphaseacceptance.')
assert new!=old;replacements.append((clp,new))
records={}
for work in [W,R]:
 records[str(work)]=api['update'](work,api['checked'](work,'git','rev-parse','HEAD'),
  'docs: dispatch only new lookup cases and recover approved ARM context inputs',replacements,
  '- ROOT حُفظ مصدر الاسترجاع7b556، وجُهّز تشغيل120 حالة جديدة فقط. استُعيدت حزمARM الأربع الأصلية ببصماتها لتوليد سياق26 ملفًا من المصدر الحالي؛ لا حاجة لتنزيل أو إعادة بناء الحزم. صُحح وصف إيصالB7: القائمتان الفارغتان لهوية المصدر وليستا دليلًا مستقلًا لتنظيف الحاوية. لا قبول أو نشر نهائي بعد.',cleanup_root_summaries=True)
(T/'NEW120_AND_REAL_CONTEXT_DISPATCH_CLAIM.json').write_text(json.dumps(records,indent=2)+'\n',encoding='utf-8')
label='P6-LOOKUP-NEW120-7B556-X86'
subprocess.run([sys.executable,'-I','-B',str(R/'.cache/p6-full-closure/frozen_native.py'),
 'pytest',str(A),label,'B',*selectors],cwd=R,check=True)
result=json.loads((A/(label+'-result.json')).read_text(encoding='utf-8'))
actual=result['summary']['steps']['pytest-B']['report']['outcomes']
assert actual=={'passed':120} and result['qualified'] is True,actual
(A/'ROOT_EXACT120_QUALIFICATION.json').write_text(json.dumps({'state':'BOUNDED_NEW120_ONLY_PASS',
 'head':m['head'],'outcomes':actual,'old220_tests_not_replayed':True,
 'phase_accepted':False,'log_sha256':result['log_sha256']},indent=2)+'\n',encoding='utf-8')
