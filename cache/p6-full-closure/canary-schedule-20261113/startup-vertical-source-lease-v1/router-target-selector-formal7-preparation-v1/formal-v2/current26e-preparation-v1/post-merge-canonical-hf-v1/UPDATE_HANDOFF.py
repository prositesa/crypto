from pathlib import Path
import datetime
import hashlib
import json
import os
import subprocess

D = Path(__file__).parent
C = D.parent
R = Path('C:/Users/NSDAA/CRYPTO')
TA = R / '.cache/claude-85437152/p5-primary-receiver/root-takeover-20261113/pr206-verified-merge-20261117-v1'
MERGE = '4714d494a5c7b078596491bf00c19d891fd73773'
TREE = '479a9d0a45ccffb8132102e6c9532b30d85a389c'
DENIED = '007735c8c2f6a76bc7e5788597dbf8b32228b47f'
hooks = D / 'empty-hooks'
hooks.mkdir(exist_ok=False)
def git(*args):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', '-c', 'core.hooksPath=' + str(hooks), '-C', str(R), *args], env={**os.environ, 'GIT_OPTIONAL_LOCKS': '0'})
def metadata(raw, index=False):
    assert raw.endswith(b'\0')
    rows = {}
    for entry in raw[:-1].split(b'\0'):
        fields, name = entry.split(b'\t', 1)
        fields = fields.decode('ascii').split()
        mode, oid = (fields[0], fields[1]) if index else (fields[0], fields[2])
        assert mode in ('100644', '100755') and oid != DENIED
        if index:
            assert fields[2] == '0'
        name = name.decode('utf-8')
        assert name not in rows
        rows[name] = [mode, oid]
    return rows
def pin(path):
    return {'path': str(path), 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}
assert git('symbolic-ref', '--short', 'HEAD').decode().strip() == 'main'
assert git('rev-parse', 'HEAD', 'refs/remotes/origin/main', 'HEAD^{tree}').decode().splitlines() == [MERGE, MERGE, TREE]
before_tree = metadata(git('ls-tree', '-r', '-z', 'HEAD'))
before_index_raw = git('ls-files', '--stage', '-z')
before_index = metadata(before_index_raw, index=True)
assert len(before_tree) == 2487 and before_index == before_tree
path = R / 'docs/HANDOFF.md'
raw = path.read_bytes()
assert hashlib.sha1(b'blob ' + str(len(raw)).encode() + b'\0' + raw).hexdigest() == before_tree['docs/HANDOFF.md'][1]
(D / 'HANDOFF.before.md').write_bytes(raw)
text = raw.decode('utf-8')
changes = []
def replace_line(label, predicate, replacement):
    global text
    found = [line for line in text.splitlines() if predicate(line)]
    assert len(found) == 1, (label, len(found))
    old = found[0]
    text = text.replace(old, replacement, 1)
    changes.append({'label': label, 'before': old, 'after': replacement})
root_merge = pin(C / 'root-github-merge-verified-v1/RESULT.json')
p5_merge = pin(TA / 'RESULT.json')
adoption = pin(TA / 'CANONICAL_ADOPTION.json')
assert root_merge['sha256'].startswith('b824') and p5_merge['sha256'].startswith('7a7eea4e') and adoption['sha256'].startswith('5b6e5454')
assert json.loads((TA / 'CANONICAL_ADOPTION.json').read_text(encoding='utf-8'))['status'] == 'CANONICAL_MAIN_INDEX_AND_BOUNDED_PUBLIC_FILES_ADOPTED_VERIFIED'
replace_line('Arabic current summary', lambda s: s.startswith('- اكتمل قبول مكوّن اختيار حاويات الاختبار في PR206:'),
    '- دُمج PR206 فعلياً واعتمد في main المحلي عند4714d494 بعد الفحص والمراجعة والتحقق من الرأس. تبقى نتائج المصدر41a7 وإخفاقات التشغيل التاريخية محفوظة؛ التالي تكامل اعتماد PR207 وتأهيل مدخلاته. المرحلتان٥ و٦ مفتوحتان، وسعة ثلاثة اختبارات ثقيلة غير مثبتة والمزامنة العامة محجوبة بأمان.')
now = (f'ANSWER {datetime.datetime.now(datetime.UTC).isoformat()} TO ROOT / CODEX-P5: PR206 CURRENT VERIFIED MERGED AND CANONICALLY ADOPTED. '
    'Root-P5 performed the ordinary two-parent merge4714d494a5c7b078596491bf00c19d891fd73773 / '
    'tree479a9d0a45ccffb8132102e6c9532b30d85a389c /parents26e25763635393fbf231bfbbd94b194acb3bc5be+'
    'c599c4a18389a00eb36039528899f2b0c5c16e84 at2026-11-17T11:15:20Z; GitHub MERGED was independently '
    'verified by Rootb824 and Root-P5 RESULT7a7eea4e. CANONICAL_ADOPTION5b6e5454 proves HEAD/origin/main/index2487 '
    'at that merge and the bounded public files installed, with other WIP preserved/unexamined. '
    'The actual qualified source remains41a7dcedfafbb21a93f618e206925989a8153444 /treeb8a630efb05eee4eac333963ae540b37483fa6bd '
    '/2487, not retagged to the merge. DEFAULTFULL8cfb6eb9/raw525870cd, full AFTER1b7065d4/readercef3befe, '
    'x86A/B1982PASS+one approved SI5 latency skip each, nativeA.test2/B.test3 1983PASS/no skips, '
    'A-reuse0e117, integrated admission3b5 and finalHFbridge3ac6 remain authoritative. Historical '
    'origin-failedf849 and archive-failed4cd7 remain UNQUALIFIED; repaired artifactsf532/IRda710 and '
    'READY232e75 preserve their exact evidence without test replay. No owned jobs remain. '
    'NEXT PR207 dependency integration/current-input qualification under its owner and Root-P5 queue; '
    'then the remaining genuine Phase5/6 prerequisites. Full5/6 OPEN,7-20 PAUSED, three-heavy capacity '
    'UNPROVEN. Global sync was NOT RUN because the registered legacy-worktree protected-OID hold persists; '
    'direct pushes are separate and no mirror credit is claimed. This canonical update changes HF only. '
    'CODEX-HANDOVER-AT-98-TO-CLAUDE-20261117 remains binding; latest recorded usage95%used/5%remaining '
    'was below98%, with no threshold stop invoked.')
replace_line('PR206 Now merged', lambda s: s.startswith('ANSWER ') and 'PR206 CURRENT COMPONENT ACCEPTED / READY FOR VERIFIED MERGE.' in s, now)
moved = []
for label, predicate in (
    ('Historical Claude selector handback', lambda s: s.startswith('- **ANSWER 2026-11-17 04:48 UTC TO ROOT FROM CLAUDE') and 'STANDALONE THREE-CONTAINER SELECTOR' in s),
    ('Historical preGateNext206 checkpoint', lambda s: s.startswith('ANSWER ') and 'PREGATE_HISTORY_FACT_SOURCE_POLICY CURRENT' in s)):
    found = [line for line in text.splitlines() if predicate(line)]
    assert len(found) == 1, label
    old = found[0]
    text = text.replace(old + '\n', '', 1)
    moved.append((label, old))
    changes.append({'label': label, 'before': old, 'after': 'Moved unchanged under historical PR206 checkpoints'})
replace_line('Current Phase56 priority pointer', lambda s: s.startswith('ANSWER ') and 'USER_PHASE56_FIRST_STOP7_20 CURRENT' in s,
    next(s for s in text.splitlines() if s.startswith('ANSWER ') and 'USER_PHASE56_FIRST_STOP7_20 CURRENT' in s) +
    ' Current outcome update: the selector priority is fulfilled by verified PR206 merge4714/adoption5b6e; PR207 dependency integration is next supporting work, not a remaining206 gate. Three-heavy capacity remains UNPROVEN.')
replace_line('PR203 downstream pointer', lambda s: s.startswith('ANSWER ') and 'PUBLIC_BOOTSTRAP_SAFE_REAUTHOR CURRENT PR203_ACTUALLY_MERGED' in s,
    next(s for s in text.splitlines() if s.startswith('ANSWER ') and 'PUBLIC_BOOTSTRAP_SAFE_REAUTHOR CURRENT PR203_ACTUALLY_MERGED' in s)
    .replace('CanonicalHEAD/originca17/index2487/treeexact', 'At203adoption HEAD/originca17/index2487/treeexact')
    .replace('NEXT current206ownerp6_formal206_executor joinsnewDocmain/freeze/actualfullreaderproof+PG+formal7; .3firstfullP5reserved.',
             'Downstream206 is now verifiedMERGED4714/canonicaladopted5b6e with actualsource41a7 retained; NEXT207dependencyintegration/currentqualification under its owner. .3firstfullP5reserved.'))
replace_line('Phase6 current summary', lambda s: s.startswith('ANSWER ') and 'PHASE6 FULL CLOSURE CURRENT OPEN.' in s,
    next(s for s in text.splitlines() if s.startswith('ANSWER ') and 'PHASE6 FULL CLOSURE CURRENT OPEN.' in s)
    .replace('Public203 actualx86A4+ARM4 pass, fullHOST0a063 toolsPASS/fullA+B RUNNING, no terminalwholegate orreadymerge. Pre-gate default5b historyinput debt explicitlyOPEN after protectedoldOID metadata proof; priorPGexit0 not wholequalifiedGREEN.',
             'Public203 is verifiedMERGEDca17/adopted with source0a fullhost+PG4 evidence retained; selector206 is verifiedMERGED4714/adopted5b6e after current41a7 DEFAULTFULL/AFTER/all4affectedlegs and integrated review. No206 gate/merge debt remains. Historical private5b/preGateNext206 UNRUN checkpoints are superseded, not fresh pending gates. NEXT207 dependency integration/current-input qualification; three-heavy capacity remains UNPROVEN.'))
replace_line('Priority merge queue', lambda s: s.startswith('- **ROOT priority merge queue CURRENT (2026-11-17):**'),
    '- **ROOT priority merge queue CURRENT (2026-11-17):** PR203 prerequisite and PR206 selector are verified MERGED/adopted (206 merge4714d494, actualqualifiedsource41a7, evidence retained without retag). Their former immediate gate/merge queue item is complete. NEXT PR207 dependency integration and current-source/input qualification under its owner, with no premature gate/merge credit; then remainingfoundation173/HTTP188/PRIMARY181 and genuine supporting producers for FIRSTFULLP5 protectedPAPERpath. Root-P5 owns queue and verified merges. Native first-ready FULLP5 remains first priority; three-heavy capacity is UNPROVEN. Full5/6 remainOPEN and all7-20source/build/test/helperactivity PAUSED_BY_USER/saveonly until both full closures. No unfinished auto-merge, production/LIVE or gate waiver is implied.')
replace_line('PR203 work-board pointer', lambda s: s.startswith('| P6 safe public bootstrap template |'),
    next(s for s in text.splitlines() if s.startswith('| P6 safe public bootstrap template |'))
    .replace('Next206actualcurrentcut/PG/formal7; no full5/6closure.', 'Downstream206 verifiedMERGED4714/adopted5b6e; next207dependencyintegration/currentqualification. No full5/6closure.'))
replace_line('PR206 work-board merged', lambda s: s.startswith('| P56 standalone router target selector |'),
    '| P56 standalone router target selector | Root-P5 verified merge/adoption; RootCodex/p6_formal206_executor evidence complete | MERGED4714d494a5c7b078596491bf00c19d891fd73773/tree479a9d0a/parents26e+c599; canonicalHEAD/origin/index2487 adopted5b6e. Qualifiedsource41a7 retained: DEFAULTFULL8cfb/AFTER1b706/readercef3, x86A/B1982+approvedskip/nativeA/B1983, A-reuse0e117, repairf532/IRda710, finaladmission3b5/READY232e. Historical failures retained. No206 debt or owned jobs; next207dependencyintegration/currentqualification. SyncUNRUNunsafe; full5/6OPEN. |')
replace_line('Phase6 full-closure work-board', lambda s: s.startswith('| Phase 6 full closure (then7then8) |'),
    '| Phase 6 full closure (then7then8) | RootCodex01a1d35d-6f16 /win-naji; Root-P5 priority coordinator; PR207 owner handles next dependency integration | OPEN. PR203 verifiedMERGEDca17/adopted; PR206 verifiedMERGED4714/adopted5b6e, currentsource41a7 DEFAULTFULL/AFTER/all4affectedlegs and integratedreview complete without retag. NEXT207dependencyintegration/current-inputqualification. No206pending gate/merge. Three-heavy capacity remainsUNPROVEN; .3firstP5. Core19/paired13cacheC0/runtimeUNRUN/Native20158UNRUN unchanged. Effectiveexitaudit36aefa keepsHTTPS/SSE/Trade24h in6; realaccountactsdeferred7/8 but6mechanismsremain. FullPAPER/default/cohort/remainingwholegates/review/merges/deploy/sharedsyncOPEN. SyncCLIUNRUNunsafelegacyWT/nomirrorcredit;7-20PAUSEDuntilbothfullclosures. |')
replace_line('User priority work-board', lambda s: s.startswith('| User priority: full5/6 and later phases stopped |'),
    '| User priority: full5/6 and later phases stopped | Root-P5 coordinator /Root-P6 support /all assistants | EFFECTIVE PHASE56-FIRST-STOP7-20-THREE-TEST-CONTAINERS-20261117; decision1dea/sourcea8db. P7/P8/P9 actualidle verifiedRoot near04:55UTC, Claude854stop04:48UTC. Later7-20 savedandPAUSED; resumeSAMEsavedwork onlyaftergenuinefull5/6closure, no newroutinehandover. FirstreadyfullP5nativepath/firsthardwareturn; P6onlysupportingprerequisites. PR203+206 verifiedMERGED/adopted; selector206 acceptance is bounded, three-heavy capacity UNPROVEN. NEXT207dependencyintegration/currentqualification; no gatewaiver, syncUNRUNunsafe. |')
replace_line('Historical private pre-gate work-board', lambda s: s.startswith('| P6 private pre-gate historical metadata fact policy |'),
    '| P6 private pre-gate historical metadata fact policy | Root/P6 historical source proof; current207 qualification belongs to PR207 owner | HISTORICAL SUPPORT CHECKPOINT, not an active206 gate. SOURCE_C0 IR0888/CP1b27 and e642+b76/b566+d01/fixed5 controls retained; actualPG4b057/c2b5 qualified source0a, old9517db3/9d33 staysINCOMPLETE_UNQUALIFIED. Old preGateNext206/UNRUN-at-claim and811c records remain historical. PR206 later used qualified original42 onactual41a7/current26e with fullreader/AFTER/all4affectedlegs and is nowMERGED4714/adopted5b6e. No new run or sharedtool adoption claimed here. NEXT207dependencyintegration/current-inputqualification, existingP5custody/WIPpreserved; full5/6OPEN. |')
history_marker = '### Historical PR206 verification checkpoints (superseded current state)'
assert text.count(history_marker) == 1
history = '\n\n#### Superseded pre-merge ownership and pre-gate checkpoints\n\n'
for label, line in moved:
    history += '**HISTORICAL — ' + label + '; completed by PR206 merge4714/adoption5b6e, not current pending work.**\n\n' + line + '\n\n'
text = text.rstrip() + history
assert text.count('PR206 CURRENT VERIFIED MERGED AND CANONICALLY ADOPTED.') == 1
assert 'PR206 CURRENT COMPONENT ACCEPTED / READY FOR VERIFIED MERGE.' not in text
assert path.read_bytes() == raw
path.write_bytes(text.encode('utf-8'))
(D / 'CHANGES.json').write_text(json.dumps(changes, indent=2, ensure_ascii=False)+'\n', encoding='utf-8')
subprocess.run(['git', '-c', 'core.fsmonitor=false', '-c', 'core.hooksPath=' + str(hooks), '-C', str(R),
                'commit', '--only', '-m', 'Record verified PR206 merge and canonical adoption in current handoff', '--', 'docs/HANDOFF.md'],
               check=True, env={**os.environ, 'GIT_OPTIONAL_LOCKS': '0'})
head, tree = git('rev-parse', 'HEAD', 'HEAD^{tree}').decode().splitlines()
after_tree = metadata(git('ls-tree', '-r', '-z', 'HEAD'))
after_index = metadata(git('ls-files', '--stage', '-z'), index=True)
assert len(after_tree) == 2487 and set(after_tree) == set(before_tree)
assert [name for name in after_tree if after_tree[name] != before_tree[name]] == ['docs/HANDOFF.md']
assert after_index == after_tree
assert git('rev-list', '--parents', '-n', '1', 'HEAD').decode().split() == [head, MERGE]
result = {'status': 'COMMITTED_CANONICAL_HF_ONLY_PENDING_PUSH', 'head': head, 'tree': tree,
          'parent': MERGE, 'changed_paths': ['docs/HANDOFF.md'], 'tracked_count': 2487,
          'non_HF_Git_objects_unchanged': True, 'index_matches_HEAD': True,
          'before_HF_sha256': hashlib.sha256(raw).hexdigest(), 'after_HF_sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
          'changes': len(changes), 'root_merge_proof': root_merge, 'p5_merge_proof': p5_merge,
          'p5_adoption_proof': adoption, 'no_source_read_or_mutation': True,
          'no_global_status_or_sync': True, 'hooks_disabled_for_document_commit': True,
          'phase5_phase6': 'OPEN', 'next': 'PR207 dependency integration/current qualification'}
(D / 'COMMIT_RESULT.json').write_text(json.dumps(result, indent=2)+'\n', encoding='utf-8')
print(json.dumps(result))
