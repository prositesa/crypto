from pathlib import Path
p=Path('C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/p5-bybit-position-margin-20261104/freeze_ready.py')
t=p.read_text(encoding='utf-8');p.write_bytes(t.replace('==0for','==0 for').encode('utf-8'))
