import importlib.util
import json
from pathlib import Path

spec = importlib.util.find_spec('trader')
result = {
    'origin': spec.origin if spec else None,
    'locations': list(spec.submodule_search_locations or []) if spec else [],
    'qualification': 'Installed shared venv origin only; no test import or product execution',
}
p = Path('C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-clock-bundle-v1/SHARED_VENV_ORIGIN.json')
p.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
print(json.dumps(result, indent=2))
