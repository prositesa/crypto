from pathlib import Path
import hashlib
import json
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
WT = ROOT / '.claude/worktrees/kimi-p8-cli-bundle'
EVIDENCE = ROOT / '.cache/phase8-kimi-assignment-20261106/cli-bundle/main-integration'

def stage(number, name):
    return subprocess.check_output(['git', 'show', f':{number}:{name}'], cwd=WT)

handoff = stage(3, 'docs/HANDOFF.md').decode('utf-8')
lines = handoff.splitlines(keepends=True)
prefix = '- **Phase 7/8 continuation CURRENT '
found = [i for i, line in enumerate(lines) if line.startswith(prefix)]
assert len(found) == 1
lines[found[0]] = lines[found[0]].rstrip() + ' PR143 original source8aacb18fc independent source/test/dependency review CLOSED0 SHA8729b71b; both actual retained bundles/hash and tree independently reconstructed. Acceptance finding P8-BUNDLE-E01 OPEN: original A/B187 summaries head=unknown lack all1640source/archive/image receipt, so exact-source native ACK remains unqualified. Ordinary current-main dependency integration preserves source; current pregate/affected native after resource release NEXT.\n'
prefix = '| Phase 8 Gemini provider continuation |'
found = [i for i, line in enumerate(lines) if line.startswith(prefix)]
assert len(found) == 1
lines[found[0]] = ('| Phase 8 Gemini provider continuation | Codex p78-20261108 / win-naji; successor to stale completed Kimi session_bf64e024 | ACTIVE; PR53 retained gate921/B53/ARM51 source-qualified independently. PR143 original8aacb18fc source/test/dependency review CLOSED0 SHA8729b71b and actual two bundle/tree hashes verified without replay. P8-BUNDLE-E01 OPEN: original native A187/B187 head=unknown; no full1640source/archive/image receipt, so NOT exact-head acceptance. Ordinary current-main dependency integration preserves builder/qualifier/test bytes; current pregate and first qualified affected native scope NEXT after resource release. Full gates/integration/installer/activation/runtime/B12/verified merge/release/full8 OPEN. Docker0/router0; no Claude assignment/shared5/6 source takeover. |\n')
handoff = ''.join(lines)
(WT / 'docs/HANDOFF.md').write_text(handoff, encoding='utf-8', newline='')
answers = stage(3, 'docs/spec/readme-answers.md').decode('utf-8')
old = stage(2, 'docs/spec/readme-answers.md').decode('utf-8')
heading = '## 2026-11-06 — Kimi Code takes the independent Phase 8 Gemini continuation'
assert old.count(heading) == 1
if heading not in answers:
    section = heading + old.split(heading, 1)[1].split('\n## ', 1)[0]
    marker = '## 2026-11-08 - Codex starts and completes phases 7 and 8 without Claude'
    assert answers.count(marker) == 1
    answers = answers.replace(marker, section.rstrip() + '\n\n' + marker, 1)
(WT / 'docs/spec/readme-answers.md').write_text(answers, encoding='utf-8', newline='')
report = WT / 'docs/evidence/phase-8/report.md'
text = report.read_text(encoding='utf-8')
old_intro = 'Independent work continues while Claude owns Phase5 and Kimi Code owns Phase6.'
assert text.count(old_intro) == 1
text = text.replace(old_intro, 'Codex p78-20261108 continues phases7/8 under the user mandate of2026-11-08, without assigning work to Claude; actual shared runtime prerequisites remain.', 1)
text += '''

## Current Codex continuation and independent review, 2026-11-08

Decision P78-CODEX-CONTINUATION-20261108 starts both phases now, preserving their actual
dependencies and every acceptance requirement. Original PR143 source `8aacb18fc` and all
retained bytes/evidence were inspected before takeover; no Kimi source was overwritten.

ONE independent integrated source/test/dependency review on that original source is
**CLOSED0**. Report: `.cache/phase8-kimi-assignment-20261106/cli-bundle/CODEX_INTEGRATED_REVIEW_20261108.json`,
SHA256 `8729b71b55270bdd07f6a6c2e082d7fe364dbd03f970948190db885b16c199f0`.
Both original actual bundles remain62,403,262bytes/SHA256f21b5944, and the reviewer independently
reconstructed canonical tree SHA2561fc73adc without a new build or test replay.

**P8-BUNDLE-E01 remains OPEN:** original native A/B summaries report187PASS each, but both
record `head=unknown`. No original receipt binding all1640 executed source files/archive/image
was found with those runs; host.json binds only three source files. Those original successes
remain historical evidence with that limit and cannot carry an exact-head merge ACK.
This narrows the qualification statement above; no passing result is fabricated or erased.
Current-main dependency integration also changes actual architecture/test/config inputs.
The next native affected run therefore has a concrete source-identity/dependency concern;
it must carry a clean before/after receipt after the current Docker/ARM owners release resources.
No routine qualified GREEN is replayed merely for documentation.

Ordinary current-main integration preserves the PR143 builder/test/package marker and PR53
qualifier/test bytes. HANDOFF uses the current main state plus this review; all original
conflict sides are retained in canonical cache, and Kimi's user-decision section is preserved.
Current pregate/affected native checks, integrated train/full gates, verified merge and all
runtime/installation/activation/B12/release/phase-exit requirements remain OPEN.
'''
report.write_text(text, encoding='utf-8')
for name in ['docs/HANDOFF.md', 'docs/spec/readme-answers.md']:
    assert '<<<<<<<' not in (WT / name).read_text(encoding='utf-8')
unchanged = ['scripts/deploy/build_cli_bundle.py', 'tests/unit/deploy/test_build_cli_bundle.py',
             'scripts/deploy/__init__.py', 'scripts/qualify_agy_artifact.py',
             'tests/unit/scaffold/test_qualify_agy_artifact.py']
proof = {}
for name in unchanged:
    old_bytes = subprocess.check_output(['git', 'show', '8aacb18fc:' + name], cwd=WT)
    now_bytes = (WT / name).read_bytes()
    assert now_bytes == old_bytes, name
    proof[name] = hashlib.sha256(now_bytes).hexdigest()
record = {'status': 'SOURCE_PRESERVED_NATIVE_ACCEPTANCE_OPEN', 'original_head': '8aacb18fc83b97237779f2884257d02e15ce0082',
          'main_parent': subprocess.check_output(['git', 'rev-parse', 'MERGE_HEAD'], cwd=WT, text=True).strip(),
          'unchanged': proof, 'review_sha256': '8729b71b55270bdd07f6a6c2e082d7fe364dbd03f970948190db885b16c199f0',
          'acceptance_finding': 'P8-BUNDLE-E01_OPEN; native187 summaries have unknown HEAD; current affected native/gates UNRUN'}
(EVIDENCE / 'SOURCE_PRESERVATION.json').write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')
subprocess.run(['git', 'add', 'docs/HANDOFF.md', 'docs/spec/readme-answers.md', 'docs/evidence/phase-8/report.md'], cwd=WT, check=True)
subprocess.run(['git', 'commit', '-m', 'merge main into P8 bundle; close source review and preserve identity debt'], cwd=WT, check=True)
