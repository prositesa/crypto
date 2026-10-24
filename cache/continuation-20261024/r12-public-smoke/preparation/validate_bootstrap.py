"""Validate only public bootstrap/default settings; no runtime, transport or tests."""
import hashlib
import json
from pathlib import Path
import sys

sys.dont_write_bytecode = True
ROOT = Path('C:/Users/NSDAA/CRYPTO')
SOURCE = ROOT / '.cache/continuation-20261024/linux-archives/P4-INDEP-BASELINE/source'
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(SOURCE / 'src'))

from trader.config.bootstrap import load_bootstrap
from trader.config.settings import build_settings

path = HERE / 'bootstrap.public.toml'
bootstrap = load_bootstrap(path)
settings = build_settings(bootstrap)
result = {
    'status': 'ACTUAL_BOOTSTRAP_AND_NATIVE_DEFAULT_SETTINGS_VALIDATED_NO_NETWORK',
    'platform_scope': 'Existing Windows .venv pure parser/settings construction; not Linux CLI acceptance.',
    'bootstrap_sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
    'bootstrap': bootstrap.model_dump(mode='json'),
    'registry_setting_count': len(settings.values),
    'bootstrap_module': {'path': str(sys.modules['trader.config.bootstrap'].__file__), 'sha256': hashlib.sha256(Path(sys.modules['trader.config.bootstrap'].__file__).read_bytes()).hexdigest()},
    'settings_module': {'path': str(sys.modules['trader.config.settings'].__file__), 'sha256': hashlib.sha256(Path(sys.modules['trader.config.settings'].__file__).read_bytes()).hexdigest()},
    'network_transport_runtime_test_or_credential_access': 0,
}
with (HERE / 'bootstrap-validation.json').open('xb') as stream:
    stream.write((json.dumps(result, indent=2, sort_keys=True, ensure_ascii=True) + '\n').encode('ascii'))
print(json.dumps({'status': result['status'], 'bootstrap_sha256': result['bootstrap_sha256'], 'settings': result['registry_setting_count']}))
