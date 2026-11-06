from pathlib import Path
import hashlib
import json
import runpy
import subprocess
import sys
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-attestd-runkinds';C=R/'.claude/worktrees/p6-arch-review-60ab'
T=R/'.cache/p6-full-closure/claude-integrated-review-pr48-20261105/root-ssh-continuity-v3'
api=runpy.run_path(str(R/'.cache/continuation-20261024/record_terminal_20261105.py'))
def sha(b):return hashlib.sha256(b).hexdigest()
assert sha((T/'SOURCE_READY.json').read_bytes())=='22f85a01c72b435b2c6f1b34121e68710a0e9085eb3b0b5cca12a0037d1961f4'
assert sha((T/'INDEPENDENT_DELTA_REVIEW_PARENT.json').read_bytes())=='8f118535ad51e6714940894fb253bbf678808b4927b0f0a2e16c3943cf16c62d'
ready=json.loads((T/'SOURCE_READY.json').read_text(encoding='utf-8'));paths=list(ready['pins']);assert len(paths)==7
parent=api['checked'](W,'git','rev-parse','HEAD');assert parent=='5ec60b2e117948f4b0a3001ffe68ba55345fe54d' and not api['checked'](W,'git','status','--porcelain')
staged='tests/unit/deploy/test_image_supervisor.py';originals={};changed=[]
for name,pins in ready['pins'].items():
    old=(W/name).read_bytes();originals[name]=old
    expected='3619aac56fb0dc40177de74212b4d4914d7b3055b846d342fdad8200dbf1f149' if name==staged else pins['actual163baseline']
    assert sha(old)==expected,(name,sha(old),expected)
    new=(T/'files'/name).read_bytes();assert sha(new)==pins['candidate']
    if old!=new:changed.append(name)
assert len(changed)==6 and staged not in changed
diff=api['checked'](W,'git','diff','--name-only','2350a4902b0510edbde9c705a659d70a67a1d1a7',parent).splitlines()
assert set(diff)-set(paths)=={'docs/HANDOFF.md','tests/unit/service/test_admin_composition.py','tests/unit/deploy/test_brain_installation_owner.py'}
# All production/static package, grant, lock and config inputs outside the seven
# paths are identical to the author's static context. Two unrelated test-only
# repairs were independently qualified; neither is imported by these six units.
qualification={'actual_parent':parent,'author_context_base':'2350a4902b0510edbde9c705a659d70a67a1d1a7','diff':diff,'outside_claim_only_coordination_and_two_unimported_fixtures':True,'all_production_package_grants_locks_config_outside7_held':True,'staged_test_only_exception':{staged:sha(originals[staged])},'author_6_statics_reused_exact_candidate':True,'current_native_pending':True}
(T/'ACTUAL_CURRENT_INPUT_QUALIFICATION.json').write_text(json.dumps(qualification,indent=2)+'\n',encoding='utf-8')
canonical=(R/'docs/HANDOFF.md').read_bytes();prior=(W/'docs/HANDOFF.md').read_bytes();lines=canonical.decode('utf-8').splitlines()
ssh=('CURRENT THISSOURCECOMMIT adopts the reviewed Root SSH V3 source on SAME PR48 DRAFT. Seven claimed paths: six changed now; the same WHOLE image fixture3619 was already staged at e96. Baseline production163bab/Claude125df4448; final kernel c799874b734d84b96604ac82fa98d6e9b66acc3aba2d7ef13571edea938818f7 and both image/relay pins change together. No MAIN merge or phase acceptance. '
 'READY22f85/FREEZEb500, independent original review6658 plus delta8f118 CLOSED0_SOURCE: fixed PID metadata is retired before write AND after any failed write, including visible post-replace fsync failure; failed retirement/fsync propagates INFRA_HELD. Genuine SSH-only maintenance uses actual Root control, actual protected output-only logs when needed, and no fake/None Core state. Product graph admission stays closed; unsafe RootRUN/kernel/SSH auth still fails closed. Native UID/peer/key/clock/trust guards and shell auth functions remain. '
 'All original317 and V2 cumulative361 assertions held; exact six Python Ruff/format/strictmypy GREEN reused after current-input proof (only two unrelated fixture repairs outside the seven; package/grants/config/locks held). FIRST new ordinary15 ARM and actual RootFS/postcommit3/dash checks are PENDING; these controls do not prove actual SSH process/factory, mounts or release. '
 'Retained HISTORICAL evidence: actual old5a03 baseline4 =1PASS3FAIL01a89c; separate installation DATA3 remedy94f391 closes two fixture cases; actual e96 old public IMAGE7FAIL plus native PID probe1PASS aab443 on2309ZIP9221/source held/removed true. Old seven are DATA call-order/new-denial-consumer witnesses, not Root/SSH or authentication bypass proof. Probe fixture is closed with real PID/parent/startticks; no fresh old4 or570 GREEN claim. V1/V2 and rejected PID receipt proposal remain archived. '
 'NEXT: failed7 plus first new controls on exact committed source, RootFS/dash and current affected architecture, then authoritative Tools+A+B/mutations/integrated review/verified MAIN merge/actual factory+release+deploy. Claude29/31 retain their released files and must consume this new parent identity. No P0 repeat, RouterOS/product data/LIVE/paid/credential or laptop power action.')
human=('CURRENT overall review assembly THISSOURCECOMMIT, SAME PR48 DRAFT. It contains ordinary Claude121/122 source parents c8f306/6215 and verified Claude125 source parent163bab, then bounded SQL fixture d3f07 and installation DATA fixture3046, plus reviewed Root SSH V3 seven-path source. Production Root kernel is now c799874b with paired image/relay pins; current full acceptance is OPEN. '
 'Metadata implementation7b556 and fixture0722 source reviews remain retained. Qualified assembled ARM424 fce501 belongs to prior6215/full2309ZIPcf626 and is bounded evidence, not current whole-source GREEN after the kernel change. Original X86 metadata112PASS8FAIL4bf plus failed8-only8PASSa3c4 are distinct runs. RootFS29/7/manual4 retain filesystem-only scope. SQL original51PASS1FAIL24c1 and diagnostics536151/3ad778 are preserved; trace removed and actual affected2 PASS364882 closes the directory-pin fixture fault. Installation baseline1P3F01a89c, remedy3PASS94f391 and owned PID probe1PASSaab443 close the legacy fixture faults without inventing fresh group results. '
 'One actual Clock deadline, current native peer/profile/account proofs, late-UNKNOWN lookup/CAS/fsync ACK only remain required; no RUN retry/APPLIED/activation/debt clearance. Claimed UNKNOWN+NOT_STARTED codec mismatch aa791 and recovered REVOKED-field observation remain HELD/OPEN. Attested Grok/Copilot/Kimi remain ABSTAIN INVALID_OUTPUT until genuine extractors; route to supported attested providers. '
 'Actual PR95 first current whole gate fc356 is RUNNING (Tools GREEN/A+B pending); ledger PR106 whole R2 remains INFRA/RED728389 A48075P1F/B killed, isolated1PASS11fb is nonreproduction with unknown cause and no upgrade. SI9 root-only candidate V1 review7ca9 found socket ownership loss; V2 is pending source review, init/import/restore/genesis/vault/mount binding remain OPEN. '
 'Final context/image must be regenerated after final parents; historical7b556 actual26-file context40cb and four locked ARM wheels are retained, no product image deployed. Remaining actual E17 producers/Engine bindings/Guard/Recon/streams, SI8/SI9, native RootClock/factory/mounts/eligible CLI evidence, authoritative gates/mutations/final integrated review/verified MAIN merges/initial bundle SOURCE/SIZE/native IMAGE/release/deploy remain explicit full5/6 requirements. SI11/SI12 are NOT initial5/6 blockers (audit843d), their proposal is preserved deferred. P0 accepted8638579/cleanedb4b/PA1; never repeat unchanged. User9b139 forbids laptop shutdown on our initiative; no power action.')
repls=[('- **P6 Root SSH management continuity residual CURRENT','- **P6 Root SSH management continuity residual CURRENT (Root01a187fc / e11_integrated_review / win-naji):** '+ssh),
 ('| P6 Root SSH management continuity residual |','| P6 Root SSH management continuity residual | Root01a187fc / e11_integrated_review / win-naji | '+ssh+' |'),
 ('- **P6 genuine HUMAN account LOGOUT/REMOVE producer CURRENT','- **P6 genuine HUMAN account LOGOUT/REMOVE producer CURRENT (Root01a187fc / win-naji; PR48DRAFT):** '+human),
 ('| P6 genuine HUMAN LOGOUT/REMOVE producer |','| P6 genuine HUMAN LOGOUT/REMOVE producer | Root01a187fc / win-naji | '+human+' |')]
for p,v in repls:
    ix=[i for i,x in enumerate(lines) if x.startswith(p)];assert len(ix)==1;lines[ix[0]]=v
mark=lines.index('## ملخص للمستخدم (Arabic summary for the user)');end=next(i for i in range(mark+1,len(lines)) if lines[i].startswith('## '))
lines[mark+1:end]=[x for x in lines[mark+1:end] if not x.startswith('- ROOT ')]
summary='- ROOT اعتُمد مصدر إصلاح استمرارية SSH بعد إغلاق ملاحظة PID بالمراجعة المستقلة، مع تحديث بصمتي النواة معًا وحفظ جميع التأكيدات السابقة. التالي فحوصه الفعلية على الراوتر وRootFS؛ لا قبول كامل أو نشر للمنتج بعد. بوابة PR95 الكاملة مستمرة، وإصلاح ملكية root.sock في SI9 قيد المراجعة.'
lines.insert(mark+2,summary);lines.insert(mark+3,'')
assert (R/'docs/HANDOFF.md').read_bytes()==canonical and (W/'docs/HANDOFF.md').read_bytes()==prior
for name in changed:(W/name).write_bytes((T/'files'/name).read_bytes())
(W/'docs/HANDOFF.md').write_bytes(('\n'.join(lines)+'\n').encode('utf-8'))
assert sha((W/'deploy/router/supervisor.py').read_bytes())=='c799874b734d84b96604ac82fa98d6e9b66acc3aba2d7ef13571edea938818f7'
subprocess.run(['git','diff','--check'],cwd=W,check=True);subprocess.run(['git','add',*changed,'docs/HANDOFF.md'],cwd=W,check=True)
assert set(api['checked'](W,'git','diff','--cached','--name-only').splitlines())==set(changed)|{'docs/HANDOFF.md'}
subprocess.run(['git','commit','-m','feat: retain trusted SSH maintenance across Core data and PID receipt failures'],cwd=W,check=True)
head=api['checked'](W,'git','rev-parse','HEAD');subprocess.run(['git','push','origin','claude/p6-attestd-runkinds'],cwd=W,check=True)
assert api['checked'](W,'git','ls-remote','origin','refs/heads/claude/p6-attestd-runkinds').split()[0]==head
main=api['update'](R,api['checked'](R,'git','rev-parse','HEAD'),'docs: record reviewed SSH maintenance source and current acceptance boundaries',[(p,v.replace('THISSOURCECOMMIT',head)) for p,v in repls],summary,cleanup_root_summaries=True)
(T/'ACTUAL_SOURCE_ADOPTION.json').write_text(json.dumps({'source':head,'main':main,'parent':parent,'changed':changed,'staged_fixture_unchanged':staged,'native_pending':True,'phase_closed':False},indent=2)+'\n',encoding='utf-8')
assert not api['checked'](C,'git','status','--porcelain');subprocess.run(['git','checkout','--detach',head],cwd=C,check=True)
label='P6-ROOT-SSH-V3-FIRST-20261106';A=R/'.cache/continuation-20261024/linux-archives'/label
subprocess.run([sys.executable,'-I','-B',str(R/'.cache/continuation-20261024/freeze_committed_source.py'),str(C),label],cwd=R,check=True)
selectors=(T/'NEW_SELECTORS.txt').read_text(encoding='utf-8').splitlines();assert len(selectors)==8
subprocess.run([sys.executable,'-I','-B',str(R/'.cache/continuation-20261024/run_existing_tree_router.py'),str(C),str(A),'P6-ROOT-SSH-V3-NEW15-ARM',*selectors],cwd=R,check=True)
