from pathlib import Path
import zipfile
root=Path('C:/Users/NSDAA/CRYPTO')
with zipfile.ZipFile(root/'.cache/p5-financial-read-v3-first1/frozen.zip')as z:
    lines=z.read('src/trader/store/repos/risk_publication.py').decode('utf-8').splitlines()
    print('\n'.join(lines[:63]));print('\n'.join(lines[283:338]));print('\n'.join(lines[367:405]))
