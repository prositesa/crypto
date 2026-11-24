"""Ordinarily retain the measured two-decorator control and its complete native evidence."""
from pathlib import Path

path = Path(__file__).with_name('integrate_p5_config_and_fixture.py')
source = path.read_text(encoding='utf-8')
marker = "\nassert git('rev-parse', 'HEAD') == 'da388bb7ff885e73fb779cbc91cd1d52de680f88'"
assert source.count(marker) == 1
namespace = {'__file__': str(path)}
exec(compile(source.split(marker)[0], str(path), 'exec'), namespace)
merge, git = namespace['merge'], namespace['git']
assert git('rev-parse', 'HEAD') == '61f7674f17d0d6925c5bd3f273431f48fcaaad7d'
merge('31d72b57a02665ab9c1a328dc1d715a5fa151004',
      'Merge unprofiled P5 control and complete observed SYSTEM dispatch evidence',
      '- **P5-UNPROFILED-BAD2-INTEGRATED-20261124:** Released31d72/testcba928 ordinarily '
      'integrated. Only two diagnostic decorators disabled, no product/helper/limit/body change; '
      'shared positive collector still refreshes once and original first-error forwarders remain. '
      'X86 case reaches actual SYSTEM/PRIMARY/fill/protection; fallback ORIGINAL_TX2_TASK_REQUIRED '
      'is not proven initial protection root cause, final cover-or-flat debt retained, archive4d7409ac. '
      'Native bad2 actual initial approval+settingsREADY and COMPLETE three HANDOFF rows prove '
      'SETTING_LEVERAGE dispatch-enter3052.386ms before sendcutoff, writeACCEPTED and OBSERVED/SENT '
      '3621.693ms before separate replydeadline. No timeout at that SYSTEM dispatch; exact TX1/2 '
      'timing absent. Later direct PRIMARY submit REFUSED/RISK.CALC_FAILURE beforeACK, original '
      'cause UNKNOWN, no protection observation. Preliminary first100line excerpt missed later '
      'HANDOFF rows and was corrected from complete raw; raw archivea7bee794 unchanged. '
      'Native clean/ownedrunremoved/actualpostpsZERO Python; test3 released to DataA. No overhead '
      'causation claim because reset/load differ, no other guard optimization authorized. Full '
      'facade/source settings-only MARKET repair is separate active owner; allphasegatesOPEN.',
      ['tests/unit/service/test_native_paper_market_delivery.py'])
