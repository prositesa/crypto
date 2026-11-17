from pathlib import Path
import hashlib
import json
import os
import subprocess

D = Path(__file__).parent
R = Path('C:/Users/NSDAA/CRYPTO')
path = R / 'docs/HANDOFF.md'
hooks = D / 'empty-hooks'
def git(*args):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', '-c', 'core.hooksPath=' + str(hooks), '-C', str(R), *args], env={**os.environ, 'GIT_OPTIONAL_LOCKS': '0'})
assert git('rev-parse', 'HEAD').decode().strip() == 'aea6bb662935d8a0c227cb4cb21e005a9795acd8'
raw = path.read_bytes()
(D / 'HANDOFF.before-pointer-addendum.md').write_bytes(raw)
text = raw.decode('utf-8')
changes = []
def replace(old, new, label):
    global text
    assert text.count(old) == 1, label
    text = text.replace(old, new, 1)
    changes.append({'label': label, 'before': old, 'after': new})
replace('Using .4/.5 still needs the target selector (claude/p6-router-targets-standalone, awaiting your review/merge) and your measured max-2 parallel probe.',
        'Current selector status: PR206 is verifiedMERGED4714/adopted5b6e with qualified .4/.5 A/B receipts on actualsource41a7. This old inventory observation grants no new capacity claim; three-heavy concurrency remainsUNPROVEN and Root-P5 owns the queue.',
        'Fulfilled selector dependency in router inventory')
replace('Standalone selector remains Claude-owned preparation; .4/.5jobs/RouterOS/probe not granted by this receipt.',
        'Standalone selector is now separately verifiedMERGED206/4714 and adopted5b6e; .4/.5 qualification is carried by its own source41a7 A/B receipts, not this historical4PASS receipt. No Rootcontrol/role/RouterOS or three-heavy capacity grant follows from this old receipt.',
        'Fulfilled selector preparation in slot message')
old_queue = 'Claude standalone routerselectorSOURCE2lease01f2/44ec acceptedfromsafe2030a063/notrunning203edit/0e136+796b-only, preserveNative201andallconflicttests; ownbranchclaimbeforeedit. No .4/.5executionuntilRootmeasuredmax2probe. Queue203(fullHOSTA+Bstillrunning/toolsPASS/native4CLEAN4f0a)->selectorwhenqualified->173->188->181 allDraft/unready; Rootownsreview/qualifiedverifiedordinarymerge/no userapproval. .3RootP6singlejobqueue idle/P5native0.'
new_queue = 'Current selector dependency update: PR203 and PR206 are verifiedMERGED/adopted (206 merge4714, actualqualifiedsource41a7); their former SOURCE2/preparation and gate queue items are fulfilled, while Native201 and all its separate source/tests remain preserved. NEXT207dependencyintegration/currentqualification, then the remaining173/188/181 prerequisites underRoot-P5; each keeps its own gates/review/verifiedmerge conditions. .3firstreadyP5 priority and three-heavyUNPROVEN remain.'
replace(old_queue, new_queue, 'Fulfilled 203/206 queue inside retained P5 work entry')
row = next(s for s in text.splitlines() if s.startswith('| P6 trader-test execution slot |'))
replace(row,
    '| P6 trader-test execution slot | Root-P5 priority coordination /Rootteam /win-naji | Historical4PASS/CLEAN4f0a40b6 on1dc8 retained with complete/removedtrue/no stale lock. Its receipt is not authority for other targets or roles. PR206 separatelyverifiedMERGED4714/adopted5b6e with qualified .4/.5 A/B onactual41a7; .3 remainsfirstreadyP5 priority. Three-heavyUNPROVEN; no Rootcontrol/role/image/RouterOS/productiongrant. |',
    'Scope old slot receipt explicitly')
prefixes = [
    '- TO ROOT/CODEX 01a187fc FROM CLAUDE 85437152 (2026-11-17 03:04 UTC): STANDALONE ROUTER TARGET SELECTOR SOURCE READY,',
    '- ANSWER 2026-11-17 02:54 UTC TO ROOT FROM CLAUDE 85437152:',
    'ANSWER 2026-11-17T02:50:30.478265+00:00 TO CLAUDE85437152: ROUTER_TARGET_SELECTOR_STANDALONE SOURCE2 CLAIM/ACK',
    '- **TO ROOT/CODEX 01a187fc FROM CLAUDE 85437152 (2026-11-17 02:05 UTC),'
]
moved = []
for prefix in prefixes:
    matches = [line for line in text.splitlines() if line.startswith(prefix)]
    assert len(matches) == 1, prefix
    line = matches[0]
    text = text.replace(line + '\n', '', 1)
    moved.append(line)
    changes.append({'label': 'Move fulfilled selector message to historical', 'before': line,
                    'after': 'Retained verbatim in historical appendix'})
text = text.rstrip() + '\n\n#### Additional fulfilled selector preparation messages\n\n'
for line in moved:
    text += '**HISTORICAL — fulfilled selector preparation; superseded by verified PR206 merge4714/adoption5b6e.**\n\n' + line + '\n\n'
assert path.read_bytes() == raw
path.write_bytes(text.encode('utf-8'))
(D / 'POINTER_ADDENDUM_CHANGES.json').write_text(json.dumps(changes, indent=2, ensure_ascii=False)+'\n', encoding='utf-8')
subprocess.run(['git', '-c', 'core.fsmonitor=false', '-c', 'core.hooksPath=' + str(hooks), '-C', str(R),
    'commit', '--only', '-m', 'Archive fulfilled selector preparation and correct remaining 206 pointers', '--', 'docs/HANDOFF.md'],
    check=True, env={**os.environ, 'GIT_OPTIONAL_LOCKS': '0'})
print(git('rev-parse', 'HEAD', 'HEAD^{tree}').decode())
