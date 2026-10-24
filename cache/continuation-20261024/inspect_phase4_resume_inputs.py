from pathlib import Path
import json
root=Path('C:/Users/NSDAA/CRYPTO')
base=root/'.cache/continuation-20261024'
for rel in ['accept_h4_r11_54.py','release_h4_r11_165.py','release_h4_frozen_pack.py','run_h4_frozen_pack.py','prepare_h4_next_ready.py','prepare_h4_r11_57.py']:
    p=base/rel
    print('\nFILE', rel, '\n',p.read_text(encoding='utf-8'))
for rel in ['h4-execution/obligations/current-inventory.json','h4-execution/acceptance/first356.json']:
    p=base/rel
    if p.exists():
        print('\nJSON',rel,'\n',p.read_text(encoding='utf-8')[:22000])
for p in sorted((base/'h4-execution').iterdir()):
    print('DIR',p.name)
    if p.is_dir() and p.name in ['launchers','acceptance','obligations','packs']:
        print('\n'.join(str(q.relative_to(base)) for q in sorted(p.iterdir())))
