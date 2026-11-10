from pathlib import Path
import datetime
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
B = R / '.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b'
packet_raw = (B / 'integration-main-docs/MAIN_DOC_INTEGRATION_PACKET.json').read_bytes()
assert hashlib.sha256(packet_raw).hexdigest() == '2d45827887ed53db608e2eb77ac0f35807b514e2bdc3c2ef77a7b5e6a899a81f'
packet = json.loads(packet_raw)
assert packet['head'] == '6a24ad4ec53d908c5345bc4bbd90e0e052621267'
assert packet['all60pending_nondoc_cohort_paths_exact8c']
assert hashlib.sha256((B / 'UID_CURRENT_IMAGE_REBUILD_PREFLIGHT.json').read_bytes()).hexdigest() == 'c87814736dd79fc9bbb2d7cf2761075aa892aca0604c91df86728fa7f1abb46d'
assert not subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'status', '--porcelain'], cwd=R).strip()
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
updates = {}
for rel in ['AGENTS.md', 'docs/spec/readme-answers.md', 'docs/HANDOFF.md']:
    raw = (R / rel).read_bytes()
    updates[rel] = (raw, raw.decode('utf-8').replace('\r\n', '\n'))
raw, text = updates['AGENTS.md']
anchor = '- Live coordination between assistants (user 2026-11-07,'
assert text.count(anchor) == 2
position = text.index(anchor)
text = text[:position] + '- User exception SOLO-NO-CLAUDE-POLL-20261110: while Claude and the other external coding assistants are stopped and Root is continuing alone, suspend Claude inbox watcher/poll/ACK work. Preserve its pending state and implementation; never seed or mark unread requests handled. Root continues all inherited work without waiting for a message. Resume live coordination when another assistant actually returns. Internal disjoint helpers may continue the already-authorized Root tasks.\n' + text[position:]
updates['AGENTS.md'] = (raw, text)
raw, text = updates['docs/spec/readme-answers.md']
text += '\n## 2026-11-10 - Suspend Claude inbox polling during the solo continuation\n\nThe user said: «مايحتاج تشغل رسايل التحقق مع كلاودي الان لان الكل وقف مافي غيرك يشتغل». Decision SOLO-NO-CLAUDE-POLL-20261110: suspend the Claude coordination inbox watcher, repeated --once polling and ACK work while the external assistants are stopped. Preserve the existing tools and unread state; no --seed or invented answer. Root continues all inherited Phase5/6 work without waiting for Claude. Resume live coordination when an external assistant actually returns. Existing Root helper ownership, gates and final acceptance remain unchanged. The exact-process inventory found no live Codex watcher, and former session53906 no longer exists; no unrelated process was stopped.\n'
updates['docs/spec/readme-answers.md'] = (raw, text)
raw, text = updates['docs/HANDOFF.md']
anchor = '## Now (current entries only)\n'
assert text.count(anchor) == 1
entry = f'ANSWER {stamp} TO ROOT: User SOLO-NO-CLAUDE-POLL-20261110 now suspends externalClaude inbox/loop/once/ACK whileallstopped; originalstate/toolpreserved/no seed. Exactprocessinventory found no currentCodexwatcher/old53906absent, nounrelatedkill. Root+disjointhelpers continue inheritedwork, notwaitingClaude. PR166 ACTUALmainDOCunion6a24ad4ec53d908c5345bc4bbd90e0e052621267 CLEAN/PUSHED/GHverified, ordinaryparents6ea55claim+main9c, packet2d458278/full2512manifest53b82484; all60nondocinputs exact8c/all2503outside9docsheld/allstagespreserved. Root NOWCLAIMS currentcanonicalDEFAULT3da9 fullaffectedPG OWNDETACHED run-p6-coherent-6a24-pg; no base/scopeoverride, actualaffectedarchitecture beforeexpensivegates/build. Imageactualrecipe c8781473 READ; old52a notcurrent/2COPY+3wheelchanges/newbuildonlyafterqualifiedinputs/nativeR8KITstillowed. P5 PAGE actualraw1FAIL+1teardownERROR/complete+removed, accepted2pages499each→actualPUBLISHED vsbootcounter0; original14rowsrestpartialTIMEOUT/gradeUNKNOWN/masksqualified. Recon archivesexactterminal, Rootowns causaldisposition. RootalsoCLAIMS existingquality-copytask successor: UIDthreeexistingSourcefiles plusoriginald312 fivecontrols/newcounterfactuals afterordinarycurrent3de dependencyunion, originalStorecopy/terminalstrictcopy/CAS/detachment/Clock/math/budgetsheld; readactualcurrentcontracts andreuseoriginalmeasured2copybaseline, no functionmove/split/rename orH1waiver. Newsourcelease scopednotsoleTCPcause/performanceacceptance; sourceclaimbeforeedit/currenttoolaffectedchecks. Full5/6OPEN.\n'
text = text.replace(anchor, anchor + '\n' + entry, 1)
rows = text.splitlines(keepends=True)
states = {
    'P6 SI9 authenticated initialization and recovery': 'Currentcohort6a24ad4e CLEAN/PUSHED/GHverified afterallordinarysupplier+mainDOCunions, packet2d458278/full2512manifest53b82484/all60nondocinputsheld. RootcurrentDEFAULTPG OWNDETACHED run-p6-coherent-6a24-pg thenactualaffectedarchitecture; no wholeREADY/build/operatorgrant. Imagepreflightc878old52aNOTcurrent. Finalgates/newimage/R8/KIT/Rootroles/lifecycle/release/full6OPEN.',
    'P5 PRICE native target integration': 'Originald312 actual5copycontrolsPASS+H1H5 REDonlyH3 retained; transportprovenancecorrectedelsewhere/nooldreplay. Root/UID SAMEqualitycopy successor nowclaimedthreeSource+test; ordinarycurrent3de dependencyunion first, originalmeasured2→1copyremedy preservingStorefirst+terminalstrictcopy/CAS/independentdetachment andalloracles. No productmovements/H1waiver/performance orsoleTCPclaim. CurrentPAGE actualRED/archivepending, firstPAPER/full5OPEN.'
}
for title, state in states.items():
    prefix = '| ' + title + ' |'
    hits = [i for i, line in enumerate(rows) if line.startswith(prefix)]
    assert len(hits) == 1, title
    rows[hits[0]] = f'| {title} | Root01a187fc / UID bounded source / win-naji | {state} |\n'
prefix = '- كلاودي سلّم جميع المتبقي'
hits = [i for i, line in enumerate(rows) if line.startswith(prefix)]
assert len(hits) == 1
rows[hits[0]] = '- كلاودي متوقف وسلّم جميع المتبقي إلى Root وفريقه. بطلب المستخدم توقفت مراقبة رسائله؛ التنفيذ مستمر من العمل والأدلة المحفوظة. لا أمر مطلوب من المستخدم على الراوتر الآن؛ التشغيل والنشر لم يُعتمدا بعد.\n'
prefix = '- فحص الخزنة الموسع سجل'
hits = [i for i, line in enumerate(rows) if line.startswith(prefix)]
assert len(hits) == 1
rows[hits[0]] = '- دخلت مصادر الخزنة وS2/S3 وعميل الاقتران ووثائق main في PR166، وتحققت سلامة جميع مدخلات المصدر. الحالات المصححة المحدودة ناجحة محليًا وعلى الراوتر؛ التالي فحص التجميع الحالي، ثم صورة التشغيل الجديدة والتشغيل الفعلي والنشر والقبول.\n'
updates['docs/HANDOFF.md'] = (raw, ''.join(rows))
for rel, (before, after) in updates.items():
    assert (R / rel).read_bytes() == before, rel
    (R / rel).write_text(after, encoding='utf-8', newline='\n')
for args in [['diff', '--check'], ['add', '--', *updates], ['commit', '-m', 'Continue solo with coherent SI9 source and measured PAPER copy repair'], ['push', 'origin', 'main']]:
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, check=True)
print('SOLO_CONTINUATION_COHORT_PG_AND_QUALITY_LEASE_RECORDED')
