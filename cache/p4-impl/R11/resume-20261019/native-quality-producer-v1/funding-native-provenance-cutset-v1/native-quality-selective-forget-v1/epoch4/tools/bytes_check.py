import pathlib, sys
BASE = pathlib.Path(sys.argv[1])
for rel in ['src/trader/marketdata/publisher.py','src/trader/admin/ctl/market_source.py','src/trader/risk/market_source.py']:
    for base in ['preimages','history/source-epoch0001','history/source-epoch0002','source']:
        b = (BASE / base / rel).read_bytes()
        print(base, rel, 'nonascii', sum(1 for x in b if x > 127), 'crlf', b.count(b'\r\n'),
              'sect', b.count('M\u00a7'.encode()), 'mojibake', b.count('M\u0622\u00a7'.encode()))
