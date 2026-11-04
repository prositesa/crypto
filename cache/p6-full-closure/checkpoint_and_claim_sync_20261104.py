from pathlib import Path
import hashlib
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
path = root / 'docs/HANDOFF.md'
raw = path.read_bytes()
text = raw.decode('utf-8')
claim = '**SYNC incremental state performance CLAIM (ROOT01a187fc / native_ej_existing / win-naji):** Claude verified laptop DNS/GitHub and pushed missing5c261504e; canonical main was equal to GitHub. Slow state round remains OPEN: observed base.json503116044bytes, last round31241up/40197skipped; cause not yet established. Exclusive candidate lease scripts/sync_state.py + tests/unit/scaffold/test_sync_state.py, cache-only proposal first. Preserve every selected byte/history, secret filters/conflicts/deletion refusal; no exclusions/loss/active-lock break. Root meaningful regression+independent review/PR gates before deployment. NEXT inspect actual repeated work, implement incremental remedy and causal tests; no repaired-sync claim.'
anchor = '## Now (current entries only; 2026-11-04)\n'
assert text.count(anchor) == 1
text = text.replace(anchor, anchor + '\n- ' + claim + '\n', 1)
row = '| SYNC incremental state performance | ROOT01a187fc / native_ej_existing / win-naji | Cache-only source+test candidate lease; real slow-round cause/recovery-preserving repair OPEN; no filters/deletion/lock waiver. |\n'
anchor = '| Task | Machine | State |\n|---|---|---|\n'
assert text.count(anchor) == 1
text = text.replace(anchor, anchor + row, 1)
replacements = {
    'Safetycurrent1b394/staticGREEN/11nativeRUNNING.': 'Safetycurrent1b394/staticGREEN/current11PASSeach a9ff+f378. Kernelcurrent29b full88965RUNNING. OMS packetd395/365/staticGREEN/financial-wait integration blocker OPEN.',
    'Source+tests394/static3GREEN/current11+affectedarchitectureNEXT;': 'Source+tests394/static3GREEN/current11PASSeach x86a9ff9e08/ARMf37876d9/source2060ZIPd6ec79held; affectedarchitecture/SAMEremedyreviewNEXT;',
    'ONE retained cleanupTask/shieldONCE/capturedRAMend+stopadmission first; retainwholeborrowedservice stack untilquiescence; original78byteexact+new4cases/nativeNEXT.': 'ONE retained cleanupTask/shieldONCE/capturedRAMend+stopadmission first; retainwholeborrowedservice stack untilquiescence; original78byteexact+new4cases native5PASSeach x8693f2/ARM2d73 plus separateold81x86PASS444d; no fresh86.',
    'Actualdb10/201diff/static3GREEN/native14+oldEJnext.': 'Actualdb10/201diff/static3GREEN/current59PASSeach e3c2+7b262; full8298RUNNING.',
    'ImmutableREADY next. |': 'ImmutableREADY d395ed84/365/staticGREEN/10cases; native not run; actual unbounded financial producer wait blocks integration. |',
}
for before, after in replacements.items():
    if before in text:
        text = text.replace(before, after)
assert path.read_bytes() == raw
path.write_text(text, encoding='utf-8', newline='\n')
subprocess.run(['git','add','docs/HANDOFF.md'], cwd=root, check=True)
subprocess.run(['git','commit','-m','docs: record paired safety remedies and claim incremental sync repair'], cwd=root, check=True)
print(hashlib.sha256(path.read_bytes()).hexdigest())
