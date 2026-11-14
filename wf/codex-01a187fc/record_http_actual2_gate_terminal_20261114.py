"""Records-only terminal handoff for the Root-owned actual2 orchestration."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import subprocess
import sys

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-portal-http-runtime'
H = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1'
HEAD = '72c0db43a02c157e10201f62feb9fcc9067ad3f0'
TREE = 'f85c37b82d1ae76b97716a7ec66d25793f369869'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
assert len(sys.argv) == 2 and sys.argv[1] in {'pg', 'focused'}
stage = sys.argv[1]
git = lambda *args: subprocess.check_output(['git', *args], cwd=W, text=True).strip()
assert git('branch', '--show-current') == 'codex/p6-portal-http-runtime'
expected_writable_head = HEAD if stage == 'pg' else 'db950356b3cb456585272f481c6c01f138fae368'
assert git('rev-parse', 'HEAD') == expected_writable_head
assert not git('status', '--porcelain=v1')
assert not git('diff', '--cached', '--name-only')
if stage == 'focused':
    assert git('diff', '--name-only', HEAD, 'HEAD').splitlines() == ['docs/HANDOFF.md']
out = H / ('actual2-current-pregate-v1' if stage == 'pg' else 'actual2-failed-new-affected8-preparation-v1/DIAG-P6-HTTP-ACTUAL2-REPAIR8-A') / 'TERMINAL_HANDOFF_RECORD.json'
assert not out.exists()
cp = H / 'actual2-repair-author-v1/checkpoint-001-final-source3/CHECKPOINT.json'
assert sha(cp.read_bytes()) == '379a83cc7fd376bd27caa8eb7e63f0fd428edf90eb1c6a1992f302ae0aeb6917'
sources = json.loads(cp.read_text(encoding='utf-8'))['sources']
assert all(sha((W / name).read_bytes()) == pin for name, pin in sources.items())
pg_path = H / 'actual2-current-pregate-v1/RESULT.json'
pg = json.loads(pg_path.read_text(encoding='utf-8'))
assert pg['head'] == HEAD and pg['tree'] == TREE
assert pg['included_RAW_and_all_metadata_before_after_exact']
assert pg['physical_included_count'] == pg['git_metadata_count'] == 2542
assert pg['tool_sha256'] == '3da9edf5b6d2d97064aad9a93ee663cfe420ef5da864555a432aeb31927206d7'
pg_good = pg['exit'] == 0
terminal = {'stage': stage, 'frozen_source_head': HEAD, 'frozen_source_tree': TREE,
            'pregate_result': str(pg_path.relative_to(R)).replace('\\', '/'),
            'pregate_sha256': sha(pg_path.read_bytes()), 'pregate': pg,
            'source3_pins': sources, 'source3_held': True,
            'old_normal66': 'RED12608PASS2FAIL/CLEAN/f8c61256; B_NEVERSTARTED',
            'native_and_full_phase': 'OPEN; no runtime/native/merge/phase credit from PG'}
if stage == 'pg':
    status = 'CURRENT_DEFAULT_PG_GREEN' if pg_good else 'CURRENT_DEFAULT_PG_RED_STOP'
    detail = ('Original3da default PG exit0/GREEN, all2542 RAW+Git/index beforeafter exact; '
              if pg_good else 'Original3da default PG RED; dependent diagnostic8 NOTSTARTED; ')
    detail += 'H/actual2-current-pregate-v1/RESULT.json SHA' + sha(pg_path.read_bytes()) + '. '
    detail += ('Next ONLY original845/4ce sixvalidatedselectors/eightcases e2103eb4: failed2/new3/affected safeoperand2/healthy1, AFTERthis terminalrecordcommit+push. '
               if pg_good else 'Root actualfailure diagnosis/sourceclaim required; no sourcefix lease. ')
    arabic = ('نجح فحص التهيئة الأصلي على المصدر المقفول مع ثبات الملفات٢٥٤٢ قبل الفحص وبعده؛ الحالات الثماني الفاشلة والجديدة والمتأثرة لم تبدأ بعد.'
              if pg_good else 'أخفق فحص التهيئة الأصلي؛ توقفت الحالات الثماني التابعة ولم يبدأ أي تشغيل إضافي، والمصدر مقفول لتشخيص السبب.')
else:
    assert pg_good
    run = H / 'actual2-failed-new-affected8-preparation-v1/DIAG-P6-HTTP-ACTUAL2-REPAIR8-A'
    result_path = run / 'ROOT_ACTUAL_RESULT.json'
    result = json.loads(result_path.read_text(encoding='utf-8'))
    report = json.loads((run / 'actual-results/summary.json').read_text(encoding='utf-8'))['steps']['pytest-A']['report']
    assert result['head'] == HEAD and result['tree'] == TREE
    assert result['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED'
    assert result['scope'] == 'DIAGNOSTIC_NOT_QUALIFYING'
    assert result['included_RAW_and_all_metadata_before_after_exact']
    absence_path = run / 'OWNED_LABEL_ABSENCE.json'
    absence = json.loads(absence_path.read_text(encoding='utf-8'))
    assert absence['exit'] == 0 and absence['stdout'] == '' and absence['stderr'] == ''
    assert absence['label'] == result['label']
    good = (result['exit'] == 0 and result['outcomes'] == {'passed': 8}
            and result['verdict'] == 'GREEN' and result['failures'] == []
            and result['skips'] == {} and result['deselected'] == 0
            and report['skip_ids'] == {} and report['skips'] == {}
            and report['failures'] == [] and report['exit_status'] == 0)
    status = 'DIAGNOSTIC8_PASS_SOURCE_HOLD' if good else 'DIAGNOSTIC8_RED_STOP'
    terminal.update({'actual_result_path': str(result_path.relative_to(R)).replace('\\', '/'),
                     'actual_result_sha256': sha(result_path.read_bytes()), 'actual_result': result,
                     'owned_label_absence_sha256': sha(absence_path.read_bytes())})
    detail = ('Original845/unchanged4ce diagnostic8 ACTUAL8PASS0FAIL/CLEAN; '
              if good else 'Original845/unchanged4ce diagnostic8 ACTUAL_RED/STOP; ')
    detail += 'frozen72c0/Tf85/all2542 RAW+Git/index exact; strictda27 ROOT ' + sha(result_path.read_bytes()) + ', exactownedlabelabsent. '
    detail += 'Scope ONLY failed2/new3/oldaffected safeoperand2/genuinehealthy1; the3 previously passing controls were rechecked because constructor inputs changed, no blanket12608 replay/B/remainingold52. Root qualifies further constructor-affected scope/integration197; source3 HOLD. '
    arabic = ('نجحت الحالات الثماني المحددة فعليًا علىLinux مع التنظيف وثبات المصدر؛ شملت٣ حالات ناجحة سابقًا تأثرت بتغيير التهيئة، دون إعادة الفحص الشامل. بقي إخفاق الفحص السابق محفوظًا والمصدر مقفولًا حتى تحديد بقية النطاق المتأثر والدمج.'
              if good else 'أخفقت حالات من النطاق الثماني المحدد؛ حُفظت النتائج والتنظيف وثبات المصدر، وتوقف التوسع حتى تشخيص السبب تحت مالك الإصلاح.')
terminal['status'] = status
path = W / 'docs/HANDOFF.md'
raw = path.read_bytes()
text = raw.decode('utf-8')
lines = text.splitlines()
nows = [line for line in lines if ' TO ROOT / CODEX-P5: PORTALHTTPRUNTIME ACTUAL2 ' in line]
rows = [line for line in lines if line.startswith('| P6 actual browser HTTP pairing and private read |')]
summaries = [line for line in lines if line.startswith('- انتهى فحصHTTP الأوسع')]
assert len(nows) == len(rows) == len(summaries) == 1
now = ('ANSWER ' + datetime.now(timezone.utc).isoformat() + ' TO ROOT / CODEX-P5: PORTALHTTPRUNTIME ACTUAL2 '
       + status + '; SBox/win-naji/SAME195 HTTPW RECORDS_ONLY Git/index/HF; source3HOLD/CP379a83/staticd1a4/proof71b4/inverseab2. '
       + detail + 'Root independent ACTUAL2_FINAL3_SOURCE_REVIEW b9c0920e SOURCE_ONLY_CLOSED0. '
       'Original NORMAL66-A12608PASS2FAIL/CLEAN/f8c61256/eac169/all2542 remainsRED; B NEVERSTARTED. '
       'Source3 init0e1/app165/test12e, immutable safeoperands/originalguards/old52/factory3/security/APP2 unchanged. '
       'Previous static/helper/prewrite failures retained at author evidence; no waiver or relabel. '
       'Disable197/frozen666/healthyfae and healthz2e46 separate Root-owned, no edits/integration by SBox. '
       'Originalsync59083LOCKHELD1/no mirrorcredit; native/default/cohort/finalIR/wholegates/verifiedmerge/release/deploy/full6 OPEN.')
row = ('| P6 actual browser HTTP pairing and private read | RootCodex01a1d35d-6f16 / SBox records-only actual2 '
       '+ownTaskGitHF / win-naji; [Draft195](https://github.com/prositesa/crypto/pull/195) | '
       + status + '; source72c0/Tf85/2542, CP379a83/staticd1a4/source3HOLD. '
       + detail + 'Original66-A12608P2F/f8 RED preserved/BSTOP; native/full6 OPEN. |')
summary = ('- انتهى فحصHTTP الأوسع بـ١٢٦٠٨ نجاحات وإخفاقين مع اكتمال التنظيف وثبات المصدر؛ الجزءB لم يبدأ. '
           'أُصلح وصف الخطط ونداء التحقق عند الاستيراد دون تخفيف الحراس، ونجح الفحص الثابت. '
           + arabic + ' تعطيل197 وفحوصه الأخرى وVERSION والتشغيل الأصلي والقبول الكامل٦ باقية تحت مالكيها.')
text = text.replace(nows[0], now, 1).replace(rows[0], row, 1).replace(summaries[0], summary, 1)
assert path.read_bytes() == raw
path.write_text(text, encoding='utf-8', newline='\n')
terminal.update({'handoff_before_sha256': sha(raw), 'handoff_after_sha256': sha(path.read_bytes()),
                 'recorded_utc': datetime.now(timezone.utc).isoformat()})
out.write_text(json.dumps(terminal, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'status': status, 'handoff_sha256': sha(path.read_bytes()),
                  'record_sha256': sha(out.read_bytes())}, ensure_ascii=False))
