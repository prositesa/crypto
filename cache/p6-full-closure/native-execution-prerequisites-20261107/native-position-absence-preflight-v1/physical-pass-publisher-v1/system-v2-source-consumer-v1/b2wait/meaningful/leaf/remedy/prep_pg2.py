from pathlib import Path
Q=Path(__file__).parent
source=(Q/'pg.py').read_text(encoding='utf-8')
assert source.count("'9f61684093e57161759d5b49fc0cd091025914b1'")==1
assert source.count("Path(__file__).parent / 'pg'")==1
source=source.replace('9f61684093e57161759d5b49fc0cd091025914b1','7f08ec0b009b7b2c4f02d80a7cce7e3b94af3beb')
source=source.replace("Path(__file__).parent / 'pg'","Path(__file__).parent / 'pg2'")
(Q/'pg2.py').write_text(source,encoding='utf-8')
