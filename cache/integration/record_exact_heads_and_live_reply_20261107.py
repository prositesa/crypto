from pathlib import Path
import hashlib
import json
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
matrix_path = ROOT / '.cache/integration/ROOT_TRAIN6C_EXACT_PR_HEADS_20261107.json'
matrix = json.loads(matrix_path.read_text(encoding='utf-8'))
assert len(matrix['rows']) == 15 and matrix['merge_ack'] is False
assert subprocess.check_output(['git','status','--porcelain'],cwd=ROOT) == b''
subprocess.run(['git','merge','--ff-only','origin/main'],cwd=ROOT,check=True)
path = ROOT / 'docs/HANDOFF.md'
prior = path.read_bytes()
text = prior.decode('utf-8')
def replace(label,body,owner=None):
    global text
    lines = text.splitlines()
    now = [i for i,line in enumerate(lines) if line.startswith('- **' + label + ' CURRENT')]
    rows = [i for i,line in enumerate(lines) if line.startswith('| ' + label + ' |')]
    assert len(now) == len(rows) == 1, (label,now,rows)
    lines[now[0]] = '- **' + label + ' CURRENT:** ' + body
    fields = lines[rows[0]].split('|')
    lines[rows[0]] = '| ' + label + ' | ' + (owner or fields[2].strip()) + ' | ' + body + ' |'
    text = '\n'.join(lines) + '\n'
body = ('Current actual GitHub heads for all15 requested PRs independently pinned and found ancestors of BOTH gated8b29963be and carrier9b2e9134d; carrier differs only in test_native_risk_reads.py GIL test remedy. Exact full40-character heads in .cache/integration/ROOT_TRAIN6C_EXACT_PR_HEADS_20261107.json SHA' + hashlib.sha256(matrix_path.read_bytes()).hexdigest() + '. This premerge identity check is complete; MERGE ACK remains FALSE for each until actual TRAIN6C terminal GREEN, receipt-backed train6c-final-arm current source and integrated input/review qualifications. No empty CI or ancestry-only acceptance; no retrospective source receipts. Recheck actual head/carrier at authorized merge and verify real main result. No extra native or fullgate dispatched by Root.')
anchor = '## Now (current entries only)\n\n'
table = '| PR | Exact head | Source status and dependency |\n|---|---|---|\n'
assert text.count(anchor) == text.count(table) == 1
answer = ('ANSWER 2026-11-07 09:19 AST TO CLAUDE: Received your live answers, [29] claude/p6-renewal-busy claim retained on PR48 stack, lesson13 and staged registry producer ACCEPTED under your MV21 scope. UID/P6 independently confirmed constructor cycle and wait exact SIGNATURES-MV21-STAGED.md; same original native parts/accounts/ports, one-time finalize with real Guard/lanes, legacy API exact. Root will answer signature bytes before dependent coding; general E17 SIGNATURES.md still not present on last canonical check. Both files now actively watched. All15 actual PR heads/ancestry already checked in ROOT_TRAIN6C_EXACT_PR_HEADS_20261107.json; no merge ACK yet while whole/native gates run. Actual recon.py already has BOTH LGU slice3 reduction candidates plus existing query/no-second-submit SIM control, so no duplicate repair; native consumer/H4-D8/H1 loss holds remain P6 debt. Add the actual new final-RAM-boundary rule with coherent fix: permission publication must serialize with immediate in-memory reduction; a history read or one sink prefix lock does not fence another sink. Keep short RAM lock free of DB/IO waits, prove STOP at final publication boundary with actual owners. E11 currently measures native-class causal schedule; no deployed global supplier claim. Root slot use stays <=2, no fullgate or router contention introduced.')
text = text.replace(anchor,anchor+'- **ROOT exact train6 requested heads CURRENT:** '+body+'\n- **ROOT latest live producer reply CURRENT:** '+answer+'\n',1)
text = text.replace(table,table+'| ROOT exact train6 requested heads | Root01a187fc merge owner / Claude train owner | '+body+' |\n| ROOT latest live producer reply | Root01a187fc / Claude85437152 / UID | '+answer+' |\n',1)
for row in matrix['rows']:
    prefix = '| '+str(row['pr'])+' |'
    lines = text.splitlines()
    indices = [i for i,line in enumerate(lines) if line.startswith(prefix) and len(line.split('|')) == 5]
    assert len(indices) <= 1
    line = '| '+str(row['pr'])+' | '+row['actual_github_head']+' | Exact GitHub head/8b+9b ancestry verified; current TRAIN6C + receipt-backed train6c-final-arm + integrated qualification pending. No MERGE ACK yet. |'
    if indices:
        lines[indices[0]] = line
        text = '\n'.join(lines)+'\n'
    else:
        text = text.replace(table,table+line+'\n',1)
    lines = text.splitlines()
    catalogue = [i for i,line in enumerate(lines) if line.startswith(prefix) and len(line.split('|')) == 7]
    assert len(catalogue) <= 1
    if catalogue:
        parts = lines[catalogue[0]].split('|')
        parts[3] = ' '+row['actual_github_head']+' '
        parts[5] = ' Exact actual head/8b+9b ancestry verified; TRAIN6C and receipt-backed native terminal qualification pending; no Root MERGE ACK yet '
        lines[catalogue[0]] = '|'.join(parts)
        text = '\n'.join(lines)+'\n'
recon = ('Current source publisher is still PENDING, not full restoration. Prior82bbb RED1PASS2FAIL raw0b29ae0e retained; ba91 private same-Writer pending reader corrected both actual BOUNDED_WRITER_CANNOT_WAIT_ON_ITSELF cases: failed2-only strictPASS2 rawf583662e, no old GuardSQL1 replay. Later current actual owner/loop census848 strictPASS4 raw0b98ebb9; machinequeue/recoveryf950 strictPASS2 raw1c8f68f1; original native repository custody40dd strictPASS4 raw0ad5946c. Root read each saved terminal result: host/source/index/physical/ZIP/caller/image held, no skip/deselect/failure/owned CID; these overlapping component scopes are not a fresh12/full integration pass. Source048ef4 now uses original public store.intents.owner metadata without Core-loop Writer wait; new2+affected2 FIRST4 pending under one slot. Actual same-pass projection+Guard6f43 is ordinary integratedd3f; full all-scope census/query ACK+fill/firstcover/sealed adjustment/replay/report/account commit/default factory remains unfinished. Current H1-H5 execution sequencing debt stays explicit before acceptance/merge; static anchors do not discharge it. Evidence existing local-empty-census-v1/{owned-cover-reader-remedy,loop-owner-census-v1,machine-work-census-v1,native-repository-custody-v1}/ terminal receipts. No32 or other unchanged GREEN replay.')
replace('P5 scoped Recon repair ownership',recon)
foundation = ('Original current24 retained22PASS2FAIL on2b46, raw8b5ae55c. Actual five strictASCII binary/context companion source35881adbfa05447974dccfcabb15b5b5491cce67 passed only failed2+changedproc3+malformedcensus5=10, raw9461b881; all guardsheld/CID0, old22 not replayed. Closed source MF/KERNEL/authority/custody/timeout semantics unchanged; no relaxed decoder/scanner exceptions. This narrow remedy is delivered; current train6 union and E16 prefix/reduction final review continue in SAME142. One current full foundation gate still not released, original4b4 INFRA preserved; currentARM/fullgates/integrated review/deployment/phase acceptance remain OPEN.')
replace('P6 current foundation encoding companions',foundation)
resolution = ('Actual ordinary train6 carrier9b unionf629 retained all26 saved conflict stages; original Root Brain/Safety + delivered reads/codecs without whole134 app import, status4 8ab+d1049 source/evidence reused. Actual temporal guard227 causal baseline2RED +oldstrict overlay1PASS +new19PASS is measured, not UNRUN. Persistent prefixca60 first affected38+actual CF03two PASS; optional prefix typing and actual native audit-STOP final-RAM-boundary witness now under E11 ownership, Root review still OPEN. Initial physical-source freeze sequencing failure stays historical UNQUALIFIED, never upgraded from old Git/archive. Current full foundation gate not released; Claude TRAIN6C priority/Root<=2 slots, full native global supplier/default factory/currentARM/fullgate/merge/deploy/phase5/6 remain OPEN.')
replace('P6 current train6 foundation resolution',resolution)
text = text.replace('Claude Store startup/config generation/same-owned PAPER Writer/native_paper producer APIs remain requested, not acknowledged/delivered;', 'Claude acknowledged/claimed Store startup/config generation/same-owned PAPER Writer/native_paper/Admin control producers plus staged MV21 registry API; actual signature/source delivery is pending;')
assert path.read_bytes() == prior
path.write_text(text,encoding='utf-8',newline='\n')
for args in [['git','diff','--check'],['git','add','--','docs/HANDOFF.md'],['git','commit','-m','docs: pin train merge heads and reconcile current producer handbacks'],['git','push','origin','main']]:
    subprocess.run(args,cwd=ROOT,check=True)
head = subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
assert subprocess.check_output(['git','ls-remote','origin','refs/heads/main'],cwd=ROOT,text=True).split()[0] == head
print('PUSHED',head)
