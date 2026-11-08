from pathlib import Path
Q=Path(__file__).parent
source=(Q/'pg2.py').read_text(encoding='utf-8')
assert source.count('7f08ec0b009b7b2c4f02d80a7cce7e3b94af3beb')==1
assert source.count("Path(__file__).parent / 'pg2'")==1
source=source.replace('7f08ec0b009b7b2c4f02d80a7cce7e3b94af3beb','d916e8da688431c41d6c3944e9f5c0abd18e7fc3')
source=source.replace("Path(__file__).parent / 'pg2'","Path(__file__).parent / 'pg3'")
(Q/'pg3.py').write_text(source,encoding='utf-8')
