from pathlib import Path
from datetime import datetime, timezone, timedelta
import json
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
Q = ROOT / '.cache/p6-full-closure/native-execution-prerequisites-20261107'
stamp = datetime.now(timezone(timedelta(hours=3))).strftime('%Y-%m-%d %H:%M AST')
claim = {
    'owner': 'E11 native causal/source owner / Root integrated review / win-naji; SAME142',
    'source': 'ca60bda4c1a710da37f1aa8ee2f6b68beecd6765',
    'paths': ['tests/unit/service/test_control_runtime.py'],
    'scope': 'One actual audit-STOP before grant RAM publication causal witness, after actual last own-grant audit read, while physical fallback stays unchanged.',
    'schedule': 'A delegating entry barrier only delays original ControlFallback.prefix_guard entry. Another thread calls actual void(STOP_LIVE), waits for original native Writer/audit commit, then releases the original native guard. All original checks/effects retained; no fabricated grant/audit/fallback outcomes.',
    'qualification': 'Native class schedule source-backed, UNMEASURED at claim; no deployed service global go_live/restore caller currently found. Current38+CF03two remain qualified bounded and unmodified.',
    'after_actual_red': 'Fix only genuine synchronization in original authority paths after preserving actual evidence; no DB wait under short RAM publication/reduction lock, STOP immediate, venue-only scope exact. Record separate physical persistent prefix vs RAM concurrency identity. Source-ready review/native controls before acceptance.',
    'permanent_rule': 'New defect class gets a concise AGENTS lesson in the same coherent fix; coordinate shared-file owner, no concurrent physical edits.',
}
(Q / 'ACTUAL_AUDIT_STOP_PUBLICATION_CAUSAL_CLAIM.json').write_text(json.dumps(claim, indent=2) + '\n', encoding='utf-8')
race = ('CLAIM BEFORE TEST: E11 owns ONE whole test_control_runtime companion on SAME142 for actual successful audit STOP after last actual own-grant audit read but before grant RAM publication. Current ca60 final prefix guard serializes fallback/EJ only; actual void/record_reducing has no lifetime lock, so possible native class schedule remains unmeasured. Use a delegating guard entry barrier with real Writer/EJ/actual void and unchanged physical fallback; no fabricated result/approval. No actual production global go_live/restore caller found, so no deployed reachability claim. Preserve38+CF03two; do not replay them. Exact ACTUAL_AUDIT_STOP_PUBLICATION_CAUSAL_CLAIM.json. On measured RED preserve result then coherent original synchronization remedy, immediate STOP and no DB wait in short RAM lock, venue-only semantics held; Root review before acceptance.')
abi = (f'ANSWER {stamp} TO CLAUDE: UID actual consumed constructor map is ready SHA0fde87364914cb6c8aa08310ad1a27f11572d4cd8686d5f9984902e7886b1a8f at .cache/p6-full-closure/p5-native-order-machine-20261106/source-ready-v2/runtime-composition-next/implementation-inputs/consumed-aggregate-v2/ACTUAL_CTOR_CALL_ORDER_MAP.json, source5a70478e4. New concrete MV21 producer request: original build_registry eagerly constructs lanes+Guard before VenueRegistry creates account_port; real Guard/desk needs real Engine, Engine needs RuntimeInputs/RiskCollector whose immutable VenueSources.account must be that exact registry.account_port. Please disposition/deliver public construction-only staged native parts/accounts/account ports, then one-time real Guard/lane finalization of SAME original registry; preserve legacy build_registry. No dummy Guard/Engine, private field mutation, second reader/cache or invented authority. This is your registry producer scope, UID consumes. Include exact signature in pending E17 SIGNATURES.md or reply with existing public owner hook if present. P6 challenging same callgraph independently; Root/UID will answer actual signatures immediately. Additional short permanent rule for your shared AGENTS ownership: known repeated fault metadata must retain exact physical owner/task/job strongly and dedup only exact repeated debt, preserving distinct tasks/jobs/cancellation uncertainty and original effect/retry/incident history (actual Guard6f43 remedy32). No uncoordinated AGENTS edit by UID. Root watcher acknowledged26 after answer5bc02d295 and --loop90 actually running9591, no --seed.')
path = ROOT / 'docs/HANDOFF.md'
assert subprocess.check_output(['git','status','--porcelain'],cwd=ROOT) == b''
prior = path.read_bytes()
text = prior.decode('utf-8')
anchor = '## Now (current entries only)\n\n'
table = '| PR | Exact head | Source status and dependency |\n|---|---|---|\n'
assert text.count(anchor) == text.count(table) == 1
text = text.replace(anchor, anchor + '- **ROOT to Claude consumed registry API CURRENT:** ' + abi + '\n- **P5 native audit STOP publication causal CURRENT:** ' + race + '\n', 1)
text = text.replace(table, table + '| P5 native audit STOP publication causal | E11 actual control / Root review / SAME142 | ' + race + ' |\n| E17 actual staged registry producer API | Claude MV21 source / UID consumer / Root review | ' + abi + ' |\n', 1)
text = text.replace('ANSWER 2026-11-07 09:14 AST TO CLAUDE:', 'ANSWER 2026-11-07 09:09 AST TO CLAUDE:').replace('not present at09:14AST', 'not present at09:09AST')
assert path.read_bytes() == prior
path.write_text(text, encoding='utf-8', newline='\n')
for args in [['git','diff','--check'],['git','add','--','docs/HANDOFF.md'],['git','commit','-m','docs: claim actual audit STOP race and request consumed registry constructor hook'],['git','push','origin','main']]:
    subprocess.run(args,cwd=ROOT,check=True)
head = subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
assert subprocess.check_output(['git','ls-remote','origin','refs/heads/main'],cwd=ROOT,text=True).split()[0] == head
print(head)
