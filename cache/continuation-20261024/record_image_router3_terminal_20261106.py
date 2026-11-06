from pathlib import Path
import hashlib,json,runpy,subprocess
R=Path('C:/Users/NSDAA/CRYPTO');T=R/'.claude/worktrees/p6-image-input-identity';C=R/'.cache/p6-full-closure/image-input-identity-20261106'
F=C/'increment1-native';label='P6-IMAGE-INPUT-ROUTER3-99D1-20261106'
r=json.loads((F/(label+'-result.json')).read_text(encoding='utf-8'))
assert r['qualified'] is True and r['head']=='99d1e6f669a00bf4b114d400ed9cbb3bc893863e'
assert r['file_count']==2354 and r['archive_sha256']=='31375fe79ab7b80a022685d46645f1e4d7837d7664006da4f1db2399e2b596ff'
assert r['log_sha256']==hashlib.sha256((F/(label+'.log')).read_bytes()).hexdigest()=='9facb161c5432e39fcd90668dce5c64640362e8d253099e2ff51b58f36604efe'
assert r['before']==r['after']==[] and r['summary']['steps']['pytest-A']['report']['outcomes']=={'passed':3}
owned=subprocess.check_output(['docker','ps','-aq','--filter','label=trader.linux-gate.label='+label],encoding='utf-8').strip();assert owned==''
p=C/'INCREMENT1_NATIVE_TERMINAL.json';p.write_text(json.dumps({'state':'QUALIFIED_FOCUSED_SOURCE_ROUTER3_ONLY','result':r,'owned_containers_observed_after':owned,'early_host_failure':'NATIVE_PREFLIGHT_EARLY_FAILURE.json preserved; firstinvocationstoppedbeforeDocker becausefreezenotcomplete. Thenactualfreezecompleted/firstnative3executed, no testreplay.','limits':'Typedcontext/wheel/bootstrap provenance andnativefilecensus remainOPEN; currentV1 manifest notfullIMAGEproof/no goal/phaseacceptance.'},indent=2)+'\n',encoding='utf-8');pin=hashlib.sha256(p.read_bytes()).hexdigest()
extra=(' FIRSTnew2+changedmanifest1 actualX863PASS raw9facb161c5432e39fcd90668dce5c64640362e8d253099e2ff51b58f36604efe onactual99d1e6f669a00bf4b114d400ed9cbb3bc893863e/full2354GitZIP31375fe7/sourceHEAD-map-physicalZIP-imageheld/Py3.14.8/no skip-deselect-fail; actualownDockerlabel AFTERempty, originalrunnercleanup. Terminal'+pin+'. Nativefrozen3-only controls current20source/20COPY aliases, no wholeoldcohortreplay orcontext/wheel/nativeIMAGEacceptance. EarlyRootorchestrationrunnerinvokedbeforefreezecompletion STOPPED beforeDocker/manifestabsent, originalfailurepreserved; actualfreezecompleted thenFIRSTnative3only. Source/sourceguard/selector/budget unchanged, no retrytohideRED. NextstrictV2context+artifactprovenance implementation, fullgoalstillWIP.')
helper=runpy.run_path(str(R/'.cache/continuation-20261024/record_terminal_20261105.py'),run_name='helpers')
def changes(tree):
    s=(tree/'docs/HANDOFF.md').read_text(encoding='utf-8');out=[]
    for pref in ['- **P6 full image input identity CURRENT','| P6 full image input identity |']:
        line=next(x for x in s.splitlines() if x.startswith(pref));line=line[:-2]+extra+' |' if line.endswith(' |') else line+extra;out.append((pref,line))
    return out
summary='- ROOT فحوص إصلاح قوائم الصورة الثلاثة نجحت فعليًا على Linux x86. هذا يؤكد تغطية الملفات ومواضع النسخ فقط؛ ربط المكتبات والحزمة بالمصدر والتحقق الأصلي للصورة ما زال مفتوحًا. الاستيراد وحفظ الأوامر وفحص الراوتر مستمرة، ولا إغلاق كامل لـ٥ و٦.'
branch=helper['update'](T,'99d1e6f669a00bf4b114d400ed9cbb3bc893863e','docs: record first native image router-input checks without whole-image acceptance',changes(T),summary,cleanup_root_summaries=True)
head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=R,encoding='utf-8').strip();main=helper['update'](R,head,'docs: reconcile bounded image input native pass and remaining provenance work',changes(R),summary,cleanup_root_summaries=True)
(C/'INCREMENT1_TERMINAL_COMMITS.json').write_text(json.dumps({'branch':branch,'main':main,'terminal_sha256':pin})+'\n',encoding='utf-8')
