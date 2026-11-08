from pathlib import Path
import hashlib
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
handoff = ROOT / 'docs/HANDOFF.md'
original = handoff.read_bytes()
text = original.decode('utf-8')
owner = 'Codex p78-20261108 / win-naji'
now = ('- **Phase 7/8 continuation CURRENT (2026-11-08 05:19 UTC; ' + owner + '):** '
       'User explicitly starts BOTH phases now and assigns their completion to Codex without Claude. '
       'This supersedes the previous source-work deferral, preserves actual P6/runtime dependencies and all phase-exit gates. '
       'P7 foundation PR46/9777 and P8 PR53 gate921/B53/ARM51 are retained without replay. '
       'Take over stale completed Kimi PR143/8aacb18fc (last progress 2026-11-06); preserve original source/evidence. '
       'First concrete goal: qualify the existing B10 CLI bundle contract, then supply the missing official Claude bundle producer. '
       'Exclusive NEW source lease scripts/deploy/build_claude_bundle.py and tests/unit/deploy/test_build_claude_bundle.py; '
       'PR143 builder/tests read-only for one independent integrated review. '
       'No shared P5/P6/IMAGE/release/supervisor source lease is taken. '
       'Docker0/router0 while TRAIN8B Docker and TRAIN7 ARM own the resources. '
       'Start sync/status invoked but still pending the existing win-naji lock; no lock override or mirror-complete claim. '
       'NEXT read exact B10/AMENDMENT6 producer-consumer contracts and saved artifact pins; implement and review independently, '
       'then current pregate/affected checks, integrated train/full native gates/verified merge/release/B12. '
       'Actual install/activation/isolated sign-in/Claude-then-Gemini cycle/required user-only acts and full7/8 remain OPEN.')
lines = text.splitlines(keepends=True)
prefixes = {
    '- **Phase 8 continuation CURRENT ': now,
    '| Phase 7 Claude provider continuation |': '| Phase 7 Claude provider continuation | ' + owner + ' | ACTIVE by user2026-11-08, supersedes source deferral. PR46 foundation VERIFIED MERGED9777d0c02/fullgate A40919+B40919/review CLOSED0 retained. NEW exclusive official Claude B10 bundle producer lease build_claude_bundle.py + test_build_claude_bundle.py; exact consumed-contract/pin preflight NEXT. Shared P6/IMAGE/runtime dependencies, S01-S26/mutations/current full x86+ARM gates/integrated review/train/verified merge/release/B12/formal exit OPEN. Docker0/router0; no Claude assignment. |',
    '| Phase 8 Gemini provider continuation |': '| Phase 8 Gemini provider continuation | ' + owner + '; successor to stale completed Kimi session_bf64e024 | ACTIVE by user2026-11-08; preserve PR53/add652385 and PR143/8aacb18fc. Retained gate921 A41100+B41100/B53/ARM51 and builder host4/native A187+B187/two deterministic actual builds, no GREEN replay. First ONE independent integrated PR143 source review; current dependency qualification/full gates/integration/installer/activation/actual runtime/B12/verified merge/release/full8 OPEN. Docker0/router0; no shared5/6 source takeover. |',
}
for prefix, replacement in prefixes.items():
    found = [i for i, line in enumerate(lines) if line.startswith(prefix)]
    assert len(found) == 1, (prefix, len(found))
    i = found[0]
    newline = '\r\n' if lines[i].endswith('\r\n') else '\n'
    lines[i] = replacement + newline
text = ''.join(lines)
heading = '## ملخص للمستخدم (Arabic summary for the user)'
assert text.count(heading) == 1
text = text.replace(heading, heading + '\n\n- المرحلتان٧و٨: بدأ كوديكس استكمالهما بتكليف المستخدم دون كلاودي؛ الأدلة السابقة محفوظة، وتبعيات التشغيل والقبول الكامل ما زالت مفتوحة.', 1)
assert handoff.read_bytes() == original
handoff.write_bytes(text.encode('utf-8'))
answers = ROOT / 'docs/spec/readme-answers.md'
with answers.open('a', encoding='utf-8', newline='') as stream:
    stream.write('\n\n## 2026-11-08 - Codex starts and completes phases 7 and 8 without Claude\n\n'
                 'The user said: «المرحله ٧ و ٨ أبدا اشتغل فيهها لين تتقفل كامل مكمل لحالك بدون كلاودي». '
                 'Decision P78-CODEX-CONTINUATION-20261108: Codex starts both phases now and continues their full required scope without assigning this work to Claude or asking for routine handovers. '
                 'This supersedes the earlier source-work deferral of7/8 until5/6; actual prerequisite acceptance, one-writer leases, phase order at formal exit, authoritative x86/native-router gates, mutations, integrated independent review, verified merges and required release/deployment remain. '
                 'Preserve existing Kimi/Claude/Codex deliveries and reuse qualified evidence. This does not authorize LIVE, paid provider calls, sign-ins, credential access or user-only RouterOS acts.\n')
evidence = ROOT / '.cache/p7-claude-provider/continuation-20261108'
evidence.mkdir(parents=True, exist_ok=True)
(evidence / 'claim-plan-sha256.txt').write_text(hashlib.sha256((ROOT / '.cache/brain-design/PLAN.md').read_bytes()).hexdigest() + '\n', encoding='utf-8')
subprocess.run(['git', 'add', 'docs/HANDOFF.md', 'docs/spec/readme-answers.md'], cwd=ROOT, check=True)
subprocess.run(['git', 'commit', '-m', 'docs: claim Codex phase 7 and 8 continuation under user mandate'], cwd=ROOT, check=True)
