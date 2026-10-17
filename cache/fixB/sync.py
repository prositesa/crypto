import os, shutil
root = 'C:/Users/NSDAA/CRYPTO'
dst = root + '/.cache/fixB/work'
ign = shutil.ignore_patterns('__pycache__', '*.pyc', '.pytest_cache')
for d in ('src', 'tests'):
    shutil.rmtree(f'{dst}/{d}', ignore_errors=True)
    shutil.copytree(f'{root}/{d}', f'{dst}/{d}', ignore=ign)
print('synced')
