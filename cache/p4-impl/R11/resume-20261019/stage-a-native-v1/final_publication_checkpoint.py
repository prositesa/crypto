"""Close publication status in the same handoff/memory; preserve the failed raw comparison."""
import hashlib
import json
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
HERE = Path(__file__).resolve().parent
PARENT = HERE.parent


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


pub_path = PARENT / 'stage-a-native-final-selected-publication-v1.json'
pub = json.loads(pub_path.read_bytes())
failed = [row for row in pub['objects'] if not row['exact']]
assert len(pub['objects']) == 47 and len(failed) == 1
assert failed[0]['input']['gitPath'] == 'scripts/linux_ledger.json'
assert failed[0]['localUnchanged'] and not failed[0]['errors']
assert (HERE / 'ledger-publication-newline-independent-v1.json').is_file()
newline = json.loads((HERE / 'ledger-publication-newline-root-v1.json').read_bytes())
assert newline['onlyCRLFtoLFBytesDiffer'] and newline['gitCleanFilterMatchesBlob'] and newline['noMutation']
publication = ('Final selected publication v1 verified46/47 raw byte matches at main21ccbcd5/sync-state8dc665bb: all22 source paths, HF, both existing memories and selected raws/reviews match. Sole exception is the UNCHANGED ledger:204CRLF in the original Windows working tree versus canonical LF Git blob5bc946f3, identical at HEAD/origin/claim75d/prior72cd and JSON-equal; root+independent newline proofs retained. No ledger edit/waiver. v1 failed exact-byte receipt is retained. Final selected publication v2 explicitly excludes ledger raw-byte equality and includes separate newline proofs; inspect stage-a-native-final-selected-publication-v2.json after sync. ')
hf = ROOT / 'docs/HANDOFF.md'
text = hf.read_bytes().decode('utf-8')
old_next = 'NEXT for the same claim: final checkpoint commit+ordinary sync and explicit selected main/cache/SAME2memory publication proof; then review existing R11 plan and claim exact remaining engine/FeeSource/effective18P/nonflat-account source paths before code.'
assert text.count(old_next) == 1
text = text.replace(old_next, publication + 'Exact next for the SAME claim: review the existing R11 plan and claim exact remaining engine/FeeSource/effective18P/nonflat-account source paths before code.', 1)
old_board = 'NEXT final ordinarysync+selected publication then claim exact next remaining source scope; reuse completed checks.'
assert text.count(old_board) == 1
text = text.replace(old_board, 'Selected main/source/cache/SAME-memory publication confirmed at21cc/8dc; existing ledger CRLF/LF boundary separately proved, finalv2selection excludes rawledger equality. NEXT claim exact remaining R11 source scope; reuse completed checks.', 1)
hf.write_bytes(text.encode('utf-8'))
memory = Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory')
memory_pins = {}
for name in ('MEMORY.md', 'project_ai-trader-desktop.md'):
    path = memory / name
    text = path.read_bytes().decode('utf-8')
    old = 'Next finalcommit+ordinarysync+explicit selected main/cache/SAME2memory proof, then claim exact remaining source scope.'
    assert text.count(old) == 1
    text = text.replace(old, publication + 'Next claim exact remaining R11 source scope; no routine repeat of accepted gates.', 1)
    path.write_bytes(text.encode('utf-8'))
    memory_pins[name] = sha(path)
proof = {'schema': 'same-r11-native-stage-a-final-publication-documentation-v2', 'handoffSha256': sha(hf), 'sameMemoryPins': memory_pins, 'firstPublicationReceiptSha256': sha(pub_path), 'firstPublicationMatches': 46, 'firstPublicationTotal': 47, 'unchangedLedgerException': newline, 'next': 'Review existing R11 plan and claim exact remaining engine/FeeSource/effective18P/nonflat-account source paths; native StageA source slice complete, fullR11 active', 'finalSelectedReceipt': 'stage-a-native-final-selected-publication-v2.json'}
with (HERE / 'final-publication-documentation-v2.json').open('x', encoding='utf-8', newline='\n') as stream:
    json.dump(proof, stream, indent=2)
    stream.write('\n')
rows = json.loads((HERE / 'final-selected-publication-input-v1.json').read_bytes())
rows = [row for row in rows if row['gitPath'] != 'scripts/linux_ledger.json']
for path in (HERE / 'ledger-publication-newline-root-v1.json', HERE / 'ledger-publication-newline-independent-v1.json', HERE / 'final-publication-documentation-v2.json', pub_path):
    assert path.is_file()
    rows.append({'localPath': str(path), 'referenceKind': 'sync-state', 'gitPath': 'cache/' + path.relative_to(ROOT / '.cache').as_posix()})
assert len(rows) == 50 and len({row['localPath'] for row in rows}) == 50
with (HERE / 'final-selected-publication-input-v2.json').open('x', encoding='utf-8', newline='\n') as stream:
    json.dump(rows, stream, indent=2)
    stream.write('\n')
print(json.dumps({'firstPublication': '46/47 raw exact; only unchanged canonical ledger newline difference', 'finalSelection': 50, 'handoffAndSameMemoryUpdated': True}))
