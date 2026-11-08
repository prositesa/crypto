from pathlib import Path

p = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-order-machine/docs/HANDOFF.md')
text = p.read_text(encoding='utf-8')
status = ('SAME134 ARCH source repair authored after ordinary fb29 integration7366: '
          'ONLY actual Engine._schedule +six Protection released nodes changed; '
          'original scanner ALL58 execution sources findings0, whole-module inverse exact outside7 nodes; '
          'Ruff/format/strict mypy3 PASS. New38 MODEL crash/cancel/error-flow controls authored/nativeUNRUN. '
          'Original ARCH117P1F and SYS94 native0P1F/26UNRUN preserved; actual Engine SYS V2 stages empty cause OPEN. '
          'MODEL10 distinct bounded ARM qualified (original2+fixed8), no Source/FULL authority. '
          'RestartO2 partial3-file supplier remains OPEN, exact partial bytes preserved before repair. '
          'Next current merged-input PG, Root coordinated new38 +actual affected controls; then actual SYS refusal attribution/restart. '
          'Evidence native-close-supplier-v1/system-query-v1/crash-propagation-v1/CURRENT_SOURCE_PROOF.json. '
          'Same-fix rule: propagation cleanup uses completion/finally for retained debt/owned lock failure; '
          'normal cleanup errors preserve original failure, process interrupts must escape unchanged, no broad crash catcher/scanner waiver.')
text = text.replace('## Now\n', '## Now\n\n- **SAME134 CURRENT ARCH repair / UID successor:** ' + status + '\n', 1)
start = text.index('| P5 native Guard work supplier | UID successor')
end = text.index('\n', start)
text = text[:start] + '| P5 native Guard work supplier | UID successor uid_peer_causal_repair / win-naji / SAME134 | ' + status + ' | SOURCE WIP, current PG/new38 native/integrated acceptance OPEN. |' + text[end:]
start = text.index('- مورد SYSTEM V2')
end = text.index('\n', start)
text = text[:start] + '- إصلاح ARCH محدد المصدر: دالة Engine وست دوال Protection، inverse كامل خارجها؛ ماسح58مصدر بلا مخالفات، وفحوص3ملفات ناجحة.38ضابطًا جديدًا لم ينفّذ native. فشل SYSTEM الأصلي محفوظ وسببه لم يثبت؛ استرجاعO2 والقبول الكامل مفتوحان. MODEL10محددة ناجحة علىARM دون صلاحيةSource/FULL.' + text[end:]
p.write_text(text, encoding='utf-8')
