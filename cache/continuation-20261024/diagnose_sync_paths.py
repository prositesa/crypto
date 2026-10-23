import importlib.util
import sys
from pathlib import Path

root = Path('C:/Users/NSDAA/CRYPTO')
spec = importlib.util.spec_from_file_location('sync_path_diagnostic', root / 'scripts/sync_state.py')
assert spec and spec.loader
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)
original = module.Folder.local

def checked(self, relative):
    if module.unsafe_path(relative):
        print('REJECTED_PATH', self.prefix, repr(relative), flush=True)
    return original(self, relative)

module.Folder.local = checked
if len(sys.argv) > 1:
    raise SystemExit(module.main(['status']))
walk = module.Walk()
folder = module.Folder('cache', root / '.cache', is_cache=True)
module.walk_folder(folder, walk, windows=True)
bad = [item.path for item in walk.seen if module.unsafe_path(item.path)]
print('CANDIDATE_UNSAFE_NAMES', bad, flush=True)
print('Candidates', len(walk.seen), 'skipped', len(walk.skipped), flush=True)
