from pathlib import Path
import hashlib
import json
import re
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
WT = ROOT / '.claude/worktrees/codex-p7-cli-bundle'
EVIDENCE = ROOT / '.cache/p7-claude-provider/continuation-20261108'
expected = {'scripts/deploy/build_claude_bundle.py': 'd556f39f975f2701bbb79a0c8447e952f06186302ab3eff409a87c907db021db',
            'tests/unit/deploy/test_build_claude_bundle.py': '895659c059107a251b52d6ad41ec8544cb5411c690083bb291ad0ea0565159e3'}
for name, digest in expected.items():
    assert hashlib.sha256((WT / name).read_bytes()).hexdigest() == digest
review = EVIDENCE / 'CODEX_INTEGRATED_REVIEW.json'
assert hashlib.sha256(review.read_bytes()).hexdigest() == '670de5749367ea80ef07b5ade7f99898c4f4a9f01f9b15bfd42cb7a780c0281f'
statics = json.loads((EVIDENCE / 'host-final-static.json').read_text(encoding='utf-8'))
assert statics['before'] == statics['after'] == expected
assert all(row['exit'] == 0 for row in statics['results'])
p = WT / 'AGENTS.md'
before = p.read_bytes()
text = before.decode('utf-8')
assert max(map(int, re.findall(r'^  \((\d+)\)', text, re.M))) == 66
lesson = ('  (67) Path and descriptor stat APIs can expose different timestamp semantics on Windows.\n'
          '  Bind the opened regular file to its path with dev/inode/mode/size/mtime, and compare ctime\n'
          '  only before/after on the same retained descriptor. Measure the same-inode mismatch before\n'
          '  changing a snapshot fence; retain replacement/symlink controls and native qualification.\n')
marker = '- Live coordination between assistants'
assert marker in text
text = text.replace(marker, lesson + marker, 1)
assert p.read_bytes() == before
p.write_text(text, encoding='utf-8', newline='')
p = WT / 'docs/HANDOFF.md'
before = p.read_bytes()
lines = before.decode('utf-8').splitlines(keepends=True)
replacements = {
    '- **Phase 7/8 continuation CURRENT ': '- **Phase 7/8 continuation CURRENT (2026-11-08 05:34 UTC; Codex p78-20261108 / win-naji):** Both phases ACTIVE without Claude; actual prerequisites/gates remain. P7 NEW official fixed-pin offline B10 producer authored in codex/p7-cli-bundle, exact sourced556f39f/test895659c0. Independently enforces approved2.1.292/250798072/SHA24caa, bounded immutable no-follow snapshot, strict JSON/staticELF, deterministic raw-ELF bundle/no overwrite and separate candidate actual IMAGE brain.cli.tree.v1 digest. Actual vendor manifest64f5/binary24caa downloaded as data, never executed. Initial HOST10PASS19FAIL preserved; measured same-inode Windows lstat birthtime vs fstat ctime mismatch repaired with stable path/FD identity and sameFD ctime fence (lesson67 same source commit). Failed17+new2+actually affected positive1 now HOST20PASS0.43s;9 old unchanged passes reused, symlink2 WinError1314 setup remain nativeUNRUN, no fresh31PASS claim. Final Ruff/format/mypy2 GREEN, ONE independent source/test/consumer review CLOSED0 SHA670de574; all source pins held. Current freeze/pregate then actual two-build source-bound proof and affected native NEXT. P8 SAMEPR143 b6941e0e4 candidate IMAGE-compatible metadata delivered, HOSTnew4+affected1=5PASS/raw3dd5, original review8729+delta bc09 CLOSED0, current pregate NEXT; old A187/B187 E01 identity gap OPEN. RootDocker0/router0 while other5/6 owners exclusive; no IMAGE/P5/P6 lease, install/activation/runtime pin/provider/credential/router/LIVE action. Current full x86+ARM/train/verifiedmerge/release/B12/formalexit/full7/8 remain OPEN. Sync LOCK_HELD/pending, no override/mirror-complete claim.',
    '| Phase 7 Claude provider continuation |': '| Phase 7 Claude provider continuation | Codex p78-20261108 / win-naji; codex/p7-cli-bundle | CURRENT new sourced556f39f/test895659c0 fixed approved official offline rawELF bundle producer + actual IMAGE-compatible installed-tree candidate. Ruff/format/mypy2 GREEN; HOST first10P19F retained, measured Windows stat correction then failed17+new2+affected1=20PASS0.43s,9 old unchanged passes reused, native symlink2 OPEN. Source/test/consumer integrated review670de574 CLOSED0. Original PR46 foundation retained. NEXT current clean pregate, actual two-build source proof and affected native; full x86+ARM/train/verifiedmerge/installer/activation/runtime/S01-S26/mutations/B12/release/formalexit/full7 OPEN. Docker0/router0; no Claude assignment. |',
}
for prefix, replacement in replacements.items():
    found = [i for i, line in enumerate(lines) if line.startswith(prefix)]
    assert len(found) == 1
    lines[found[0]] = replacement + '\n'
prefix = '- المرحلتان٧و٨:'
found = [i for i, line in enumerate(lines) if line.startswith(prefix)]
assert len(found) == 1
lines[found[0]] = '- المرحلتان٧و٨: مصدر حزمةClaudeجاهز ومراجع، مع إصلاح سببWindowsمقاس و٢٠نجاحًا للمتأثر؛ حزمةGeminiحصلت على بصمة التركيب المرشحة و٥نجاحاتWindows. فحوصLinuxوالراوتر والبناء الفعلي والتركيب والتشغيل والقبول الكامل باقية؛ لا تكليف لكلاودي.\n'
assert p.read_bytes() == before
p.write_text(''.join(lines), encoding='utf-8', newline='')
report = WT / 'docs/evidence/phase-7/report.md'
with report.open('a', encoding='utf-8') as stream:
    stream.write('''

## Current Codex B10 official CLI bundle producer, 2026-11-08

P78-CODEX-CONTINUATION-20261108 starts phases7/8 without assigning work to Claude,
preserving actual runtime dependencies and every acceptance gate. This bounded new goal
adds only `scripts/deploy/build_claude_bundle.py` and its own test module, plus the required
HANDOFF/report and measured Windows snapshot lesson67. It does not change any production
provider pin, IMAGE/Root installer, execution path or account.

The offline command accepts a supplied official manifest and native binary; its independent
approved constants require version2.1.292,250798072bytes and SHA256
24caa9e6ff13bf227049a2626f1c816fc895023050f0ec3b12dbf14d897367e0.
Manifest claims cannot change those pins. Bounded no-follow regular-file snapshots bind
path/descriptor identity, fixed vendor bytes and static ELF64/little-endian/AArch64 headers.
Invalid/duplicate/huge JSON refuses with fixed data-free diagnostics. Tar/gzip metadata are
fixed and output is exclusively created; interrupted output remains a failed artifact.

Envelope `trader.cli-bundle.v1` honestly identifies a raw-ELF artifact and vendor SHA256,
not an agy archive or verified signature. `trader.cli-tree.v1` logical inventory is separate
from the unmeasured installed-tree candidate. The latter matches actual consumed
`ff528ede3c033f7fc7953ddf6813228613dc63f1:deploy/router/brain_root_policy.py::tree_sha256`
(module SHA2564c8e9922): bin0755/bin/claude0555, sorted rows, integer modes,
compact ASCII `["brain.cli.tree.v1", rows]` with no LF. `installed_tree_measured=false`,
`signature_verified=false`, `installed=false`, `executed=false` remain explicit.

Actual approved vendor manifest2093bytes/SHA25664f5abe05a43151810acf8c25169872e41293c96d3ae73d6508733a8b336e2b1
and the pinned native binary were downloaded as data into canonical continuation cache.
No binary/account/credential/production file was executed or read; the large artifact stays
local under existing sync filters. Actual two-build proof is NEXT, not yet a passing claim.

Source SHA256d556f39f975f2701bbb79a0c8447e952f06186302ab3eff409a87c907db021db;
test SHA256895659c059107a251b52d6ad41ec8544cb5411c690083bb291ad0ea0565159e3.
Final Ruff/format/mypy2 are GREEN with before/after hashes in host-final-static.json.
Initial HOST10PASS19FAIL is preserved. A measured Windows API discrepancy exposed birthtime
through lstat ctime and last-change time through fstat ctime on the SAME stable inode.
The narrow correction retains dev/inode/mode/size/mtime across APIs and ctime before/after
on the same FD. Failed17+new2+one actually affected positive now HOST20PASS0.43s;
nine prior unchanged passes are reused. Symlink2 remain WinError1314 at host fixture setup,
unexecuted on native Linux; no skipped pass or fresh31-case GREEN is claimed.

ONE independent integrated source/test/consumer review is CLOSED0; canonical
`CODEX_INTEGRATED_REVIEW.json`, SHA256670de5749367ea80ef07b5ade7f99898c4f4a9f01f9b15bfd42cb7a780c0281f.
Evidence: `.cache/p7-claude-provider/continuation-20261108/`.
Clean current pregate, affected native Linux/ARM scope (including symlink2), full gates,
integrated train/verified merge/actual protected installation/activation/B12/release/formal
phase exit all remain OPEN. The original foundation above is reused, not replayed.
''')
subprocess.run(['git', 'add', *expected, 'AGENTS.md', 'docs/HANDOFF.md', 'docs/evidence/phase-7/report.md'], cwd=WT, check=True)
subprocess.run(['git', 'commit', '-m', 'feat(p7): build fixed-pin offline Claude bundles; fence measured Windows stat mismatch'], cwd=WT, check=True)
subprocess.run(['git', 'push', '-u', 'origin', 'codex/p7-cli-bundle'], cwd=WT, check=True)
