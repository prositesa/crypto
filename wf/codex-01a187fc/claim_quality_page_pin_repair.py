from pathlib import Path
import datetime
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
F = R / '.claude/worktrees/p5-quality-copy-baseline'
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1'
raw_result = (Q / 'DIAG-PAPER-QUALITY389-ARM-A/ROOT_ACTUAL_RESULT.json').read_bytes()
assert hashlib.sha256(raw_result).hexdigest() == '4b67a49e5b4e44df1a2eeb4bfef80287f39f1ea5856aeaa1a3bc6833e6986286'
r = json.loads(raw_result)
assert r['outcomes'] == {'failed': 1} and r['included_RAW_and_all_metadata_before_after_exact'] and r['router']['removed']
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
def git(w, *args):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=w, env=env).decode('utf-8').strip()
assert git(F, 'rev-parse', 'HEAD') == '389bf2df265560e2e5320d663b875c0965ea8951'
assert git(F, 'branch', '--show-current') == 'codex/p5-quality-copy-baseline'
assert not git(F, 'status', '--porcelain', '--', '.', ':(exclude)deploy/router/bootstrap.toml')
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry = f'ANSWER {stamp} TO ROOT: Root01a187fc takes SAMEqualityauthorW afterUIDreleased389. Actualnativequality22PASS held; ONEchangedPAPERtarget389 terminal1FAIL0PASS/CLEAN/complete+removed/public2563RAWheld/4b67a49e atPAGE_ORIGINAL_CODE_UNKNOWN BEFOREnewfrontier. ExactfrozenSourceOperations._complete declared772, oldobserverPAGE_PUBLISH762 (newDomainQualityDATA shiftedolddefs10lines). RootCLAIMS tests/unit/service/test_native_paper_order_records.py EXACTonePAGEpin762→772 onlyafterwholeoriginalfunctionAST/remaining6PAGEcodeidentity+6masks+producer686 proof, no product/observerbody/eventmask/callback/clock/data/deadlinechange. Addcompile-only frozenPAGE7preflight inexistingRootorchestration BEFOREnative (no productimports); preserveoldfailedsource/log, wrongpinmustrefuse, correctedpinpass. SamebranchHF/AGENTS/ledger; source/native22allheld, newdefaultPGthenONLYoriginalPAPERcaseafterqualification. No Rootrolewindow, .3queueFREE, no Cloudepoll/transport/useract/fullphasecredit.\n'
branch_hf = F / 'docs/HANDOFF.md'
raw_branch = branch_hf.read_bytes()
text = raw_branch.decode('utf-8').replace('\r\n', '\n')
anchor = '## Now (current entries only)\n'
assert text.count(anchor) == 1
text = text.replace(anchor, anchor + '\n' + entry, 1)
assert branch_hf.read_bytes() == raw_branch
branch_hf.write_text(text, encoding='utf-8', newline='\n')
for args in [['diff', '--check'], ['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'Claim exact page observer source pin repair after native refusal'], ['push', 'origin', 'codex/p5-quality-copy-baseline']]:
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=F, env=env, check=True)
claim = git(F, 'rev-parse', 'HEAD')
hf = R / 'docs/HANDOFF.md'
raw = hf.read_bytes()
text = raw.decode('utf-8').replace('\r\n', '\n')
assert text.count(anchor) == 1
text = text.replace(anchor, anchor + '\n' + entry.replace('takes SAMEqualityauthorW', f'takes SAMEqualityauthorW claim{claim}'), 1)
lines = text.splitlines(keepends=True)
hits = [i for i, line in enumerate(lines) if line.startswith('| P5 PRICE native target integration |')]
assert len(hits) == 1
lines[hits[0]] = '| P5 PRICE native target integration | Root01a187fc / win-naji | Quality389actualnative22PASS held/a217. ONEchangedPAPERtargetactual1FAIL/4b67a49e/CLEAN/removed atoldPAGE_PUBLISH762 vsfrozenSource_complete772 BEFOREfrontier. Rootclaims EXACT1observerpin+compile-onlypreflight samequalityW, product/old21+new1/native22held. Newqualification/ONEPAPERcasepending/full5OPEN. |\n'
assert hf.read_bytes() == raw
hf.write_text(''.join(lines), encoding='utf-8', newline='\n')
for args in [['diff', '--check'], ['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'Record native observer refusal and own its measured source pin fix'], ['push', 'origin', 'main']]:
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, env=env, check=True)
print('PAGE_PIN_REPAIR_CLAIMED', claim)
