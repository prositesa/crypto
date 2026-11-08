from pathlib import Path
import hashlib
import json
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
WT = ROOT / '.claude/worktrees/kimi-p8-cli-bundle'
EVIDENCE = ROOT / '.cache/phase8-kimi-assignment-20261106/cli-bundle/installed-tree'
expected = {'scripts/deploy/build_cli_bundle.py': 'f3f355e0d2bb6f6a688977f90092695acf78ff71b84409f509f0a64e616a2a7c',
            'tests/unit/deploy/test_build_cli_bundle.py': 'e792bcabb1d0b77213922df2f4e7d50a7f8360f462343f631061781aed445827'}
for name, digest in expected.items():
    assert hashlib.sha256((WT / name).read_bytes()).hexdigest() == digest
review = EVIDENCE / 'CODEX_DELTA_REVIEW.json'
assert hashlib.sha256(review.read_bytes()).hexdigest() == 'bc09a6dcc1c705609022dec48b75bbf0e6af590b9b2c6a8a6dbf3a5620f6a76c'
host = json.loads((EVIDENCE / 'HOST-DELTA-FIRST.json').read_text(encoding='utf-8'))
assert host['exit'] == 0 and host['unchanged'] is True
p = WT / 'docs/HANDOFF.md'
before = p.read_bytes()
lines = before.decode('utf-8').splitlines(keepends=True)
replacements = {
    '- **Phase 7/8 continuation CURRENT ': '- **Phase 7/8 continuation CURRENT (2026-11-08 05:32 UTC; Codex p78-20261108 / win-naji):** Both phases ACTIVE without Claude under user mandate. P7 fixed-pin producer authored separately in codex/p7-cli-bundle; actual binary250798072/SHA24caa and manifest64f5 retained, HOST failures/corrected scope and native debt remain explicit. P8 PR143 original source review8729 CLOSED0; ordinary current-main integration257cb preserves original qualifier/source. Measured actual IMAGE4c8e tree contract uses brain.cli.tree.v1/bin0755/file0555/no LF, distinct from old artifact trader.cli-tree.v1. Same-goal builder now adds explicitly separate installed-tree candidate metadata; original8function bodies/oldtests held. Delta sourcef3f355e0/teste792bcab, Ruff/format/mypy2 GREEN; changed/new HOST5PASS0.73s/raw3dd5fe1c with before/after hashes, NOT native. ONE integrated review plus delta CLOSED0 bc09a6dc. E01 old A187/B187 head=unknown/fullsource identity gap stays OPEN; old f21b bundles remain original historical artifacts because new manifest changes output. NEXT current pregate and source-qualified affected2paths after native resource release, actual input rebuild/result, then integrated train/fullgates/verified merge/release/runtime/B12/formalexit. Docker0/router0 while other5/6 owners hold exclusive resources. No IMAGE/shared5/6 lease, install/activation/pin/provider call or phase closure.',
    '| Phase 8 Gemini provider continuation |': '| Phase 8 Gemini provider continuation | Codex p78-20261108 / win-naji; successor Kimi; SAMEPR143 | CURRENT sourcef3f355e0/teste792bcab adds actual IMAGE-compatible installed-tree CANDIDATE, logical artifact tree unchanged. Statics2 GREEN + HOST new4/affected1=5PASS0.73s/raw3dd5; original integrated source review8729 + delta bc09 CLOSED0. Original A187/B187 source identity E01 OPEN; old f21b bundles historical, new candidate metadata changes output. Current pregate/affected native2paths/current full x86+ARM/train/verifiedmerge/installer/activation/runtime/B12/release/full8 OPEN. Docker0/router0, no Claude/source takeover. |',
}
for prefix, replacement in replacements.items():
    found = [i for i, line in enumerate(lines) if line.startswith(prefix)]
    assert len(found) == 1
    lines[found[0]] = replacement + '\n'
text = ''.join(lines)
prefix = '- المرحلتان٧و٨:'
ls = text.splitlines(keepends=True)
found = [i for i, line in enumerate(ls) if line.startswith(prefix)]
assert len(found) == 1
ls[found[0]] = '- المرحلتان٧و٨: حزمةClaudeأُلفت وتحت المراجعة؛ حزمةGeminiأصبحت تحمل بصمة تركيب مرشحة مطابقة للمشغّل، ونجحت٥حالاتWindowsالمتأثرة ومراجعتها. فحوصLinuxوالراوتر والتركيب الفعلي والتشغيل والقبول الكامل باقية؛ لا تكليف لكلاودي.\n'
assert p.read_bytes() == before
p.write_text(''.join(ls), encoding='utf-8', newline='')
report = WT / 'docs/evidence/phase-8/report.md'
with report.open('a', encoding='utf-8') as stream:
    stream.write('''

### Current consumed IMAGE tree contract and builder delta

Source-contract measurement found an actual producer/consumer difference: protected IMAGE
`ff528ede3c033f7fc7953ddf6813228613dc63f1:deploy/router/brain_root_policy.py::tree_sha256`
(module SHA2564c8e9922) uses compact ASCII JSON `["brain.cli.tree.v1", rows]`, NO LF,
with directory rows and integer immutable modes. The logical artifact inventory above uses
`trader.cli-tree.v1`, mode0755 and JSON+LF; it cannot be copied into the runtime tree pin.

The builder now preserves that original logical digest and adds separately named
`installed_tree_format`, `installed_tree_inventory` and `installed_tree_sha256` CANDIDATE
fields for exactly the original qualifier's single `bin/agy` layout: bin0755, agy0555.
Other layouts refuse; no generic guessed installation is accepted. Actual root ownership,
filesystem measurement, trusted pin publication and activation remain unqualified.
The result still says installed=false and executed=false.

Source SHA256f3f355e0d2bb6f6a688977f90092695acf78ff71b84409f509f0a64e616a2a7c;
test SHA256e792bcabb1d0b77213922df2f4e7d50a7f8360f462343f631061781aed445827.
Ruff/format/strictmypy2 pass. New4 plus actually affected original reproducibility1:
HOST Windows5PASS0.73s, raw3dd5fe1cbcd96302aa2ec85d0885693195b6ce4dfd623dbeb664ddf779f37ee2,
with source hashes held. This is not Linux/ARM acceptance.
Original eight product function bodies and every original test/helper body are preserved.
The same integrated source review is supplemented by CLOSED0 delta review
`installed-tree/CODEX_DELTA_REVIEW.json`, SHA256bc09a6dcc1c705609022dec48b75bbf0e6af590b9b2c6a8a6dbf3a5620f6a76c.
Original f21b bundles remain historical; new metadata intentionally changes packed bytes.
Current pregate, affected native2paths, original E01 source-identity debt and full phase gates
remain OPEN; no old result is retroactively upgraded.
''')
subprocess.run(['git', 'add', *expected, 'docs/HANDOFF.md', 'docs/evidence/phase-8/report.md'], cwd=WT, check=True)
subprocess.run(['git', 'commit', '-m', 'feat(p8): bind bundle candidate to the consumed IMAGE tree contract'], cwd=WT, check=True)
subprocess.run(['git', 'push', 'origin', 'kimi/p8-cli-bundle'], cwd=WT, check=True)
