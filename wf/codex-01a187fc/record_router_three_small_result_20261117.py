from pathlib import Path
import datetime
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/c85-targets-standalone'
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1'
P = B / 'router-target-selector-three-small-probe-plan-v1'
E = B / 'router-target-selector-three-small-result-hf-v1'
OLD = '3643db7182de9ca733d3b460be8e0dbbf384922b'
BR = 'claude/p6-router-targets-standalone'


def git(w, *args, data=None):
    return subprocess.run(['git', '-C', str(w), *args], input=data,
                          check=True, capture_output=True).stdout


def out(w, *args):
    return git(w, *args).decode('utf-8').strip()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


rr = (P / 'actual-v1/RESULT.json').read_bytes()
assert sha(rr) == '22e115a3b262d7295a356de998876a75cfb8779486c3bb14035bbc6743b80afe'
actual = json.loads(rr)
audit = P / 'actual-v1/terminal-source-author-audit-v1/FINAL_RESULT_v2.json'
assert sha(audit.read_bytes()) == '1dbf24c1f207cd144273f597935421f232553518972f9e6ed42b00778cc7f769'
assert not actual['errors'] and all(actual['source_raw_before_after'].values())
assert len(actual['results']) == 3
for row in actual['results']:
    assert row['exit'] == 0 and row['summary']['router']['removed'] and row['summary']['complete']
    assert row['receipt']['before']['head'] == '8581406cd165e62e4089b0da31320182c0485a20'
    assert row['receipt']['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED'
    assert row['summary']['steps']['pytest-A']['report']['outcomes'] == {'passed': 3}
    after = actual['after'][row['target']]
    assert after['lock_record']['value'] == '' and after['runs']['names'] == ['.runner.lock']
    assert after['owned_pytest_processes'] == []
assert out(W, 'rev-parse', 'HEAD') == OLD
assert out(W, 'symbolic-ref', '--short', 'HEAD') == BR
assert out(W, 'ls-remote', 'origin', 'refs/heads/' + BR).split()[0] == OLD
metadata = git(W, 'ls-tree', '-r', '-z', OLD)
assert all(row.split(b'\t', 1)[0].split()[-1] != b'007735c8c2f6a76bc7e5788597dbf8b32228b47f'
           for row in metadata.split(b'\0') if row)
assert not out(W, 'diff-index', '--cached', '--no-renames', '--name-only', OLD, '--')
hp = W / 'docs/HANDOFF.md'
before = hp.read_bytes()
assert before == git(W, 'show', OLD + ':docs/HANDOFF.md')
canonical_head = out(R, 'rev-parse', 'HEAD')
canonical_hf = (R / 'docs/HANDOFF.md').read_bytes()
assert canonical_hf == git(R, 'show', canonical_head + ':docs/HANDOFF.md')
lines = before.decode('utf-8').splitlines()
stamp = datetime.datetime.now(datetime.UTC).isoformat()
ids = [i for i, x in enumerate(lines) if x.startswith('ANSWER ') and 'ROUTER_TARGET_SELECTOR_CURRENT' in x]
assert len(ids) == 1
lines[ids[0]] = (f'ANSWER {stamp} TO ROOT / CLAUDE85437152 / CODEX-P5: ROUTER_TARGET_SELECTOR_CURRENT '
    'PR206_ACTUAL_THREE_NATIVE_TARGETS_9PASS_CLEAN_STRICT_THREE_WAY_WORK_OVERLAP_UNPROVEN. '
    'Frozenactualsource858/T3315/2487; original845 diagnostic3realSQLite/fsyncedlock/SystemClock cases eachtest/test2/test3 allPASS0other, '
    'actualresult22e115a3 atB/router-target-selector-three-small-probe-plan-v1/actual-v1, finalaudit1dbf24c1. '
    'Originalreceipts/nativeaarch64/Py3.14.8/all2487RAW+indexbeforeafter3+masterheld/artifactcopies+canonicalreceipts exact; runremovedtrue/afterblanklocks/noownedprocess/privateabsent all3. '
    'RSS93320/94152/94152KiB; sampledcontainermax312397824/309141504/295718912bytes belowactual6/4/4GiB parentcaps; OOM/oomkill/maxdelta0; memory.peakfileUNKNOWN. '
    'Hostwrapperintervalsoverlap36-37s, actualnativejobsPASS; strictthreewaypytest/body/continuousownedPIDworkoverlapUNPROVEN. '
    'Withdrawestimated2.98sstepoverlapbound becauseunmeasuredpreparation; no threeheavycapacityPASS/noautomaticrepeat. '
    'OriginaldriverOPEN4/repairV2OPEN1/v3mutablemasterbug preserved; finalv4sourceIR eea0/driver88ecd/metrics19e3 held. '
    'RootALREADYRELEASEDnativequeue tofirstheavyP5afterterminalclean; no prod.2/RouterOS/LIVE/paid/paused7-20. '
    'NEXT currentprivatePG206/fullaffected7A+B x86+native/exactdependency andverifiedordinarymerge underONE-FINAL-TRAIN; '
    'privatePG203stillRUNNING/mainoriginHOLD. Native201/core/paired preservedseparate; full5/6OPEN.')
ids = [i for i, x in enumerate(lines) if x.startswith('| P56 standalone router target selector |')]
assert len(ids) == 1
lines[ids[0]] = ('| P56 standalone router target selector | Claude854 supplier /RootCodex01a1d35d-6f16 +p6_http_source capacity /Root-P5 verifiedmerge | '
    'Actualfrozen858 native3targetsx3cases=9PASS/CLEAN, RAW3+masterheld/removedblanklocks/noOOM; result22e1/finalaudit1dbf. '
    'Strict3wayworkoverlapUNPROVEN/no3heavycapacityPASS; no blindrepeat. Hardwarequeue returnedP5. '
    'CurrentprivatePG206/fullaffected7x86+native/exactdependency thenverifiedordinarymerge;203PGactive/originmainhold; no full206GREEN/phaseclosure. |')
ids = [i for i, x in enumerate(lines) if x.startswith('- المرحلة٦ مفتوحة.')]
assert len(ids) == 1
lines[ids[0]] = ('- المرحلة٦ مفتوحة. نجحت بوابة٢٠٣ الكاملة ومراجعة دليلها، وسُوّيت وثائق فرعها معmain؛ فحصها القبلي الجاري والدمج المتحقق باقيان. '
    'نجحت٩اختبارات فعلية موزعة على حاويات الراوتر الثلاث، وثبت تنظيفها وثبات المصدر وعدم تسجيل نفاد ذاكرة. '
    'التداخل الفعلي بين أعمال الاختبارات الثلاثة لم يثبت، ولا يُعد نجاحها قبولًا لثلاثة أحمال ثقيلة أوإغلاقًا للمرحلة. '
    'فحوص٢٠٦ الحالية والدمج وبقية مسار٥والقبول الكامل باقية؛ أُعيدت أولوية الراوتر لمسار٥.')
after = ('\n'.join(lines) + '\n').encode('utf-8')
E.mkdir(exist_ok=False)
(E / 'HF-before.md').write_bytes(before)
assert hp.read_bytes() == before and out(W, 'rev-parse', 'HEAD') == OLD
hp.write_bytes(after)
oid = git(W, 'hash-object', '-w', '--stdin', data=after).decode().strip()
out(W, 'update-index', '--cacheinfo', '100644,' + oid + ',docs/HANDOFF.md')
assert out(W, 'diff-index', '--cached', '--no-renames', '--name-only', OLD, '--') == 'docs/HANDOFF.md'
tree = out(W, 'write-tree')
head = git(W, 'commit-tree', tree, '-p', OLD,
           data=b'Record nine native target passes and unproven three-way work overlap\n').decode().strip()
out(W, 'update-ref', 'refs/heads/' + BR, head, OLD)
out(W, '-c', 'pack.window=0', 'push', '--no-thin', 'origin', 'HEAD:refs/heads/' + BR)
assert out(W, 'ls-remote', 'origin', 'refs/heads/' + BR).split()[0] == head
result = {'at': stamp, 'status': 'NATIVE9_PASS_CLEAN_OVERLAP_UNPROVEN_HF_COMMITTED_REMOTE_VERIFIED',
          'parent': OLD, 'head': head, 'tree': tree, 'only_HF_changed': True,
          'actual_source': '8581406cd165e62e4089b0da31320182c0485a20', 'actual_result_sha256': sha(rr),
          'audit_sha256': sha(audit.read_bytes()), 'capacity_three_heavy': 'UNPROVEN',
          'hardware_queue_released_to_P5': True, 'main_origin_refs_untouched': True,
          'phase5_phase6': 'OPEN', 'merge_ready': False}
raw = (json.dumps(result, indent=2) + '\n').encode('utf-8')
(E / 'RESULT.json').write_bytes(raw)
print(json.dumps(result, indent=2), flush=True)
print('RESULT_SHA256', sha(raw), flush=True)
