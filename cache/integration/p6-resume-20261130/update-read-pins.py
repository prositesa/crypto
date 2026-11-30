import importlib.util
from pathlib import Path

root = Path('C:/Users/NSDAA/CRYPTO')
worktree = root / '.claude/worktrees/p6-risk-human-waits-20261130'
spec = importlib.util.spec_from_file_location('existing_pin_generator', root / '.cache/si-impl/SI2/tools/make_pins.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
module.WORKTREE = worktree
module.DATA = worktree / 'src/trader_safebox/data/allowlist'
module.FROZEN = worktree / 'tests/safebox/frozen'
module.TITLES = {name: module.TITLES[name] for name in ('binance', 'kraken')}
raise SystemExit(module.main())
