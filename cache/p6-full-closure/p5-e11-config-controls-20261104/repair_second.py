from pathlib import Path
out=Path('C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/p5-e11-config-controls-20261104')
p=out/'files/tests/unit/config/test_e11_control_keys.py';t=p.read_text(encoding='utf-8').replace('from typing import TYPE_CHECKING, Final\n','from __future__ import annotations\n\nfrom typing import TYPE_CHECKING, Final\n');p.write_bytes(t.encode('utf-8'))
s=(out/'static_first.py').read_text(encoding='utf-8').replace('ruff-first.json','ruff-second.json').replace('mypy-first.log','mypy-second.log').replace('mypy-first.json','mypy-second.json').replace('mypy-cache-first','mypy-cache-second');(out/'static_second.py').write_bytes(s.encode('utf-8'))
