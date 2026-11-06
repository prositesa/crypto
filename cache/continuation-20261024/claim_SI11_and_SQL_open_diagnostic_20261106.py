from pathlib import Path
import hashlib
import json
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO');P=R/'.cache/p6-full-closure/p6-account-control-H2-20261105/logout-producer'
path=R/'docs/HANDOFF.md';old=path.read_bytes();lines=old.decode('utf-8').splitlines()
def checked(*args):return subprocess.check_output(args,cwd=R,text=True,encoding='utf-8').strip()
head=checked('git','rev-parse','HEAD');assert not checked('git','status','--porcelain')
si=json.loads((P/'SI11_CURRENT_SOURCE_COMPATIBILITY_PREFLIGHT.json').read_text(encoding='utf-8'))
assert len(si['minimum_root_claim']['paths'])==18
for name,wanted in si['plan_pins'].items():
 if name!='docs/spec/readme-answers.md':assert hashlib.sha256((R/name).read_bytes()).hexdigest()==wanted
si_status=('BEFOREcachedsourceedits Root/E11 author CLAIMS18 exactpaths from SI11_CURRENT_SOURCE_COMPATIBILITY_PREFLIGHT.json SHAdac92a9b77fddef3cf235cd8a64ba59357c2a9360a21d5c873e51aa51a1779e8; SI7298/Phase17plan6f25/precedenceebf5 verified, currentreadme includesNOlaptoppower9b139. '
 'GoalONLYpreservedSI11purevocabulary prerequisiteforSI12/full5/6, notPhase20/SI22activation. Plannedbranchcodex/p5-si11-model-integration whenRootadopts; originalcanonicalownscoord/cache/memory. '
 'Reuse15candidatefilesBYTEEXACT packet27915e87; adapt currentrelease_model5cb70 ADDITIVELY +WHOLESIreleasevocabularytest +WHOLEexistingDomainreleaseguardcontrols. Nevercopyoldfa9overcurrentFN31facts/progress/G1-G8/rollback/lva/resume; allcurrentAPIs/old7activationstates/functions/asserts preserved, explicitnarrowguardrejectsnewSIstatesasactivationprogress. '
 'Other16targetpaths absent; Phase20boardPAUSED/oldPR34branchuntouched, no activefileclaimfound. Only18listedpaths, no SafeBox/locks/pyproject/grants/MANIFEST unlessnewproof+lease. '
 'Cacheproposalonly E11authors, Rootsoleadopter, nonauthorbatchreview/currentstatics/changednativecases+affectedarchitecture/currentwholegate+verifiedmerge required. Old327/native72 andbroadRED1563P1F historical, no duplicatefocusedGREEN/missingAPIbaseline. EffectiveownershipamendmentsSI11addsnotreplacesFN31/SI22later; SOURCEUNRUN/notprereqaccepted.')
sql_status=('BEFOREcachedsourceedits Root/UID author CLAIMS ONEWHOLE tests/unit/service/test_admin_composition.py ONLY forDIAGNOSTIC_UNQUALIFIED overlay onactualPR48source6215 (sameSQLfixtureas60ab/74c). '
 'OriginalofficialARM52=51P1F24c1/strictremovedtrue preserved; targetonly test_real_sqlite_failure_in_safety_factory_keeps_held_health_without_healing_or_ipc[open]. '
 'Plan10ed46d802e074530b57666e55c4c90b43c193ad46f26bbddc85114c689ff8fd/diagnosis553e: originalfactory returnsHELD beforeintendedopenSQL, exactcaughtclassUNKNOWN. Addfunction-localbounded32safe exception/stage events aroundEXACToriginalfactorycall only, existingtrace neveroverride, restorefinally; fixedJSONstdout exposesfailurecapture. '
 'No messages/SQL/locals/payload, no threadingtrace/wrapping/cancel/scheduling/budget/handler/assertchange. No prod/conftest/plugin/officialrunner paths, no directSSHtests; originalwholemoduleASTexactafterdiagremoval. '
 'Rootreview/realcommittedidentity/literal[open]preflight thenofficialrouter-pytest once; isolatedpassNONREPROONLY, no51replay/no wholeacceptance. Diagnosticmustberemovedwithordinarycommitbeforeproductionacceptance unlessseparatelyreviewedtestinstrumentationdisposition. CacheonlyuntilRootadopts; Rootcurrent65ARMCopy6215 heldunchanged.')
newnow=[
 '- **P5 SI11 preserved vocabulary prerequisite CURRENT (Root01a187fc / E11 author / win-naji):** '+si_status,
 '- **P6 Safety SQL open pretarget diagnostic CURRENT (Root01a187fc / UID author / win-naji):** '+sql_status]
assert not any(x.startswith('- **P5 SI11 preserved vocabulary prerequisite CURRENT') or x.startswith('- **P6 Safety SQL open pretarget diagnostic CURRENT') for x in lines)
i=next(i for i,x in enumerate(lines) if x.startswith('- **P6 genuine HUMAN account LOGOUT/REMOVE producer CURRENT'))
lines[i:i]=[newnow[0],'',newnow[1],'']
i=next(i for i,x in enumerate(lines) if x.startswith('| P6 genuine HUMAN LOGOUT/REMOVE producer |'))
lines[i:i]=['| P5 SI11 preserved vocabulary prerequisite | Root01a187fc / E11 author / win-naji | '+si_status+' |',
 '| P6 Safety SQL open pretarget diagnostic | Root01a187fc / UID author / win-naji | '+sql_status+' |']
mark=lines.index('## ملخص للمستخدم (Arabic summary for the user)')
lines.insert(mark+2,'- ROOT وُزعت سعتنا المتاحة على عائقين فعليين لإغلاق٥/٦: دمج نماذجSI11 المحفوظة مع حماية منطق التفعيل الحالي، وتشخيص إخفاقSQL المفتوح دون تغيير المهل أو الحراس. لا نسخ فوق عملKimi ولا إعادة للفحوص الناجحة.');lines.insert(mark+3,'')
assert path.read_bytes()==old and checked('git','rev-parse','HEAD')==head
path.write_bytes(('\n'.join(lines)+'\n').encode('utf-8'))
subprocess.run(['git','diff','--check'],cwd=R,check=True)
subprocess.run(['git','add','docs/HANDOFF.md'],cwd=R,check=True)
subprocess.run(['git','commit','-m','docs: claim preserved SI11 integration and one-file Safety SQL diagnosis'],cwd=R,check=True)
subprocess.run(['git','push','origin','main'],cwd=R,check=True)
now=checked('git','rev-parse','HEAD');assert checked('git','ls-remote','origin','refs/heads/main').split()[0]==now
record={'main':now,'SI11_paths':si['minimum_root_claim']['paths'],'SQL_diagnostic_paths':['tests/unit/service/test_admin_composition.py'],
 'cache_authors':{'SI11':'E11','SQLdiagnostic':'UID'},'actualadopter':'Root','phase_accepted':False}
(P/'SI11_AND_SQL_DIAGNOSTIC_PRECLAIM_20261106.json').write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'main':now,'claims_published':True}),flush=True)
