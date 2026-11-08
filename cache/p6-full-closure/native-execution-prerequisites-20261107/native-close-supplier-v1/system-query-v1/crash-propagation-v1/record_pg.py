from pathlib import Path
p = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-order-machine/docs/HANDOFF.md')
text = p.read_text(encoding='utf-8')
text = text.replace('fresh clean checkpoint/current-input PG required, no native launched.', 'Fresh clean e1e682 HOST PG38372 exit0 GREEN159, clean HEAD/source before-after; log SHA5dae2d4d5b66b6cd4cda0b9487330055f53ad251e93ae5932c28dde13e4fda50. FROZEN_NATIVE_SCOPE_PROPOSAL.json pins actual source/test selectors; proposed45 native UNRUN, Root queue only.')
text = text.replace('Next fresh clean current-input PG after explicit63086 input-change qualification, Root coordinated new38', 'Current clean e1e682 HOST PG38372 GREEN159; prior63086 input-change qualification preserved. Next Root coordinated new38')
text = text.replace('SOURCE WIP, current PG/new38 native/integrated acceptance OPEN.', 'SOURCE WIP, fresh current PG38372 GREEN159; new38 native/integrated acceptance OPEN.')
text = text.replace('وفحوص3ملفات ناجحة.38ضابطًا', 'وفحوص3ملفات وPG38372الساكن159 ناجحة.38ضابطًا')
p.write_text(text, encoding='utf-8')
