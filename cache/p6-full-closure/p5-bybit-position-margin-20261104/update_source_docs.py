from pathlib import Path
out=Path('C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/p5-bybit-position-margin-20261104')
p=out/'files/src/trader/adapters/bybit/recon_reads.py';t=p.read_text(encoding='utf-8').replace('configuration reads and the liquidation history;', 'configuration reads beyond account margin facts and the liquidation history;')
anchor='The trailing stop is position-level (``position/trading-stop`` carries no orderLinkId), so a query\n';assert t.count(anchor)==1
t=t.replace(anchor,'Position margin comes from a fresh account/info read through the same SignedReads; deprecated\ntradeMode is never evidence. Missing, classic and portfolio modes fail the position read.\n\n'+anchor);p.write_bytes(t.encode('utf-8'))
p=out/'files/src/trader/adapters/bybit/key_reads.py';t=p.read_text(encoding='utf-8').replace('    """The connect-time key and account reads of one Bybit account."""','    """The signed key and account reads of one Bybit account."""');p.write_bytes(t.encode('utf-8'))
