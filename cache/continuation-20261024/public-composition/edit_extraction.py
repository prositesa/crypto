"""Apply only the claimed neutral extraction; fail if a shared source changed unexpectedly."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def write(relative, operation):
    path = ROOT / relative
    old = path.read_text(encoding="utf-8")
    new = operation(old)
    assert new != old, relative
    path.write_text(new, encoding="utf-8", newline="\n")


def once(text, old, new):
    assert text.count(old) == 1, old[:100]
    return text.replace(old, new)


def real(text):
    start = text.index('PRODUCTION_FUTURES_ORIGIN: Final =')
    end = text.index('def production_settings(', start)
    text = text[:start] + text[end:]
    text = once(text, 'from trader.admin.ctl.wiring import', '''from trader.admin.ctl.public_settings import (
    PRODUCTION_COIN_M_ORIGIN as PRODUCTION_COIN_M_ORIGIN,
    PRODUCTION_FUTURES_ORIGIN as PRODUCTION_FUTURES_ORIGIN,
    PRODUCTION_SPOT_ORIGIN as PRODUCTION_SPOT_ORIGIN,
    ConfigValues as ConfigValues,
    RegistryDefaults as RegistryDefaults,
    read_settings as read_settings,
)
from trader.admin.ctl.wiring import''')
    return text


write('src/trader/admin/ctl/real_wiring.py', real)


def market(text):
    start = text.index('def production_read_settings(')
    end = text.index('def market_config(', start)
    text = text[:start] + text[end:]
    text = once(text, '''from trader.admin.ctl.real_wiring import (
    PRODUCTION_COIN_M_ORIGIN,
    PRODUCTION_FUTURES_ORIGIN,
    ConfigValues,
    RegistryDefaults,
    read_settings,
)''', '''from trader.admin.ctl.public_settings import (
    PRODUCTION_COIN_M_ORIGIN as PRODUCTION_COIN_M_ORIGIN,
    PRODUCTION_FUTURES_ORIGIN as PRODUCTION_FUTURES_ORIGIN,
    ConfigValues as ConfigValues,
    RegistryDefaults as RegistryDefaults,
    production_read_settings as production_read_settings,
    read_settings as read_settings,
)''')
    return once(text, '``real_wiring``, not repeated here)', '``public_settings``, not repeated here)')


write('src/trader/admin/ctl/market_real_wiring.py', market)


def context(text):
    text = once(text, 'from trader.admin.vault.scrub import Emitter, Masker',
                'from trader.admin.ctl.output import LineSink, StreamSink')
    text = text.replace('out: Emitter', 'out: LineSink').replace('err: Emitter', 'err: LineSink')
    return once(text, '''        masker = Masker()
        return cls(clock=clock, out=Emitter(stdout, masker), err=Emitter(stderr, masker))''',
                '        return cls(clock=clock, out=StreamSink(stdout), err=StreamSink(stderr))')


write('src/trader/admin/ctl/market_wiring.py', context)
for name in ('market_observe', 'market_history', 'market_render_history'):
    write(f'src/trader/admin/ctl/{name}.py', lambda text: once(
        text, 'from trader.admin.vault.scrub import Emitter',
        'from trader.admin.ctl.output import LineSink').replace('out: Emitter', 'out: LineSink'))


def scope(text):
    old = '"src/trader/admin/ctl/real_wiring.py", "SCOPE-URL"'
    assert text.count(old) == 3
    return text.replace(old, '"src/trader/admin/ctl/public_settings.py", "SCOPE-URL"')


write('tests/architecture/rules/scope.py', scope)
write('tests/unit/boundary/test_scope_rule.py', lambda text: once(
    text,
    'assert {grant.path for grant in urls} == {"src/trader/admin/ctl/real_wiring.py"}',
    'assert {grant.path for grant in urls} == {"src/trader/admin/ctl/public_settings.py"}'))
write('tests/unit/ctl/test_market_scope.py', lambda text: once(
    once(text, 'def test_the_composition_root_takes_only_hosts_and_helpers_from_the_exchange_wiring()',
         'def test_the_composition_root_takes_only_hosts_and_helpers_from_public_settings()'),
    'node.module == "trader.admin.ctl.real_wiring"',
    'node.module == "trader.admin.ctl.public_settings"').replace(
        '        "RegistryDefaults",\n        "read_settings",',
        '        "RegistryDefaults",\n        "production_read_settings",\n        "read_settings",'))
