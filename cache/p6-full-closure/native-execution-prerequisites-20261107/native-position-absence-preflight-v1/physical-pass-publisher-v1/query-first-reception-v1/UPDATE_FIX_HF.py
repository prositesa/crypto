import hashlib
from pathlib import Path
WT=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-reconciliation-runtime')
Q=Path(__file__).parent
p=WT/'docs/HANDOFF.md';s=p.read_text(encoding='utf-8')
old='No native after/currentPG yet.'
assert s.count(old)==1
proof=hashlib.sha256((Q/'FIXTURE_PROOF.json').read_bytes()).hexdigest()
s=s.replace(old,'ba2 exactclean defaultPG96212 GREEN STATIC/159 affected owner paths UNRUN retained in SUP_PG_RECEIPT. BEFORE native, original schema append-only triggers qualified a preparation gap in new5 media-fault cases; same test node now first proves original trigger rejection, uses existing E4/PAPER single-trigger test-only corruption pattern, restores exact captured SQL and asserts actual damage rowcount before real consumer oracle. Product/schema/other test nodes byte/AST exact ba2, FIXTURE_PROOF '+proof+'; no native product failure inferred. Rule62 extends fixture preparation lesson SAME correction. Current corrected-head PG/27native after UNRUN.')
s=s.replace('Currentclean defaultPG and integratedreview next.','ba2 static defaultPG159GREEN retained; new5 media-fault fixture preparation corrected using original append-only trigger/rejection+exact restore, no product/schema change. Corrected-head currentcleanPG and integratedreview next.')
s=s.replace('Next currentcleanPG +ONE integratedreview/official healthy and badlineage;','ba2PG159STATIC retained; five new media-fault fixtures corrected before native/actual triggers preserved. Next corrected-head currentcleanPG +ONE integratedreview/official healthy and badlineage;')
p.write_text(s,encoding='utf-8')
print(proof)
