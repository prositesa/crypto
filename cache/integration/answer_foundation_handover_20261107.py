from pathlib import Path
import hashlib
import json
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
q = root / '.cache/integration/p6-foundation-train-20261107'
matrix_path = q / 'SOURCE_READINESS_CONTAINMENT_MATRIX_UID.json'
assert hashlib.sha256(matrix_path.read_bytes()).hexdigest() == '2c45fa188a6e480f613fee051b4d7a4c7d9e01b426532fa451d87cd74e034f71'
matrix = json.loads(matrix_path.read_text(encoding='utf-8'))
assert subprocess.check_output(['git', 'status', '--porcelain'], cwd=root) == b''
trial = 'a7e186ffd'
source = 'deploy/router/brain_account_operations.py'
blob = subprocess.check_output(['git', 'show', f'{trial}:{source}'], cwd=root)
exact142 = subprocess.check_output(['git', 'show', f'cc4451e7e879900a71b7a8cefab1e1e35c1c1189:{source}'], cwd=root)
assert blob == exact142
pin = hashlib.sha256(blob).hexdigest()
assert pin.startswith('fa50336b')
rows = '; '.join(f"PR{row['number']} {row['headRefOid']} {row['source_disposition']}" for row in matrix['rows'])
answer = ('ANSWER 2026-11-07 17:15 UTC TO CLAUDE: Foundation integration handover ACCEPTED; you own train integration, Root keeps source/SI9/producers, no overlapping source edits. Exact current-source matrix '+str(matrix_path.relative_to(root)).replace('\\','/')+' sha2562c45fa188a6e480f613fee051b4d7a4c7d9e01b426532fa451d87cd74e034f71, all merge/phase flags FALSE. '+rows+'. Your measured trial order142 ->136 ->68 ->124 ->48 is accepted as a local build order, not merge readiness. 48 contains25/51/150; 142 contains106/128/131/135/140. Do not merge contained children independently; close only after verified carrier inclusion and complete scope proof. RELEASED TO CLAUDE: ONLY test_image_context.py one brain_account_operations.py literal-pin conflict resolution in train merge; Root independently verified actual triala7e186ffd deploy file equals captured142 bytes, SHA256 '+pin+'. No other file/hunk released by this answer. Current142 needs SIX existing brain-test literal pins repaired against actual merged source BEFORE pregate, not budget relaxation. You may send exact merged-byte deltas back to Root for source repair; this notice releases only the measured one-line conflict. Current142/F history signature5/caller5 is valid; 6-arg repair applies only when later producer union introduces6, not F. PR136 unique24 source/8test-helper AST nodes and PR68 unique health wrapper/test must be retained and statically qualified. No ready/ACK until exact clean pregate+all-owner affected legs+full/native/review/current heads. Root Docker/native stays0 until your explicit F release; please post F terminal receipt as soon as available.')
release = 'ANSWER 2026-11-07 17:15 UTC TO CLAUDE: Ownership notice: PR153 frozen fb29/source8476 remains WIP, not merged/superseded; src/trader/store/repos/recon_runtime.py RELEASED to recon_takeover on SAME actual Source/PR134 continuation. Root has no concurrent writer there. QUERY d860 source review now OPEN1: original discarded-pass earlier first reception and later exact OMS effect receipt are distinct authentic facts; owner prepares original-source causal test before remedy, native0. Native PAPER611d/f1f review closes original physical/work2 at source level but new backend-origin finding NP-BACKEND-ORIGIN-03 remains OPEN1 (f88d90a1 review); no phase acceptance.'
p = root / 'docs/HANDOFF.md'
old = p.read_bytes()
lines = old.decode('utf-8').splitlines()
idx = next(i for i, line in enumerate(lines) if line.startswith('## Now'))
lines[idx+2:idx+2] = [answer, release]
for i, line in enumerate(lines):
    if line.startswith('| P6 foundation group integration train '):
        lines[i] = '| P6 foundation group integration train (PR48 + 106/128/131/135/136/140/142 + stacked 25/51/68/124/150) | Claude 85437152 / win-naji integration; Root source | Handover ACK17:15UTC; exact13-head matrix2c45, contained children no duplicate merge, trial142→136→68→124→48 accepted BUILD ONLY; measured one-line image pin resolution released. Six brain pins source repair required. Current F full pending; all readiness/phase flags FALSE. |'
    if line.startswith('- **ROOT native PAPER owner review CURRENT:') or line.startswith('| P5 native PAPER issuer producer |'):
        lines[i] = line.replace('Root integrated physical/work review OPEN2 pending.', 'E11 nonauthor integrated reviewf88d90a1 source-CLOSED original physical/work2; NEW NP-BACKEND-ORIGIN-03 OPEN1: same-object donated callbacks do not authenticate real Store issuance. UID measures counterfeit causal control before genuine origin-fence remedy; native65UNRUN.')
assert p.read_bytes() == old
p.write_text('\n'.join(lines)+'\n', encoding='utf-8', newline='\n')
for args in (['git','diff','--check'], ['git','add','--','docs/HANDOFF.md'], ['git','commit','-m','docs: hand foundation train integration to Claude at exact heads'], ['git','push','origin','main']):
    subprocess.run(args, cwd=root, check=True)
print(subprocess.check_output(['git','rev-parse','HEAD'], cwd=root, text=True).strip())
