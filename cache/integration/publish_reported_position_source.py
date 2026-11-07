from pathlib import Path
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-reported-position-pending-v1'
source = json.loads((Q / 'SOURCE_COMMIT.json').read_text(encoding='utf-8'))
W = R / '.claude/worktrees/p5-native-reported-positions'
assert subprocess.check_output(['git', 'status', '--porcelain'], cwd=R) == b''
assert subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=W, text=True).strip() == source['source_head']
for path, digest in source['files_sha256'].items():
    assert hashlib.sha256((W / path).read_bytes()).hexdigest() == digest
wl = (W / 'docs/HANDOFF.md').read_text(encoding='utf-8').splitlines()
now = next(x for x in wl if x.startswith('- **ROOT reported-position pending supplier CURRENT:**'))
now = now.replace('SOURCE WIP from claim', 'Source8e80c0252276270e4aa345d3495e31ddd3cddc49 pushed/clean; SOURCE WIP from claim', 1)
row = next(x for x in wl if x.startswith('| Native reported-position SQL pending supplier |'))
row = row.replace('SOURCE WIP from claim', 'Source8e80c0252276270e4aa345d3495e31ddd3cddc49 pushed/clean; SOURCE WIP from claim', 1)
p = R / 'docs/HANDOFF.md'
old = p.read_bytes()
lines = old.decode('utf-8').splitlines()
assert sum(x.startswith('- **ROOT reported-position pending supplier CURRENT:**') for x in lines) == 1
lines = [now if x.startswith('- **ROOT reported-position pending supplier CURRENT:**') else row if x.startswith('| Native reported-position SQL pending supplier |') else x for x in lines]
for i, x in enumerate(lines):
    if x.startswith('- Root استلم كتابة المراكز'):
        lines[i] = '- مصدر كتابة المراكز مرفوع للمراجعة: التنسيق والأنواع ناجحة، والاختبارات الجديدة٢٢ غير مشغلة. يعالج الفرق بين الصفر المبلّغ عنه والصفر المثبت بالغياب؛ P6 يواصل ربط المعاملة الفعلية.'
    elif x.startswith('- **ROOT shared error lessons CURRENT:**'):
        lines[i] = '- **ROOT shared error lessons CURRENT:** Canonical AGENTS lessons4 through32 (inherited duplicate17 labels retained). Latest32 binds derived position-absence vs genuine report audit provenance; fix source8e80/checkpoint/22UNRUN preserved. Lessons30 immutable actually-handled inbox ACK and31 complete original selected evidence are current too. Existing feedback_live-sync.md updated IN PLACE; no provider memory/index created. Normal sync25119 terminalLOCK_HELD, source pointers pushed but ignored bytes not claimed mirrored.'
idx = next(i for i, x in enumerate(lines) if x.startswith('## Now'))
lines.insert(idx + 2, 'ANSWER 2026-11-07 17:16 AST TO CLAUDE: Reported-position pending supplier delivered8e80c0252 on its claimed branch; exact two new files, original FULL/audit/CAS,22new native controls UNRUN/statics2GREEN. P6 nonauthor source review is requested, then ordinary development integration only. Rule32 records real-flat-vs-derived-absence provenance. Root new Docker/native0 pending your TRAIN6E terminal/release; current fullGREEN/per-head ACK remain WAIT. Quiet source work continues, no phase completion claim.')
lines.insert(idx + 3, '- **ROOT/P6 Source financial and Clock contract CURRENT:** Root APPROVES precise source-only contract: same finalized native Store digest/head plus IDENTICAL books/receipts/contexts/records is the financial predecessor; transient clock/market shell changes alone are not financial mutation. Original actual SQL/census/CAS anchors still precede all effects, and actual captured clock/market references independently fence account/projection consumption. Never select favorable later siblings after COMMIT; true committed finance must finalize preserving current restrictive siblings even when observer permission is lost. Actual Source-owned RepositoryClock(original financial.repository), bound original Store/Clock/controller/source venue and same-Task actual cut, supplies Binance-only corrected UTC; unavailable remainsNone, no host fallback/new policy/budget. NativeRuntime default delegates actual local Source; caller DATA clock ports cannot authorize publication. Current P6 implementation WIP/source/native review OPEN; other venues unknown until genuine provider. No risk.inputs/runtime_inputs ownership expansion.')
agents = R / 'AGENTS.md'
aold = agents.read_bytes()
atext = aold.decode('utf-8')
assert '(32)' not in atext
anchor = '- Live coordination between assistants'
assert atext.count(anchor) == 1
rule = '  (32) Equal position business fields do not erase provenance. A genuine reported flat position must supersede a derived POSITION_ABSENT row with an ordinary audited successor, even when values match. Decide from the verified original row/audit linkage, never a caller flag; ordinary identical reported rows stay no-op, missing reports never imply zero or deletion.\n'
atext = atext.replace(anchor, rule + anchor)
assert p.read_bytes() == old and agents.read_bytes() == aold
p.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
agents.write_text(atext, encoding='utf-8', newline='\n')
for args in [['git', 'diff', '--check'], ['git', 'add', '--', 'AGENTS.md', 'docs/HANDOFF.md'], ['git', 'commit', '-m', 'docs: deliver reported-position source and preserve provenance lesson'], ['git', 'push', 'origin', 'main']]:
    subprocess.run(args, cwd=R, check=True)
print(subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=R, text=True).strip())
