"""Update the existing SAME2 in place after completed dual whole-gate closure."""
from pathlib import Path

memory = Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory')
index = memory / 'MEMORY.md'
raw = index.read_bytes()
old = raw.splitlines(keepends=True)[0]
assert b'AI trader desktop app' in old and b'actualVEN3' in old
new = b'- [AI trader desktop app](project_ai-trader-desktop.md) - SAME WHOLE2 GREEN24567 each dualclosed; native/canonical/funding bounded parts accepted, fullR11 incomplete. Duration ARM timeout RED closed; held-auth/funding-facts cache continuation active (2026-10-22)'
ending = b'\r\n' if old.endswith(b'\r\n') else b'\n'
index.write_bytes(new + ending + raw[len(old):])
topic = memory / 'project_ai-trader-desktop.md'
raw = topic.read_bytes()
entry = '''
SAME 2026-10-22 09:43 root01a16039 ACTIVE: normalcombinedWHOLE2 R11-QUALITY-FUNDING-CANONICAL/run0002 onab15454a GREENledger-exact EACH24567PASS/5oldFAIL/3oldcollect/115skip/0deselect, old8fingerprints/skips/6mypyexact. Host7daf9d39/roote1c93541/peerb66f5224 CLOSED980/SAME2/whole981/hashonly/headoriginstatus BEFOREedits. Boundednative172/canonical139/funding449+VEN245 nowACCEPTED; fullR11/69/18P/ENTRY/UTCconsumers/nonflat/durableorders/protection/providers/learning/economicsINCOMPLETE. OldREDs preserved. Newselectedpublication997exactf5f3e65c atsync-statef5facdb3 +517exact4679e803 at7ff32688, prior681retained/nofullcacheclaim. DurationCACHE6 source/staticbc928/root3845/peer2c55 onlypolicyproposal; runtime0d5e AMD47x2complete, ARMtimeout124/300.467s/45vvONLY/nohookXML/Bnotrun; packet604aec56/rootbd3cbc35/peeraf5b5b58 CLOSEDRED/private981original975actualfiltered979rawexact; timeoutcauseUNPROVEN/lastscope-lawstarted. Nextrootreview ARMpartition preservingall47/300s/config/source/product5s/noAMDrepeat. Held-authCACHE2 packet5539/source333ecd/test713e/root09362920 source/staticsCLOSED, peerpending; futureNEW28+affectedreader70 only, no kernel53repeat/noauthority. FundingFACTS9 CACHEclaim22c6277c source/staticauthoring6prod+NEW2tests+oldsurface1; KCF01 nativeprovenanceblocker9f8e963d retained, noadmin/current/UTC/sourcefamily/CASclaim. Digest must bind same immutable bytes interpreted before budget callback mutations; Kbodyavailability/Kpageafterparse suppliedfacts only. NEXTcommitHF/SAME2+normalSYNC then independentcachecontinuations; actual9 requires pairedreview+publishedexactclaim. Rootsoleactualwriter/main/samecheckout/sharedmemory. No deploy/account/model/mail/paid/reset/newdecision.
'''.replace('\n', '\r\n').encode()
assert b'SAME 2026-10-22 09:43 root01a16039' not in raw
topic.write_bytes(raw + entry)
print('Updated existing SAME2 in place; original topic bytes retained as prefix.')
