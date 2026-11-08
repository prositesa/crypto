from pathlib import Path
import hashlib
import json
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
P7 = ROOT / '.claude/worktrees/codex-p7-cli-bundle'
P8 = ROOT / '.claude/worktrees/kimi-p8-cli-bundle'

def git(wt, *args):
    return subprocess.check_output(['git', *args], cwd=wt, text=True, encoding='utf-8').strip()

state = (
    '- **Phase 7/8 continuation CURRENT (PAUSED by user 2026-11-08 05:36 UTC; Codex p78-20261108 / win-naji):** '
    'User says stop7/8 until5/6 complete, superseding the earlier start-now priority; no further implementation, builds, native/full gates, merges or deployment for7/8 until that prerequisite or explicit user resume. '
    'P7 source e8679f09a on codex/p7-cli-bundle pushed; fixed approved official offline rawELF builder sourced556f39f/test895659c0, measured Windows stat correction/lesson67 in SAME source commit. '
    'HOST initial10PASS19FAIL retained; failed17+new2+affected1=20PASS plus9 unchanged earlier pass reused; symlink2 WinError1314/nativeUNRUN. '
    'Final Ruff/format/mypy2 and current clean pregate STATIC GREEN1path; source/test/consumer review670de574 CLOSED0. '
    'Actual approved manifest64f5 and binary250798072/SHA24caa saved as data; actual two-build proof UNRUN; P7 DraftPR not yet created. '
    'P8 SAMEPR143 source b6941e0e4 pushed; ordinary main integration257 + separate actual IMAGE brain.cli.tree.v1 installed-tree candidate, artifact digest distinct. '
    'HOST new4+affected1=5PASS/raw3dd5; Ruff/format/mypy2/current clean pregate STATIC GREEN2paths, original source review8729+delta bc09 CLOSED0. '
    'Old A187/B187 E01 fullsource identity gap stays OPEN; original f21b bundles are historical after metadata change. '
    'Docker0/router0; all Codex helpers completed and no7/8 native/build process launched. '
    'Preserve existing5/6 ownership/resources; no Claude task assigned. '
    'RESUME only after actual full5/6 closure: refresh source/dependency claims without replay, create P7 bounded DraftPR, qualify current affected native P7 whole1/P8 whole2 with before/after receipts, then actual two-build proof, remaining installer/activation/runtime/S01-S26/mutations/B12/current full gates/integrated train/verified merge/release/formalexit. '
    'Neither7 nor8 is complete. Evidence existing continuation-20261108 and phase8-kimi-assignment-20261106/cli-bundle; sync LOCK_HELD/pending, no override or full ignored-mirror completion claimed.'
)
rows = {
    '| Phase 7 Claude provider continuation |': '| Phase 7 Claude provider continuation | Codex p78-20261108 / win-naji; codex/p7-cli-bundle | PAUSED by user2026-11-08 until FULL5/6 complete. Source e8679f09a pushed; new fixed-pin offline builderd556/test895 + measured Windows lesson67; source review670de574 CLOSED0, final statics/current clean pregate STATIC GREEN1path. HOST repaired20+reused9, symlink2 nativeUNRUN; original failures saved. Actual vendor binary/manifest local, actual two-build proof UNRUN; P7 DraftPR not yet created. NEXT after5/6 verify closure and current claims, create bounded DraftPR, native whole1 with receipt, actual builds then remaining full runtime/gates/train/merge/release/B12/exit. Full7 OPEN; Docker0/router0, no Claude assignment. |',
    '| Phase 8 Gemini provider continuation |': '| Phase 8 Gemini provider continuation | Codex p78-20261108 / win-naji; SAMEPR143 | PAUSED by user2026-11-08 until FULL5/6 complete. Source b6941e0e4 pushed adds actual IMAGE-compatible installed-tree candidate; HOSTnew4+affected1=5PASS/raw3dd5, statics/current clean pregate STATIC GREEN2paths; source review8729+delta bc09 CLOSED0. E01 old A187/B187 lack fullsource identity, no exact-head acceptance; old f21b bundles historical. NEXT after5/6 source/dependency refresh, native whole2 with receipt, actual current two-build proof; installer/activation/runtime/B12/full x86+ARM/train/merge/release/full8 OPEN. Docker0/router0; no Claude assignment/shared5/6 takeover. |',
}
summary = '- المرحلتان٧و٨: موقوفتان بطلب المستخدم حتى تكتمل٥و٦. مصدر الحزمتين محفوظ ومرفوع، والمراجعات والفحوص الساكنة الحالية ناجحة؛ فحوصLinuxوالراوتر والبناء الفعلي والتركيب والتشغيل والقبول الكامل ما زالت مفتوحة. لا عمل جديد عليهما الآن.\n'

def update_handoff(wt):
    p = wt / 'docs/HANDOFF.md'
    before = p.read_bytes()
    lines = before.decode('utf-8').splitlines(keepends=True)
    replacements = {'- **Phase 7/8 continuation CURRENT ': state, **rows,
                    '- المرحلتان٧و٨:': summary.rstrip()}
    for prefix, replacement in replacements.items():
        found = [i for i, line in enumerate(lines) if line.startswith(prefix)]
        assert len(found) == 1, (str(wt), prefix, len(found))
        lines[found[0]] = replacement + '\n'
    assert p.read_bytes() == before
    p.write_text(''.join(lines), encoding='utf-8', newline='')

final_heads = {}
for wt, branch, report_path in [(P7, 'codex/p7-cli-bundle', 'docs/evidence/phase-7/report.md'),
                                 (P8, 'kimi/p8-cli-bundle', 'docs/evidence/phase-8/report.md')]:
    assert not git(wt, 'status', '--porcelain'), str(wt)
    update_handoff(wt)
    with (wt / report_path).open('a', encoding='utf-8') as out:
        out.write('\n\n## User pause, 2026-11-08 05:36 UTC\n\n'
                  'The user stopped Phase7/8 work until full Phases5/6 complete. Source and all original\n'
                  'failures/results remain preserved. Current clean pregate is STATIC GREEN only; its\n'
                  'printed affected native leg has not started. No new native/full gate, actual build,\n'
                  'install, activation, merge or deployment proceeds during this pause. Resume from\n'
                  'the exact current HANDOFF next step only after actual full5/6 closure or an explicit\n'
                  'user resume. This phase remains OPEN, not accepted or complete.\n')
    subprocess.run(['git', 'add', 'docs/HANDOFF.md', report_path], cwd=wt, check=True)
    subprocess.run(['git', 'commit', '-m', 'docs: pause phases 7 and 8 until full 5 and 6 closure'], cwd=wt, check=True)
    subprocess.run(['git', 'push', 'origin', branch], cwd=wt, check=True)
    final_heads[branch] = git(wt, 'rev-parse', 'HEAD')

assert not git(ROOT, 'status', '--porcelain')
update_handoff(ROOT)
p = ROOT / 'docs/HANDOFF.md'
before = p.read_bytes()
text = before.decode('utf-8')
lines = text.splitlines(keepends=True)
found = [i for i, line in enumerate(lines) if line.startswith('| 143 |')]
assert len(found) == 1
lines[found[0]] = ('| 143 | `kimi/p8-cli-bundle` | ' + final_heads['kimi/p8-cli-bundle'][:9] +
                   ' | Codex p78 successor to Kimi | Phase8 builder paused until full5/6; sourceb694, current static GREEN/native OPEN |\n')
assert p.read_bytes() == before
p.write_text(''.join(lines), encoding='utf-8', newline='')
answers = ROOT / 'docs/spec/readme-answers.md'
with answers.open('a', encoding='utf-8') as out:
    out.write('\n\n## 2026-11-08 - Pause phases 7 and 8 until phases 5 and 6 finish\n\n'
              'The user said: «وقف شوي لين يخلص ٥ و ٦». '
              'Decision P78-PAUSE-UNTIL-P56-20261108 stops Codex Phase7/8 implementation, builds, checks, merges and deployment until actual full closure of5/6, or a later explicit user resume. '
              'This supersedes the start-now priority of P78-CODEX-CONTINUATION-20261108; it preserves all current7/8 source/evidence and the requirement to complete them without assigning work to Claude when resumed. '
              'Existing5/6 owners continue independently. No phase is declared complete, no passed work is replayed, no schedule/takeover service is installed and no additional authority is granted.\n')
subprocess.run(['git', 'add', 'docs/HANDOFF.md', 'docs/spec/readme-answers.md'], cwd=ROOT, check=True)
subprocess.run(['git', 'commit', '-m', 'docs: honor user pause of phases 7 and 8 pending full 5 and 6'], cwd=ROOT, check=True)
subprocess.run(['git', 'push', 'origin', 'main'], cwd=ROOT, check=True)
note = ROOT.parent / '.claude/projects/C--Users-NSDAA-CRYPTO/memory/feedback_continue-without-asking.md'
assert note.exists()
text = note.read_text(encoding='utf-8')
marker = 'P78-PAUSE-UNTIL-P56-20261108'
if marker not in text:
    with note.open('a', encoding='utf-8') as out:
        out.write('\nUser2026-11-08: ' + marker + ' in readme-answers supersedes the same-day start-now priority for7/8. '
                  'Pause those phases until actual full5/6 closure or explicit resume; preserved work and current next steps remain in existing HANDOFF. '
                  'The continuation mandate does not override an explicit pause; no automatic schedule is requested.\n')
record = {'status': 'PAUSED_BY_USER_UNTIL_FULL_P5_P6', 'source_heads': {'P7': 'e8679f09a', 'P8': 'b6941e0e4'},
          'final_doc_heads': final_heads, 'coordination_head': git(ROOT, 'rev-parse', 'HEAD'),
          'Docker': 0, 'router': 0, 'actual_builds_started': False, 'native_checks_started': False,
          'next': 'Verify full5/6 closure before any7/8 work; then HANDOFF exact source-qualified remaining steps',
          'sync': 'end sync required; no lock override; ignored mirror not yet confirmed'}
for path in [ROOT / '.cache/p7-claude-provider/continuation-20261108/PAUSE.json',
             ROOT / '.cache/phase8-kimi-assignment-20261106/cli-bundle/installed-tree/PAUSE.json']:
    path.write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')
print(json.dumps(record))
