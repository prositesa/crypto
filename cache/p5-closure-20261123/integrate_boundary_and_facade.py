"""Reuse the checked ordinary-release merger for the next two exact deliveries."""
from pathlib import Path

path = Path(__file__).with_name('integrate_p5_config_and_fixture.py')
source = path.read_text(encoding='utf-8')
marker = "\nassert git('rev-parse', 'HEAD') == 'da388bb7ff885e73fb779cbc91cd1d52de680f88'"
assert source.count(marker) == 1
namespace = {'__file__': str(path)}
exec(compile(source.split(marker)[0], str(path), 'exec'), namespace)
merge, git = namespace['merge'], namespace['git']
assert git('rev-parse', 'HEAD') == 'f8eea6dfaf4c53dc3ae4289d910b1bd9b6ca8d43'
merge('a9ee577644a02b8ab3a7e45ef013691f258b7cf0',
      'Merge validated activation reuse and exact native post-FULL deadline evidence',
      '- **P5-BOUNDARY-REUSE-E97-INTEGRATED-20261124:** Releaseda9ee/e97/source557 now ordinarily '
      'integrated over71. Internal config metadata reuses the held activation already strictly '
      'validated at original publisher/restore boundaries; canonical compiler association/error, '
      'all real ownership/CAS/6s guards and external codecs unchanged. Obsolete diagnostic Risk '
      'decoder alias row removed after source import disappeared. X86 sevenREAL controlsPASS; '
      'causal later5sRED/archive768a16d5. Native exacte97 now commits BOTH actual SYSTEM TX1/TX2 '
      'FULLs, cursors9→10→11/incremental/sameWriterDV2; reserve3045.728ms/claim2992.612ms. TX2FULL '
      'completes1254.866ms before6s cutoff, post-FULL sync985.069ms ends265.741ms before; caller '
      'Timeout57.104ms aftercutoff. No other field change inferred, protectionorigins0. '
      'Nativearchive56500475/clean/ownedrunremoved. One test-only unprofiled control proposed '
      'because observer overhead not isolated; no further product guard removal. Allphase exitsOPEN.',
      ['src/trader/risk/paper_config.py', 'tests/unit/service/test_native_paper_market_delivery.py'])
merge('51e369e5f6da25544026febd063f760ae6e16540',
      'Merge genuine submit facade parity and retain measured pre-primary product refusal',
      '- **P5-SUBMIT-FACADE-1A2F-INTEGRATED-20261124:** Released51e369/source1a2f ordinarily '
      'integrated. Positive _actual_primary now follows production submit observe/retry '
      'context/beforeTX1-unlesscurrent/same-intent cached replay/observe/engine path after '
      'original settingREADY; no approval/TTL renewal or manual reservation changes. Exact '
      'realcase RED1/18.78s/archive1aa9cfbc at FIRST new submit observation: product chooser '
      'selects refresh_market for SYSTEM-only dispatch history while real refresh requires '
      'machine.orders. Initial approval+settingREADY reached; retry/replay/PRIMARY/ACK/protection '
      'UNREACHED. All negative helpers/tests byte-held. Actual legacy flat observer also rejects '
      'dispatch history, so selector-only waiver is forbidden. Source-safe SYSTEM-only '
      'prePRIMARY MARKET producer design remains CACHE-first/public_history owned under '
      'SYSTEM-HISTORY-PREPRIMARY-MARKET-20261124; same publisher/real risk and legacy refusals '
      'must remain. Full action/consumer/phase acceptance OPEN.',
      ['tests/unit/service/test_native_paper_market_refresh.py'])
