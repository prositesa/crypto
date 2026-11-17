from pathlib import Path
import datetime
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-public-bootstrap-template'
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1'
G = B / 'safe-public-bootstrap-template-v1/authoritative-fullgate-v1'
E = B / 'safe-public-bootstrap-template-v1/fullgate-current-hf-v1'
OLD = '0a063a6629feb3bd5148e29b2c4b449602d4a766'
BR = 'codex/p6-public-bootstrap-template'


def git(w, *args, data=None):
    return subprocess.run(['git', '-C', str(w), *args], input=data,
                          capture_output=True, check=True).stdout


def out(w, *args):
    return git(w, *args).decode('utf-8').strip()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


rr = (G / 'ROOT_ACTUAL_RESULT.json').read_bytes()
actual = json.loads(rr)
ir_raw = (G / 'independent-terminal-review-v1/RESULT.json').read_bytes()
assert sha(ir_raw) == 'c88b0f0762d9cfd75ed27a383497e19d17a8d0479a8c84b7994bc6c5b947ee08'
assert actual['head'] == OLD and actual['exit'] == 0
assert actual['summary']['verdict'] == 'GREEN' and not actual['summary']['findings']
assert actual['included_RAW_and_all_metadata_before_after_exact']
assert actual['before_sha256'] == actual['after_sha256']
assert actual['summary']['counts'] == {'pytest-A': {'passed': 56708, 'skipped': 1},
                                      'pytest-B': {'passed': 56708, 'skipped': 1}}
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
canonical = out(R, 'rev-parse', 'HEAD')
canonical_hf = (R / 'docs/HANDOFF.md').read_bytes()
assert canonical_hf == git(R, 'show', canonical + ':docs/HANDOFF.md')
lines = canonical_hf.decode('utf-8').splitlines()
stamp = datetime.datetime.now(datetime.UTC).isoformat()
ids = [i for i, line in enumerate(lines) if line.startswith('ANSWER ') and 'PUBLIC_BOOTSTRAP_SAFE_REAUTHOR CURRENT' in line]
assert len(ids) == 1
lines[ids[0]] = (f'ANSWER {stamp} TO ROOT / CODEX-P5 / CLAUDE: PUBLIC_BOOTSTRAP_SAFE_REAUTHOR CURRENT '
    'ACTUAL_FULL_HOST_GATE_GREEN_SAFE_CURRENT_PG_RUNNING_NOT_MERGE_READY. '
    f'Original845 nondiagnostic GATE-P6-PUBLIC-BOOTSTRAP203-0A063 on0a063/T51962/2487 terminalexit0; ROOTsha{sha(rr)} '
    'atB/safe-public-bootstrap-template-v1/authoritative-fullgate-v1. BothFULLlegs each56708PASS/1exactapprovedrouterlatencyskip/1unchangeddefaultprobedeselection; '
    'strictRuff2020/Mypy1977/import32/lockverificationPASS. FullRAW/index/HEADbeforeafter5f086f exact; all7archives byteexactG/F/canonical. '
    'NonauthorterminalIRc88b0f07 C0; summaryheadunknown retained/sourcebindingvia845receipt+RAW. Originalx864ROOT41b1/nativeARM4ROOT4f0a retained on1dc8, no replay/retag. '
    'OldPG3a74 observedexit0 remains historicalinputprivacyUNQUALIFIED; old007735 notdeclassified/read. '
    'Newprivate951/b566/d01 policy4fac/IR2e59+35f runningACTUALdefaultPG203 in separateF0a atpg3-prep/actual-pg, frozenorigin534302/defaultbasee93e; noRESULTyet/no PG GREEN claim. '
    'Main/originpublicationHOLD whileactualPG active; currentremote-docinputs qualificationseparate. '
    'NEXT terminalnewPG/source/toolproof, currentdocinput/exactmergehead qualification andRootP5verifiedordinarymerge. Fullphase5/6OPEN; no nativewholegate/deploy/phaseacceptance claimed.')
ids = [i for i, line in enumerate(lines) if line.startswith('| P6 safe public bootstrap template |')]
assert len(ids) == 1
lines[ids[0]] = ('| P6 safe public bootstrap template | RootCodex01a1d35d-6f16 /win-naji; Draft203; Root-P5 verifiedmerge | '
    'FullHOST0a063 actualGREEN: toolsPASS/A+B each56708P+1approvedskip; all2487RAW/indexheld, archivesexact, terminalIRc88b C0. '
    'ActualprivatecurrentPG203 RUNNING separateF/source0a; noresult/merge-ready yet. PriorhistoryPGinputUNQUALIFIED retained. '
    'Currentdocinputs/exacthead thenverifiednormalmerge; x864+ARM4 retained; no full5/6acceptance. |')
ids = [i for i, line in enumerate(lines) if line.startswith('| Phase 6 full closure (then7then8) |')]
assert len(ids) == 1
lines[ids[0]] = ('| Phase 6 full closure (then7then8) | RootCodex01a1d35d-6f16 /win-naji; P5 separateRoot priority | '
    'OPEN. Full203hostGREEN56708each+source/archivesheld/IRc88b; newprivatePGactive/docinputs/verifiedmergepending. '
    'Selector206source3C0/currentclaim858/currentgates+3nativecapacitypending, immediateP5/6supportpriority. '
    'Corejoin3+paired13cacheSOURCE_C0 retained/runtimeUNRUN; Native201fixed4literalssourcec1b/58UNRUN. '
    'FullPAPER/startup/save/restart/recover/default/TradeUI/TLS/cohort/wholegates/review/merges/deploy/syncOPEN;7-20pauseduntilfull5/6. |')
ids = [i for i, line in enumerate(lines) if line.startswith('- المرحلة٦ مفتوحة.')]
assert len(ids) == 1
lines[ids[0]] = ('- المرحلة٦ مفتوحة. نجحت بوابة٢٠٣ الكاملة في٥٦٧٠٨حالات بكل مسار، وأُغلقت مراجعة دليلها مع ثبات المصدر والأرشيف. '
    'فحص ماقبل البوابة الحالي جارٍ، وتأهيل نسخة الدمج والدمج المتحقق باقيان. طلب٢٠٦ لدعم الحاويات الثلاث مراجع مصدره ومحجوز بفروعه؛ '
    'فحوصه الحالية وقياس التوازي والدمج باقية. ربط قواعدالبيانات والبث محفوظ بمراجعة مصدر ناجحة دون قبول تشغيل؛ '
    'الأولوية للمسار الكامل في٥، ولا إغلاق معلن لأي من٥و٦.')
after = ('\n'.join(lines) + '\n').encode('utf-8')
E.mkdir(exist_ok=False)
(E / 'HF-before.md').write_bytes(before)
(E / 'CANONICAL-HF-source.md').write_bytes(canonical_hf)
assert hp.read_bytes() == before and out(W, 'rev-parse', 'HEAD') == OLD
hp.write_bytes(after)
oid = git(W, 'hash-object', '-w', '--stdin', data=after).decode().strip()
out(W, 'update-index', '--cacheinfo', '100644,' + oid + ',docs/HANDOFF.md')
assert out(W, 'diff-index', '--cached', '--no-renames', '--name-only', OLD, '--') == 'docs/HANDOFF.md'
tree = out(W, 'write-tree')
head = git(W, 'commit-tree', tree, '-p', OLD,
           data=b'Record complete bootstrap host gate and independent terminal review\n').decode().strip()
out(W, 'update-ref', 'refs/heads/' + BR, head, OLD)
assert out(W, 'diff-tree', '--no-commit-id', '--name-only', '-r', OLD, head) == 'docs/HANDOFF.md'
out(W, '-c', 'pack.window=0', 'push', '--no-thin', 'origin', 'HEAD:refs/heads/' + BR)
assert out(W, 'ls-remote', 'origin', 'refs/heads/' + BR).split()[0] == head
result = {'at': stamp, 'status': 'ACTUAL_FULL_HOST_GATE_AND_TERMINAL_REVIEW_HF_COMMITTED_REMOTE_VERIFIED',
          'parent': OLD, 'head': head, 'tree': tree, 'canonical_hf_source': canonical,
          'actual_fullgate_sha256': sha(rr), 'terminal_review_sha256': sha(ir_raw),
          'only_docs_HANDOFF_changed': True, 'all_nonHF_source_unchanged_from_actual_gate': True,
          'main_origin_refs_untouched': True, 'new_PG': 'RUNNING_NO_RESULT',
          'merge_ready': False, 'phase5_phase6': 'OPEN'}
raw = (json.dumps(result, indent=2) + '\n').encode('utf-8')
(E / 'RESULT.json').write_bytes(raw)
print(json.dumps(result, indent=2), flush=True)
print('RESULT_SHA256', sha(raw), flush=True)
