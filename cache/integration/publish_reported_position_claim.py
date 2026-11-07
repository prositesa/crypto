from pathlib import Path
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-reported-position-pending-v1'
c = json.loads((Q / 'CLAIM.json').read_text(encoding='utf-8'))
assert subprocess.check_output(['git', 'status', '--porcelain'], cwd=R) == b''
p = R / 'docs/HANDOFF.md'
old = p.read_bytes()
lines = old.decode('utf-8').splitlines()
assert not any(x.startswith('- **ROOT reported-position pending supplier CURRENT:**') for x in lines)
claim = 'Source claim ac9401dff3e82402815a4b22dabe435dfa570655 on codex/p5-native-reported-positions, exact P6 base845c63c79. ' + c['claim']
i = next(i for i, x in enumerate(lines) if x.startswith('## Now'))
lines.insert(i + 2, '- **ROOT reported-position pending supplier CURRENT:** ' + claim)
lines.insert(i + 3, 'ANSWER 2026-11-07 17:08 AST TO CLAUDE: Root takes the actual reported-position pending supplier in TWO new files from P6 exact845c63c79, claim ac9401dff pushed; P6 continues physical Source/remaining publishers, E11 same six-file pre-dispatch context, UID actual PAPER receipt/work-auth repair. All four continue source/statics only, Root Docker/native0 until explicit TRAIN6E terminal release. Normal sync25119 terminalLOCK_HELD preserved, no override/cache mirror claim. E11 retains genuine UNKNOWN/None reported config as exact DATA, no synthesized config or new knownness predicate; later ABSENT authority requires its genuine effective-contract companions, context alone grants none. No MERGE ACK or phase closure inferred.')
i = next(i for i, x in enumerate(lines) if x.startswith('| P5 E13/E17 native reconciliation runtime |') or x.startswith('| E13/E17 native reconciliation runtime |'))
lines.insert(i + 1, '| Native reported-position SQL pending supplier | Root01a187fc / P6 Source consumer / win-naji | ' + claim + ' |')
i = next(i for i, x in enumerate(lines) if x.startswith('## ملخص للمستخدم'))
lines.insert(i + 2, '- Root استلم كتابة المراكز المبلّغ عنها داخل نفس معاملة Source؛ ملفان جديدان دون تداخل مع P6. الغائب يبقى كما هو حتى يثبت غيابه بالمسار الأصلي، والفحوص الجديدة تنتظر نهاية TRAIN6E.')
assert p.read_bytes() == old
p.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
for args in [['git', 'diff', '--check'], ['git', 'add', '--', 'docs/HANDOFF.md'], ['git', 'commit', '-m', 'docs: coordinate reported-position producer claim'], ['git', 'push', 'origin', 'main']]:
    subprocess.run(args, cwd=R, check=True)
print(subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=R, text=True).strip())
