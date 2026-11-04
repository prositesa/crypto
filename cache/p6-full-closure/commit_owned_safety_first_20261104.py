from pathlib import Path
import hashlib
import json
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
work = Path('C:/Users/NSDAA/.codex/worktrees/p5-audit-close/CRYPTO')
out = root / '.cache/p6-full-closure/p5-owned-safety-runtime-20261104'
static = json.loads((out / 'ROOT-ACTUAL-STATIC.json').read_text(encoding='utf-8'))
assert static['all_green']
for name, expected in static['files'].items():
    assert hashlib.sha256((work / name).read_bytes()).hexdigest() == expected
for base in (root, work):
    path = base / 'docs/HANDOFF.md'
    before = path.read_bytes()
    lines = before.decode('utf-8').splitlines()
    for index, line in enumerate(lines):
        if line.startswith('- **P5 E17 owned emergency/control lifetime CLAIM'):
            lines[index] = '- **P5 E17 owned emergency/control lifetime CURRENT (ROOT01a187fc / win-naji):** Adopted frozen43bd actualEJ+ControlRuntime9ad; Root adds bootstrap-data-path writer guard and SAMEclock/budget foreignStore negative; all original testfunctions/assertAST held. Source+tests414/SIZE_HELD; genuine independent kernel_boot producer claimed to separate reusable native identity goal before finalCORE400, no minify/oracle cuts. Actualfull static3GREEN/10newcases nativeNEXT. Store borrowed; closeRAM+fallback→EJ; openexisting/fresh explicit/no autoheal/restore/LIVE. Currentboot initialization/rotation and actualapp/server binding remainOPEN.'
        elif line.startswith('- **P5 E17 actual control owner composition CURRENT'):
            lines[index] = line.replace('firstARM409PASS1FAIL17464b', 'first409PASS1FAILeach x869f6271/ARM17464b').replace('NEXTold03bcx86terminal90735/SAMEreview/inputbridge/SAMEreview', 'SAME0cea826 boundedreviewCLOSED0; NEXTfinalactualSIZE/gates/actualappbinding')
        elif line.startswith('| P5 E17 actual control owner composition |'):
            lines[index] = '| P5 E17 actual control owner composition | ROOT01a187fc / win-naji; codex/p5-control-runtime9ad | Original409P1FAILeach x869f6271/ARM17464b; failedONE1PASSeach x86a4f6e2/ARM3f4ecc/inputbridge/SAME0cea826 boundedCLOSED0; no fresh410. FinalSIZE/gates/actualappbindingOPEN. |'
        elif line.startswith('- **P6 current fixture repairs CURRENT'):
            lines[index] = line.replace('current x866195/ARM37325 RUNNING', 'current2PASSeach x86425668/ARM632796/sourcepackcleanupheld').replace('NEXT terminal2/SAMEreceipt', 'SAME026ec055 boundedsource/nativeinputreviewCLOSED0; NEXT')
        elif line.startswith('- ROOT current2026-11-04:'):
            lines[index] = '- ROOT current2026-11-04: Verifiedmain81/77/82/84 retained. Authorityfullretry68327RUNNING/originalRED3 preserved; riskfull99873RUNNING with B-9/no-report/maxRSS4200444 and recursive pytest repr stack, causeOPEN. Diagnostic nativecollection46286/dotposition21630 infers guard-policy count5; isolatedsamefunction2PASS2e499/sourceimageheld, no fullREDupgrade. P6fixtures paired10+3+2 andchangedowner2PASSeach/SAME026ec055 boundedCLOSED0. ControlRuntime03bcpaired409P1F→9adfailedONE1PASSeach/SAME0cea826; NativeRiskbbe420PASSeach+retainedARMlock1/SAME0cea826. OwnedSafety actualsource414/static3GREEN/native10NEXT/SIZE_HELD, independent kernelproducer claimed; rootactualappbinding next. Full5/6/acceptance/release/deployOPEN; then7-through19.'
    if base == work and not any(line.startswith('- **P5 E17 owned emergency/control lifetime CURRENT') for line in lines):
        anchor = next(index for index, line in enumerate(lines) if line.startswith('## Now'))
        lines[anchor + 2:anchor + 2] = ['- **P5 E17 owned emergency/control lifetime CURRENT (ROOT01a187fc / win-naji):** Actual43bd+bootstrapdata-path foreignStore guard; source+tests414/SIZE_HELD/static3GREEN/native10NEXT. Separate reusable kernel boot goal claimed; currentbootinit/rotation+actualappbinding/gates/reviewOPEN. No automaticrepair/provision/restore/LIVE.', '']
    if not any(line.startswith('| P5 E17 owned emergency/control lifetime |') for line in lines):
        anchor = next(index for index, line in enumerate(lines) if line.startswith('| P5 E17 actual control owner composition |'))
        lines.insert(anchor, '| P5 E17 owned emergency/control lifetime | ROOT01a187fc / win-naji; codex/p5-owned-safety-runtime | Actual43bd+foreignStore guard/static3GREEN/414SIZE_HELD/native10NEXT; kernelproducer separategoal, actualappbinding/init/rotation/review/gatesOPEN. |')
    assert path.read_bytes() == before
    path.write_bytes(('\n'.join(lines) + '\n').encode('utf-8'))
    names = ['docs/HANDOFF.md'] + (list(static['files']) if base == work else [])
    subprocess.run(['git', 'add', *names], cwd=base, check=True)
    subprocess.run(['git', 'commit', '-m', 'feat(service): own existing emergency and control lifetimes' if base == work else 'docs: record owned safety first source and precise paired reviews'], cwd=base, check=True)
head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=work, text=True).strip()
(out / 'ROOT-COMMITTED.json').write_text(json.dumps({'head': head, 'static': static, 'SIZE': 'HELD', 'native': 'NEXT', 'phase_closed': False}, indent=2) + '\n', encoding='utf-8')
print(head)
