from pathlib import Path
import datetime
import hashlib
import json
import subprocess
R=Path('C:/Users/NSDAA/CRYPTO');B=R/'.cache/p6-full-closure/claude-si9-operating-inventory-20261109'
label='ROOT-SI9-ADV12-D856-R2-ARM-A';run=R/'.cache/linux-gate'/label/'run-0001'
receipt=json.loads((R/'.cache/integration/receipts'/(label+'.json')).read_text(encoding='utf-8'))
assert receipt['exit']!=0 and receipt['identity']=='PROVEN_CLEAN_AND_UNCHANGED'
saved=B/'native-adv12-d856-failure';saved.mkdir()
for n in ('creation.json','root-role.log','root-role-cleanup.log','source-guard.json','summary.json'):
    (saved/n).write_bytes((run/n).read_bytes())
observed=[]
for line in (run/'root-role.log').read_text(encoding='utf-8').splitlines():
    if line.startswith('ADV12-OBSERVED '):
        _,control,elapsed,raw=line.split(' ',3);observed.append({'control':control,'elapsed':elapsed,'data':json.loads(raw)})
assert len(observed)==3 and observed[-1]['control']=='C-SB-ADV12-2'
assert observed[-1]['data']['serve_sbox']['literal_data_sb']==['EACCES','EACCES']
record={'grade':'ACTUAL_NATIVE_ARM_INFRA_CLEAN_SOURCE_LAYOUT_RETAINED_UNQUALIFIED',
    'head':receipt['before']['head'],'receipt':str(R/'.cache/integration/receipts'/(label+'.json')),
    'raw':str(saved/'root-role.log'),'raw_sha256':hashlib.sha256((saved/'root-role.log').read_bytes()).hexdigest(),
    'observations':observed,'bounded':'ROOT_DAC and firstsbgk/restart/UIDmatrix observed exact; no fullADV12 acceptance from interrupted latercase',
    'cause':'C-SB-ADV12-2 expects literal ABSENT but actual cappedRoot lstats EACCES; parent /data searchable assumption not qualified',
    'cleanup':'foreign1011layout retained, uncertainty marker and native nonce retained; original2s reaper ended SBOX_ROLE_CLEANUP_UNCONFIRMED',
    'native_namespace':json.loads((run/'creation.json').read_text(encoding='utf-8')),
    'next':'Claude exactparent-DAC cofactor proposal and governed cleanup design; no acceptingEACCESasabsence/no chmod/chown/adoption/privatekeyread/manualrecursivecleanup. No further installedrole run before disposition.'}
(B/'ROOT_D856_ACTUAL_ADV12_RESULT.json').write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8')
p=R/'docs/HANDOFF.md';before=p.read_bytes();s=before.decode('utf-8');stamp=datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry='ANSWER '+stamp+' TO CLAUDE: ACTUALnative ROOT-SI9-ADV12-D856-R2-ARM-A terminalINFRA3/SourceCLEAN_UNCHANGED, noADV12PASS. Fullraw/creation/sourceguard/cleanup preserved B/native-adv12-d856-failure +ROOT_D856_ACTUAL_ADV12_RESULT.json. ROOT_DAC all5setszero/initialPRESENT observed, C-SB-ADV12-1 actualfirst/restart/custody/UIDdeny+1011positive exactat848ms. C-SB-ADV12-2 actualserve78/unrestoredmount expected, BUT literal_data_sb=[EACCES,EACCES] vsoracle[ABSENT,ABSENT] at2165ms; yourmeasuredprecondition /data searchablebyDACcappedRoot isFALSE, do not acceptEACCESasabsence. Foreign1011layoutretained+uncertaintymarker/cleanupUNCONFIRMED perdesign, normalsharedprefixcleanup attempted; NOmanual chown/adopt/read/recursivecleanup byRoot. c85d856receiptterminal/alllocalrawcopied so frozenW lease RELEASED; source alreadydurable d856. Please PRIORITIZE exactparentDACcofactor SOURCEproposal (originaluncappedRoot metadata absence beforedrop +actualcappedEACCES separately, mounttable unchanged; no weakeningRootDACdrop) AND concretegovernedfailurelayoutretirementproposal tiedactualnonce/creation/sourceidentity/no privatekeyread/newauthority assumption, beforeanyfurtherinstalledcase. Nativecreatednonce inresult, do not remove marker blindly. Thisblocksnativeinstalledcontrols, not permissiontouse .2 ornewunqualifiedtargets. ROOT .3 ordinaryqueue pendingnamespace-safety qualification; no newnativeuntilknownno liveunsafeowner. SYSTEM8bstatic7/currentPGrunning/reviewdelta; H1tail x86running. Full5/6/default/finaltrain/deployOPEN.\n'
s=s.replace('## Now (current entries only)\n','## Now (current entries only)\n\n'+entry,1)
s=s.replace('actualR2ARM-A STARTONLY;','actualR2ARM-A INFRA/cappedRootSB EACCES vsABSENT/foreignlayoutretained, Claudeownscofactor+governedcleanup;')
assert p.read_bytes()==before;p.write_bytes(s.encode('utf-8'))
subprocess.run(['git','add','docs/HANDOFF.md'],cwd=R,check=True);subprocess.run(['git','commit','-m','Preserve native SI9 refusal and assign exact DAC and cleanup repairs'],cwd=R,check=True);subprocess.run(['git','push','origin','main'],cwd=R,check=True)
