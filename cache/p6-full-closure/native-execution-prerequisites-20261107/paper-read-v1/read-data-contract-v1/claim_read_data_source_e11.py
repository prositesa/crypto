from pathlib import Path
from datetime import datetime, timezone
import json
import hashlib
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-paper-read-data'
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/paper-read-v1/read-data-contract-v1'
base = 'a07aa3a90591dfba68bc38134966cf13c9d7076c'
assert subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=W, text=True).strip() == base
assert not subprocess.check_output(['git', 'status', '--porcelain'], cwd=W, text=True)
lease = Q / 'ROOT_READ_DATA_SOURCE_LEASE.json'
assert hashlib.sha256(lease.read_bytes()).hexdigest() == '8a27579c3ba1166175d0d748c18fb75c8f1637bf5e656a4ce72d09b32ee91424'
source_names = ('src/trader/risk/native_paper.py', 'src/trader/risk/paper_config.py')
claim = {
    'status': 'CLAIM_BEFORE_PRODUCT_AND_TEST_EDITS',
    'utc': datetime.now(timezone.utc).isoformat(),
    'assistant_session_machine': '/root/e11_takeover / Codex01a187fc / win-naji',
    'lease_sha256': hashlib.sha256(lease.read_bytes()).hexdigest(),
    'canonical_lease_commit': '326f61544',
    'worktree': str(W),
    'branch': 'codex/p5-paper-read-data',
    'base': base,
    'destination': 'SAME149/currentREAD plus164 integration, no newPR or memory; temporary explicitly claimed sourceworktree only',
    'nodes': {source_names[0]: ['NativePaperWork.check READ-only rootcomparison'],
              source_names[1]: ['NativePaperConfigurationOwner.observe_native_read optional current-observation absence'],
              'tests/unit/service/test_native_paper_read_data.py': ['NEW WHOLE']},
    'source_before': {f: hashlib.sha256((W / f).read_bytes()).hexdigest() for f in source_names},
    'plans': {f: hashlib.sha256((R / f).read_bytes()).hexdigest() for f in ('.cache/p5-design/PLAN.md', '.cache/brain-design/PLAN.md')},
    'effective_scope': 'Current P5 nativePAPER READ producer/AM5 originalcustody and retained currentRoot permission. READhistoricalcommittedDATA only; actualCore/Writer/source/Task/config/epoch/deadline staystrict. No exchange effect, valuation, fee, Root rebase, newretry or currentCFG/ENTRY grant.',
    'coordination': 'UID JOURNAL separatebranch/samefiledifferentnodes: preserveall ENTRY/JOURNAL additions under laterordinarymerge. Root Operating callbackguard disjointrisk.inputs. No Runtime/Store/Engine/Plans/clock/finance lease.',
    'lesson': 'Extend existing AGENTS lesson29 in samefix to distinguish committedreadset from optionalcurrentRoot permission; no new numbering or canonicalAGENT write byE11.',
    'native': 'ALLNEW UNRUN; parentreview/currentdefaultPG andRootonly officialnative; base29 bounded retained, not whole acceptance'
}
p = Q / 'SOURCE_CLAIM_BEFORE_EDITS_E11.json'
p.write_text(json.dumps(claim, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
sha = hashlib.sha256(p.read_bytes()).hexdigest()
hf = W / 'docs/HANDOFF.md'
before = hf.read_bytes()
text = before.decode('utf-8')
now = ('E11 / e11_takeover / win-naji CURRENT NATIVE_READ_DATA SOURCE_CLAIM_BEFORE_CODE. '
       f'Rootformallease326f61544/8a27579c +claim{sha[:8]} releases ONLYWork.check READ rootclause +cfg.observe_native_read optionalabsence +NEWwhole test_native_paper_read_data.py; '
       'temporarycodex/p5-paper-read-data/basea07 feedsSAME149/164, canonicalcache/memory unchanged. '
       'READ actualcommittedSource2 canoutlive onlyvolatileclock/market changes under SAMEfinancial5parts ANDphysicalpublication/economiccut/actualreturn custody; allowner/Task/config/epoch/horizon fences retained. '
       'No rebase/currentCFG/ENTRY grant; ALLnonREAD strictfullRoot and capture/check_executable/Plans/Engine unchanged. '
       'Actual23d RED preserved, finalgenuineACTIVEoracle staysOPEN untilrealcoherentproof; comparator592318 NOT_SELECTED/no metadata-productedit. '
       'Claimcommit/push/syncBEFOREcode, then exact2nodeinverse/genuineWriter+clock+market tests/statics/currentPG/ONEreview/Rootnative; no authornative/old7-104replay. '
       'UIDJOURNAL separatebranchdifferentnodes/RootOperatingrisk.inputs disjoint; no implicitStore/Runtime/clock/finance lease.')
text = text.replace('## Now (current entries only)\n', '## Now (current entries only)\n\n' + now + '\n', 1)
row = ('| P5 native PAPER committed READ DATA boundary | E11 source / Root contract+review+native / win-naji | '
       f'CLAIM_BEFORE_CODE{sha[:8]}, basea07/Root8a275lease; ONLY2nodes+newwholetest. '
       'Committeddata remainsseparate fromoptionalcurrentcfg permission; strictfinance/pubcut/owner/Task/deadline/nonREAD unchanged. '
       'AllnewnativeUNRUN/finalACTIVE+ENTRY/default/fullgatesOPEN; no rebase/timeout/retry/authority waiver. |')
assert '| P5 native PAPER committed READ DATA boundary |' not in text
lines = text.splitlines()
idx = next(i for i, line in enumerate(lines) if line.startswith('| P5 native PAPER issuer producer |'))
lines.insert(idx + 1, row)
text = '\n'.join(lines) + '\n'
summary = '- E11 يبدأ إصلاح حدود قراءة PAPER في فرع مؤقت من المصدر المؤهل؛ القراءة ترجع بيانات السجل دون منح إذن ACTIVE قديم عند تغيّر السوق أو الساعة. صلاحيات الأوامر وشروطها تبقى كماهي؛ التنفيذ والفحص الفعلي الجديدان لم يكملا بعد.\n'
text = text.replace('## ملخص للمستخدم (Arabic summary for the user)\n', '## ملخص للمستخدم (Arabic summary for the user)\n\n' + summary, 1)
assert hf.read_bytes() == before
hf.write_text(text, encoding='utf-8', newline='\n')
print(p)
print(sha)
