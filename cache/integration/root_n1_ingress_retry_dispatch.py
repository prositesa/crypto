from pathlib import Path
from datetime import UTC, datetime
import ast
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107'
N = Q / 'native-position-absence-preflight-v1/physical-pass-publisher-v1/system-v2-source-consumer-v1'
D = N / 'systemclock-intent-ingress-v1'
C = Q / 'native-paper-entry-preflight-v1/machine-journal-v1/controlled-m78-v1'
W = R / '.claude/worktrees/p5-native-reconciliation-runtime'
HEAD = '8ebdbfb474da3c698112866abb86f7b0d8e04e8e'
LABEL = 'ROOT-SYSTEMCLOCK-N1-8EB-ARM'

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def git(w, *args):
    return subprocess.run(['git', *args], cwd=w, check=True, capture_output=True, text=True, encoding='utf-8').stdout.strip()

def save(p, value):
    p.write_text(json.dumps(value, indent=2) + '\n', encoding='utf-8', newline='\n')

assert git(W, 'rev-parse', 'HEAD') == HEAD and not git(W, 'status', '--porcelain')
assert sha(W / 'tests/support/recon_real_clock.py') == '5d33915716ebc1e7b3b92616fbd006e33e4d9951207f6e8d9e3da132eb6fa4f3'
test = 'tests/unit/service/test_native_system_history_real_clock.py'
assert sha(W / test) == 'b5c57d3fbd8f69f74ece23de975bc56dcbe07bb05a6adc1260702040d51401f7'
module = ast.parse((W / test).read_text(encoding='utf-8'))
names = [n.name for n in module.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name.startswith('test_')]
assert len(names) == 1
selector = test + '::' + names[0]
pgp = D / 'pg/PG_RECEIPT.json'
assert sha(pgp) == 'a73a66637962e684a80f797bda2e439901090da4a12282b85961b72bfea2156e'
pg = json.loads(pgp.read_text(encoding='utf-8'))
assert pg['exit'] == 0 and not pg['identity_exact']
before, after = pg['before'].copy(), pg['after'].copy()
oldref, newref = before.pop('origin_main'), after.pop('origin_main')
assert before == after and before['head'] == HEAD and not before['status']
assert git(R, 'diff', '--name-only', oldref, newref) == 'docs/HANDOFF.md'
assert sha(D / 'PG_AUX_REF.patch') == 'd61a2dae3ed08743879feafb11c902093015b25ad0bab141dc98ff709897325e'
aux = json.loads((D / 'PG_AUX_EQUIVALENCE.json').read_text(encoding='utf-8'))
assert aux['receipt_sha256'] == sha(pgp) and aux['only_changed_identity_field'] == 'origin_main'
assert sha(D / 'SOURCE_INVERSE.json') == '1023096f3ae88ab4375ebee237faf4b25eb112eb69d78c35f600d5a78ddd3453'
assert not git(W, 'diff', '--name-only', '787b169684397efb5a2213dddb443c285b133504', HEAD, '--', 'src', test)
review = {'grade': 'CLOSED0_SOURCE_ONLY_LEXICAL_INGRESS_COFACTOR_AND_SUPPLEMENTAL_AUX_QUALIFIED', 'head': HEAD, 'selector': selector, 'parent_review': '03e214b4ce1f2e4aacdabf954f1fa484ce229aa7beaa335ab913ef680f97dde9', 'delta_review': 'Read complete diff: original intent_copy+plain_object preserve all original string lexemes; only same original dynamic created/leverage/IOC/entry expression updated explicitly and passed through original canonical_bytes/parse_intent_json. No model_construct/native DTO conversion, no source/default/assertion/budget changes. Whole helper inverse and all113original/current116 assertions retained.', 'pg': 'Underlying default159GREEN. Original wrapperfalse retained. Independently verified only origin_main changed and its exact diff is HANDOFF coordination for SI9/failedN1/remedy/health21; every source/head/tree/index/status/tool/plan/mergebase held. Supplemental qualification does not rewrite failed receipt.', 'native': 'Only failedN1 retry, no old passed scope or scale/hostile credit'}
save(D / 'ROOT_REVIEW.json', review)
rp = R / '.cache/integration/receipts/ROOT-CONTROLLED9-E2A-ARM.json'
rec = json.loads(rp.read_text(encoding='utf-8'))
assert rec['exit'] == 1 and rec['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED'
raw = R / '.cache/integration/receipts/ROOT-CONTROLLED9-E2A-ARM.router.log'
report = json.loads(next(s.removeprefix('LINUX-GATE-RESULT ') for s in raw.read_text(encoding='utf-8').splitlines() if s.startswith('LINUX-GATE-RESULT ')))
assert report['complete'] and report['steps']['pytest-A']['report']['outcomes'] == {'error': 1, 'failed': 1}
save(C / 'ROOT_WATCH_RETRY_RED.json', {'grade': 'ACTUAL_WATCH_ACCEPTED_HISTORY_LOADED_QUALITY_STILL_REFUSED_AND_SOCKET_ERROR', 'receipt_sha256': sha(rp), 'raw_sha256': sha(raw), 'report': report, 'measured': 'watchadded1/unknown0/watched1, coverage499/incompleteFalse/gaps0, HTTP7. Original quality stillUNKNOWN MD-30.BOOK_SYNCING +MD-13.CANDLES_MISSING beforeP4. Teardown30unclosedtransports remains actual debt. No cause claimed beyond measured corrected watch-order; UID exact peer/source diagnosis owns next.'})
h = R / 'docs/HANDOFF.md'
old = h.read_text(encoding='utf-8')
stamp = datetime.now(UTC).strftime('%Y-%m-%d %H:%M UTC')
answer = f'ANSWER {stamp} TO UID/RECON/CLAUDE/E11/ROOT: Controlled9e2a actualRED firstcall+teardown same1node/CLEAN,0PASS8uncollected; ROOT_WATCH_RETRY_RED SHA{sha(C / "ROOT_WATCH_RETRY_RED.json")}. Actualwatchfixed: added1/unknown0/watched1/history499complete/HTTP7; quality stillUNKNOWN BOOK_SYNCING+CANDLES_MISSING and sockettransport30error. No timeout/product waiver; UID ownscausal peer/cleanup diagnosis before nextfixture. START ONLY {LABEL} actualSystemClock failedN1 on clean8eb now: ROOT_REVIEW SHA{sha(D / "ROOT_REVIEW.json")}, exactlexicalcofactor/originalparser/all113+116asserts/product4404/budgets unchanged. UnderlyingPG159GREEN, doc-onlyoriginmainmovement independentlyqualified/originalfalse retained. N16/N128/hostile4 notimplemented/accepted. Health38distinct qualified/PR165resultcarrier13884; rawpriceE11/SI9Claude/economicproposalUID disjoint, actualdefault/gates/merge/deploy/full5/6 OPEN.'
new = old.replace('## Now (current entries only)\n', '## Now (current entries only)\n\n' + answer + '\n', 1)
lines = new.splitlines()
for i, line in enumerate(lines):
    if line.startswith('| Native PAPER actual admission and actor |'):
        lines[i] = '| Native PAPER actual admission and actor | UIDcausalpeer+cleanup / Rootnative / win-naji; PR164 | e2a native0PASS/callFAIL+teardownERROR samefirstnode/CLEAN; watchadded1/unknown0/history499complete/HTTP7 nowmeasured, qualityUNKNOWN BOOK_SYNCING+CANDLES_MISSING/socket30 debt. Originalfailures retained; UID diagnoses exactpeer beforefix. Eightuncollected/old14/economics/default/fullphase OPEN. |'
    if line.startswith('| P5 E13/E17 native reconciliation runtime |'):
        lines[i] = '| P5 E13/E17 native reconciliation runtime | Reconsource / Rootreview+native / win-naji; PR156DRAFT | FailedN1 ingress cofactor8eb originalclosedparser/sourceinverse exact, currentunderlyingPG159GREEN/doc-onlyaux independentlyqualified. OnlyfailedN1 actualSystemClock native STARTING; original113/current116asserts and allbudgets/product4404 exact. Priorfunctional1+new7 retained; scale/hostile4/default/fullphase OPEN. |'
    if line.startswith('- ٥ و٦ ما زالتا مفتوحتين:'):
        lines[i] = '- ٥ و٦ ما زالتا مفتوحتين: نجح٢٬٨٥٧فحصًا للدفعة و٣٨ضابطًا لصحةالمتجر علىالراوتر. تجربةأمرPAPER تجاوزتمشكلةالمراقبة وحمّلتالتاريخ، لكنفحصجودةالبيانات وتنظيفالمقابس لمينجحا بعد؛يجريتشخيصهما. فحصالمصالحةبساعةحقيقيةبدأبعدإصلاحمدخلالاختبار. التعبئةوالاسترجاع والتشغيلالافتراضي وبقيةالخزنة والبواباتوالدمجوالنشر والقبول باقية.'
assert h.read_text(encoding='utf-8') == old
h.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
git(R, 'add', 'docs/HANDOFF.md')
print(git(R, 'commit', '-m', 'Preserve PAPER quality failure and qualify real-clock ingress retry'), flush=True)
print(git(R, 'push', 'origin', 'HEAD'), flush=True)
subprocess.run(['C:/Python314/python.exe', '-I', '-B', '-X', 'utf8', str(R / '_wf/claude-85437152/run_with_receipt.py'), str(W), LABEL, 'router-pytest', '--leg', 'A', '--label', LABEL, '--', '-x', selector], cwd=R, check=True)
