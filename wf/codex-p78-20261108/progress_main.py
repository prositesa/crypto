from pathlib import Path
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
p = ROOT / 'docs/HANDOFF.md'
before = p.read_bytes()
text = before.decode('utf-8')
lines = text.splitlines(keepends=True)
replacements = {
    '- **Phase 7/8 continuation CURRENT ': '- **Phase 7/8 continuation CURRENT (2026-11-08 05:27 UTC; Codex p78-20261108 / win-naji):** User starts both phases without Claude; actual shared dependencies/gates remain. P7 NEW official fixed-pin builder source WIP on codex/p7-cli-bundle, only build_claude_bundle.py/test_build_claude_bundle.py leased. Existing approved Claude2.1.292 official manifest2093/SHA64f5abe0 and binary250798072/SHA24caa9e6 downloaded as data into canonical continuation-20261108/artifact; no executable/account/production access. HOST first10PASS19FAIL retained; measured Windows lstat birthtime vs fstat change-time mismatch on same inode, narrow stable-identity correction under author, no Linux/ARM result. P8 PR143 original8aac source/test/dependency review CLOSED0 SHA8729b71b; original bundles/tree rehashed. Actual current-main ordinary integration257cb7928 preserves all5 source/test/dependency blobs; current default pregate STATIC GREEN2paths, nativeUNRUN. P8-BUNDLE-E01 OPEN: original A/B187 summaries head=unknown and no full1640source/archive/image receipt; no exact-head acceptance. NEW exclusive lease PR143 build_cli_bundle.py/test_build_cli_bundle.py for measured B10 producer-consumer metadata gap: actual ff528 IMAGE brain_root_policy.tree_sha256 hashes brain.cli.tree.v1 directory0755/file0555/no LF, whereas bundle logical trader.cli-tree.v1 uses file0755/JSON+LF. Add explicit separately named installed-tree CANDIDATE metadata matching original consumed algorithm; no runtime pin/ownership/activation claim. P7 author follows same actual contract. Shared AGENTS notice: numbered Windows stat-identity lesson accompanies measured source correction; no other shared infrastructure/P5/P6/IMAGE file takeover. RootDocker0/router0 while TRAIN8B Docker/TRAIN7 ARM exclusive. All start sync/status terminal LOCK_HELD or pending; no override/full-mirror claim. NEXT finish exact producer metadata/tests, independent review, current pregate then source-qualified affected native when resources released; integrated train/full x86+ARM/verified merge/release/B12/formal exit remain OPEN.',
    '| Phase 7 Claude provider continuation |': '| Phase 7 Claude provider continuation | Codex p78-20261108 / win-naji | ACTIVE; existing PR46 foundation/gate/review retained. NEW official fixed-pin builder source WIP in codex/p7-cli-bundle (two new files only); manifest64f5 and approved binary24caa downloaded without execution. HOST first10PASS19FAIL retained; actual Windows stat ctime API mismatch measured/correcting, current statics GREEN but HOST repair/native acceptance not complete. Actual IMAGE installed-tree algorithm now qualified from ff528; candidate metadata next. Full runtime/S01-S26/mutations/current x86+ARM gates/review/train/merge/release/B12/exit OPEN. Docker0/router0; no Claude assignment. |',
    '| Phase 8 Gemini provider continuation |': '| Phase 8 Gemini provider continuation | Codex p78-20261108 / win-naji; successor Kimi | ACTIVE; PR53 gate921/B53/ARM51 retained. PR143 original8aac source review CLOSED0 SHA8729b71b; current-main merge257 preserves all5 source/dependency blobs and current default pregate STATIC GREEN2paths. P8-BUNDLE-E01 OPEN: old A187/B187 head=unknown lack fullsource receipt, not exact-head acceptance. New exclusive samePR143 builder/test lease adds separate installed-tree candidate from actual IMAGE brain.cli.tree.v1, keeps old logical inventory distinct. Current affected native/fullgates/installation/activation/runtime/B12/verifiedmerge/release/full8 OPEN. Docker0/router0; no Claude assignment/shared5/6 takeover. |',
}
for prefix, replacement in replacements.items():
    found = [i for i, line in enumerate(lines) if line.startswith(prefix)]
    assert len(found) == 1, (prefix, len(found))
    lines[found[0]] = replacement + '\n'
text = ''.join(lines)
old_summary = '- المرحلتان٧و٨: بدأ كوديكس استكمالهما بتكليف المستخدم دون كلاودي؛ الأدلة السابقة محفوظة، وتبعيات التشغيل والقبول الكامل ما زالت مفتوحة.'
assert text.count(old_summary) == 1
text = text.replace(old_summary, '- المرحلتان٧و٨: حزمةClaudeقيد التنفيذ بعد جلب النسخة الرسمية المثبتة؛ مراجعة مصدر حزمةGeminiمغلقة وفحصها الساكن الحالي ناجح. توثيق مصدر فحوصها القديمة ناقص، وبصمة التركيب الفعلية والاختبارات الأصلية والتشغيل والقبول الكامل باقية؛ لا تكليف لكلاودي.', 1)
assert p.read_bytes() == before
p.write_bytes(text.encode('utf-8'))
subprocess.run(['git', 'add', 'docs/HANDOFF.md'], cwd=ROOT, check=True)
subprocess.run(['git', 'commit', '-m', 'docs: record P78 source review and claim consumed CLI tree metadata'], cwd=ROOT, check=True)
subprocess.run(['git', 'push', 'origin', 'main'], cwd=ROOT, check=True)
