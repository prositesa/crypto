"""Refresh just-arrived peer/source21 facts and publish exact next actual scope."""
from pathlib import Path
import hashlib
import json

root = Path('C:/Users/NSDAA/CRYPTO')
here = Path(__file__).resolve().parent
sha = lambda raw: hashlib.sha256(raw).hexdigest()
hf = root / 'docs/HANDOFF.md'
old = hf.read_bytes()
text = old.decode('utf-8')
changes = [
('Native quality5+2 CACHE is now frozen v20 d607709d, source5/test2/statics7+strict7\n  GREEN, expected76newcases NOT executed.',
 'Native quality5+2 CACHE source20/test21 frozen e7f0bccf, source5 byteexact20;\n  only2new descriptor __set__ methods strengthen newtest, wholeAST2446274f.\n  Statics7+strict7 GREEN, expected76newcases NOT executed.'),
('fixed native-only CAS predicate replace late donor dispatch. Peer source review\n  ACTIVE, no clearance yet.',
 'fixed native-only CAS predicate replace late donor dispatch. Independent source\n  peer ac0e5f02 CLOSED boundedly; runtime/ROOT final source+raw review pending.'),
('Root owns eventual separate exact actual5+2 claim/publication before adoption;\n  reader proceeds standalone cache without holding trackedHF/SAME2.',
 'BEFORE ACTUAL CODE claim next EXACT5existing+2new paths under SAME P4 R11:\n  src/trader/admin/ctl/market_source.py; src/trader/marketdata/publisher.py;\n  src/trader/risk/market_source.py; src/trader_domain/market_source.py;\n  src/trader_domain/quality_publication.py; NEW tests/unit/ctl/test_native_quality_producer.py;\n  NEW tests/unit/marketdata/test_native_quality_inputs.py. Publish this claim first;\n  actual adoption ONLY after cache76+4meaningfullyaffected original modules,\n  completeROOT+peer source/raw review and exact candidate/source impact check.\n  No other source scope, legacy semantic/clock/limit waiver or actual ENTRY grant.\n  Reader proceeds standalone cache without holding trackedHF/SAME2.'),
('Quality5+2 CACHEv20 d607709d/statics7+strict7GREEN,76expected NOT executed; peerreviewACTIVE, HOLD for freshcheckpointfreeze.',
 'Nextactual7 EXACT scope claimed inNow; CACHEsource20/test21 e7f0bccf/peerac0e5f02/statics7+strict7GREEN,76expected NOT executed; HOLD for publishedcheckpointfreeze/runtime+ROOTreview.')]
for before, after in changes:
    assert text.count(before) == 1, before
    text = text.replace(before, after, 1)
new = text.encode('utf-8')
assert hf.read_bytes() == old
hf.write_bytes(new)
rows = {str(hf): {'before': sha(old), 'after': sha(new)}}
memory = Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory')
for name in ['MEMORY.md', 'project_ai-trader-desktop.md']:
    file = memory / name
    old = file.read_bytes()
    if name == 'MEMORY.md':
        before = b'quality20 static76 pending freshfreeze'
        after = b'quality20/test21 peerclosed76 pending publishedfreeze'
    else:
        before = b'Quality CACHEv20 d607709d/statics7+strict7 GREEN,76expected NOT executed; peer\nreview ACTIVE, no runtime until fresh publishedcheckpointfreeze.'
        after = b'Quality CACHEsource20/test21 e7f0bccf/peerac0e5f02 CLOSED; statics7+strict7\nGREEN,76expected NOT executed. Exactactual7 claim inHF beforecode; noadoption\nuntilcache76+4affectedmodules/ROOTsource+rawreview. Freshpublishedfreeze next.'
    assert old.count(before) == 1, name
    new = old.replace(before, after, 1)
    assert file.read_bytes() == old
    file.write_bytes(new)
    rows[str(file)] = {'before': sha(old), 'after': sha(new)}
out = here / 'whole2-checkpoint-quality21-and-next7-claim.json'
assert not out.exists()
out.write_text(json.dumps({'changed': rows, 'scope': 'Only latest checkpoint facts/next actual7 claim; no actualsource adopted, no newuserdecision/answer, previous checkpoint receipt retained. Source20/test21 peer arrived after initialHF checkpoint and beforecommit.'}, indent=2) + '\n')
print(json.dumps({'receipt': str(out), 'sha256': sha(out.read_bytes())}))
