from pathlib import Path
import json
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
work = root / '.claude/worktrees/project-status-remaining-dd262f'
full = json.loads((root / '.cache/p5-admin-live-authority-current1/P5-LIVE-AUTHORITY-FULL-RETRY1-full-result.json').read_text(encoding='utf-8'))
assert full['qualified'] and full['state'] == 'FULL_GATE_PASS_SOURCE_BOUND'
for base in (root, work):
    path = base / 'docs/HANDOFF.md'
    old = path.read_bytes()
    # The branch now carries the current canonical work board; original versions
    # remain in both ordinary merge parents and the saved input proof.
    text = old.decode('utf-8') if base == root else (root / 'docs/HANDOFF.md').read_text(encoding='utf-8')
    lines = text.splitlines()
    for index, line in enumerate(lines):
        if line.startswith('- **P5 E17 actual LIVE authority read CURRENT'):
            lines[index] = '- **P5 E17 actual LIVE authority read CURRENT INPUT QUALIFICATION (ROOT01a187fc / win-naji):** Frozen5f2/2034ZIP58f5 actualfullRETRY1GREEN both46264PASS+exactheldSI5latencyskip1each/rawd2e9/sourceZIPimageheld; native734each retained. Originalacac3RED/nonrepro3singlePASS/causeUNKNOWN preserved. Current329a ordinarymainunion addsBybit6+MV11collectedtests+proceduraldocs; allownsource/test+19direct/config/precedencepins exact/SAMEf2caa boundedCLOSED0. No blanketcurrentwholeGreen/734replay. NEXTcurrentaffectedarchitecture/currentauthoritativefullgate/finalallfileCORE400/SAMEreview/PRmerge. DefaultauthorityNoneUNAVAILABLE/no grant; actualproducer/service/fullphaseOPEN.'
        elif line.startswith('| P5 E17 actual LIVE authority read |'):
            lines[index] = '| P5 E17 actual LIVE authority read | ROOT01a187fc / win-naji; SAMEbranch/current329a union | Oldsource5f2fullGREEN46264each+d2e9/native734each/SAMEf2caa sourceboundedCLOSED0; originalRED3 retained. Own206 exact/currentBybit+MVtests inputs changed; currentarch/fullgate/finaltotal/PRmergeOPEN. No producer/phaseclosure. |'
        elif line.startswith('- ROOT current2026-11-04:'):
            lines[index] = '- ROOT current2026-11-04: Verifiedmain81/77/82/84+Claude86/MV11 retained. Authorityold5f2fullGREEN46264each/d2e9 (originalRED3 preserved), current329a integrationneedsarch/fullgate. Riskold3e538fullA46285+heldskip1GREEN/B-9-no-reportRED2e152; B-only12372retryRUNNING/strictsamecountskip/nofullupgrade. Kernel9ea22PASSeach+separate8globalPASSeach; currentmainunion29b arch11PASSeach/fullgateNEXT. EJ0fa59PASSeach/e3c2+7b262/full8298RUNNING. Core24a5PASSeach/93f2+2d73 +oldaffectedx8681PASS444d (no fresh86); Safetycurrent1b394/staticGREEN/11nativeRUNNING. P6fixturepaired10+3+2+owner2/SAME026ec055 held, wholeP6notclosed. All5/6fullscope/gates/mutations/releases/deploy/P0OPEN; then7-through19.'
    assert path.read_bytes() == old
    path.write_bytes(('\n'.join(lines) + '\n').encode('utf-8'))
    subprocess.run(['git', 'add', 'docs/HANDOFF.md'], cwd=base, check=True)
    subprocess.run(['git', 'commit', '-m', 'docs: record full authority pass and current source gate debt'], cwd=base, check=True)
print(subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=work, text=True).strip())
