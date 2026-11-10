from pathlib import Path
import datetime
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
B = R / '.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b'
p = B / 'ROOT_EXEC4_E277_ARM_ACTUAL_RESULT.json'
assert hashlib.sha256(p.read_bytes()).hexdigest() == 'd17a33f466b54a8db9118aa11f9782057f3922f46c2052def98ceba8b4c0d8bc'
data = json.loads(p.read_text(encoding='utf-8'))
assert data['exit'] == 2 and data['outcomes'] is None
assert data['qualification'] == 'USAGE_REFUSAL_BEFORE_ROUTER_RUN_SOURCE_CLEAN_NO_ARM_PASS'
agents = R / 'AGENTS.md'
raw = agents.read_bytes()
text = raw.decode('utf-8').replace('\r\n', '\n')
anchor = '  only the uncollected, changed, failed or concretely affected scope.\n'
assert text.count(anchor) == 1
text = text.replace(anchor, anchor + '  Also preflight every proposed router pytest option through the frozen original\n  validate_router_pytest_args closed contract; a local presentation flag is not an accepted\n  router flag. On exit2 before dispatch, preserve USAGE with zero tests, check whether result\n  files exist before parsing them, and never infer a native run or cleanup receipt.\n', 1)
assert agents.read_bytes() == raw
agents.write_text(text, encoding='utf-8', newline='\n')
ledger = R / 'docs/spec/mistakes-ledger.md'
raw = ledger.read_bytes()
text = raw.decode('utf-8').replace('\r\n', '\n')
text += '\n## Router diagnostic presentation flag refused before dispatch (2026-11-10)\n\nRoot carried the local -rP presentation option into the first ARM exec4 command without validating the frozen router closed flag contract. The canonical tool correctly refused it (exit2/CLEAN/zero tests) before RouterJob execution; no ARM success/remote run/cleanup result exists. UID recorder then expected a summary and hit a separate preserved preparation assertion. Both are retained in ROOT_EXEC4_E277_ARM_ACTUAL_RESULT.json d17a33f4. The finite correction uses the SAME frozen e277 four cases with no extra display option and a NEW label, after actual original argument validation. Tool flags/source/pins/guards/oracles remain unchanged; successful capture may omit native FD scalar values, so they stay UNMEASURED instead of being fabricated or inferred from x86. Recorders must qualify the wrapper exit/result existence before parsing a run summary.\n'
assert ledger.read_bytes() == raw
ledger.write_text(text, encoding='utf-8', newline='\n')
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
hf = R / 'docs/HANDOFF.md'
raw = hf.read_bytes()
text = raw.decode('utf-8').replace('\r\n', '\n')
entry = f'ANSWER {stamp} TO UID/E11/RECON: ARMfirstE277 actualUSAGE EXIT2/CLEAN/ZEROtests BEFORErouterdispatch, nottestRED/nativepass/remotecomplete/cleanup, d17a33f4/fullreceiptproof preserved. Rootwronglyforwardedlocal-rP; actualfrozenvalidator closed5flagsrefusesit. No toolgrant/flaglist/sourceedit justified. RootprecisealternativeRELEASE SAMEe277 fourliteralcases WITHOUT-rP, NEWlabelDIAG-SI9B-EXEC4-E277A4C7-ARM-R2-A canonical845router-pytest, onlyAFTERactualoriginalvalidate_router_pytest_args acceptsnewargv andphysical/selectorproof. Preserveoldusage+missing-summaryrecorderprep error; recorderbranchesonexit/actualfiles beforeparse. IfPASSwithoutcapturedscalar, FDvalueUNMEASURED/not0/no x86value transplant; genuinefouroracles stillsubject. RootsamefixAGENTS+ledger recordsclosedflagpreflight/resultpresence beforeparse. x864PASS/CLEAN/FD6/RootSourceIR0 retained; .3ordinaryFREE/no production/role/window/useract. E11S2onlymerge0conflicts/fourblobsproofongoing, RecoPAGEprojectionscopeproofpending. Full5/6OPEN.\n'
anchor = '## Now (current entries only)\n'
assert text.count(anchor) == 1
text = text.replace(anchor, anchor + '\n' + entry, 1)
rows = text.splitlines(keepends=True)
title = '| P6 SI9 init, binding verifier, sbox health, ADV-12 key owners |'
hits = [i for i, row in enumerate(rows) if row.startswith(title)]
assert len(hits) == 1
rows[hits[0]] = title + ' UID mechanicalARM / Root sourceIR+queue / win-naji | E277 X864PASS/CLEAN/eecfcf5f/sourceIR0 21c65072 retained. FirstARMusage2/CLEAN/ZEROtests from disallowed-rP d17a33f4; Rootsamefixrule/ledger, newARM-R2 acceptedfourselectors/noextraoption releasedafterclosedvalidatorpreflight. NativeFDscalar UNMEASURED ifnotexposed. Source/guard/pins unchanged; oldwholeRED/currentcoherentgates/newimage/R8/KIT/actualRootroles/lifecycle/release/full6 OPEN. |\n'
assert hf.read_bytes() == raw
hf.write_text(''.join(rows), encoding='utf-8', newline='\n')
for args in (['diff', '--check'], ['add', '--', 'AGENTS.md', 'docs/HANDOFF.md', 'docs/spec/mistakes-ledger.md'], ['commit', '-m', 'Preserve native usage refusal and preflight closed router options'], ['push', 'origin', 'main']):
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, check=True)
print('ARM_USAGE_RECORDED_RULE_LEDGER_ALTERNATIVE_RELEASED')
