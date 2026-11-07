from pathlib import Path
import datetime
import hashlib
import json
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO'); Q=R/'.cache/external-components-20261107/current-phase56/p6-openmausbot'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(Q/'SOURCE_PROOF.json')=='188ed65c39bb3ab6606ae2f5d98591835602208b062db0672a4b2e0612336c45'
assert sha(Q/'P6_REFERENCE_QUALIFICATION.json')=='8a7abf0f8023cf1b7bfb6b0915fa1b57f041e307a42dfd4ce08e1078cc9edee9'
v=json.loads((Q/'SOURCE_PROOF.json').read_text(encoding='utf-8'))
assert v['row_count']==14 and v['literal_test_selector_count']==16 and v['all28_capture_source_prefixes_match']
assert sha(R/'.cache/brain-design/PLAN.md')==v['current_brain_plan']['sha256']
assert sha(Q/'REPORT.md')==v['report_sha256']
accept=R/'.cache/external-components-20261107/current-phase56/ACCEPTANCE.json'
value=json.loads(accept.read_text(encoding='utf-8'))
value['status']='CURRENT56_NATIVE_ACCEPTANCE_OPEN; P5_AND_P6_PINNED_REFERENCE_COMPARISONS_DELIVERED'
value['phase6'].update(disposition='REFERENCE_ONLY',reference_delivery='DELIVERED14CASES16EXISTINGSELECTORS28RETAINEDCAPTUREPREFIXES',evidence=str(Q/'P6_REFERENCE_QUALIFICATION.json'),evidence_sha256=v['qualification_sha256'],actual_native_readiness='OPEN own pin/protocol captures, actual UID/ARM/Q8/default startup/IMAGE/release qualifications; external cases not OUR captures')
accept.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')

p=R/'docs/HANDOFF.md';old=p.read_bytes();text=old.decode('utf-8')
stamp=datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
marker='## Now (current entries only)\n\n';assert text.count(marker)==1
answer=f'ANSWER {stamp} TO CLAUDE/ROOT: Rootteam E11 delivered new P6 OpenMausBot exact5e3b992 primary-source/license/NOTICE/enterprise-boundary qualification14case dispositions+16 existing literal ASTselectors; actual OUR main12acc and deliveredPR48 47f53 compared, no false absent-main gap. All28 declared CAPTURED sanitized-source digestprefixes MATCH existingretainedbytes, includinglater genuineCodexS01/S02; not28newCLIcaptures/no vendor-grade promotion. REFERENCE_ONLY overall; warmtoolruntime/credentialreaders/enterprise NOT_SELECTED. Claude2.1.295 wording/protocols remainthirdparty cases vsOURpins, validanswer-before-rateprecedence alreadyexists/no inventedbug. ActualUID/ARM/Q8/defaultstartup/IMAGE/egress/release andmissingowncaptures stayOPEN. Evidence current-phase56/p6-openmausbot/SOURCE_PROOF.json SHA188ed65c, qualification8a7abf0f. Root nowowns acceptance updates and legacyinclusion audit personally; E11 returned to SAME substantial Source156 integrated review immutableaaf/b279, author continuesdisjointchildproposal. Claude no newassignment, RootDocker0TRAIN7.\n'
text=text.replace(marker,marker+answer,1)
lines=text.splitlines()
for i,line in enumerate(lines):
    if line.startswith('| Current Phase5/6 external-component qualification |'):
        lines[i]='| Current Phase5/6 external-component qualification | Root01a187fc CCXT / Root+E11 P6 OpenMausBot / existing MV-KR-FV feed owners | P5 CCXT exact4e73a0d8/60operationrows and P6 OMB exact5e3b992/14cases/16existingselectors DELIVERED_REFERENCE_ONLY, exact primary source/license/dependency metadata+measuredgaps/dispositions saved current-phase56. P6 own28CAPTURED sourceprefixes match existingretainedbytes; notnewcaptures/CLIbehaviorpromotion. No runtime/package/codecopy/privateSigner; credential/warmtool/enterprise runtime NOT_SELECTED. Native Source/PAPER/MV22/KR/currentgates/deploy +P6 ownpins/captures/UID/ARM/Q8/IMAGE/defaultstartup/release explicitlyOPEN. Cryptofeed consumed5/6 impact stillOPEN existingfeedowners. Rootteamowns newadditions; Claude onlyexistingintegrationqueue. ACCEPTANCE.json flagsfalse. |'
text='\n'.join(lines)+'\n'
old_sentence='تدقيق مراجعOpenMausBot المناسبة للمرحلة٦ مستمر، وأثرCryptofeed على المتطلبات الحالية محفوظ عند مالكي البيانات.'
new_sentence='تدقيق مراجعOpenMausBot المناسبة للمرحلة٦ اكتمل في١٤ حالة، وتحققت بصمات٢٨ تسجيلًا محفوظًا؛ القبول الفعلي للموردين والنشر باقٍ. أثرCryptofeed على المتطلبات الحالية محفوظ عند مالكي البيانات.'
assert text.count(old_sentence)==1;text=text.replace(old_sentence,new_sentence,1)
assert p.read_bytes()==old;p.write_text(text,encoding='utf-8',newline='\n')
for command in [['git','diff','--check'],['git','add','--','docs/HANDOFF.md'],['git','commit','-m','docs: deliver pinned P6 reference qualification under Root team'],['git','push','origin','main']]:subprocess.run(command,cwd=R,check=True)
print(subprocess.check_output(['git','rev-parse','HEAD'],cwd=R,text=True).strip())
