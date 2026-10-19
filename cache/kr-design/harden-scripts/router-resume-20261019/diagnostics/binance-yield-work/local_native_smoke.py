"""LOCAL container-only bootstrap: explicit offline websockets stub, not native proof."""
from pathlib import Path
import sys
sys.path.insert(0, '/stub')
import websockets
websockets.__version__ = '17.2'  # identity check stand-in; no real transport is exercised
path = Path('/work/diagnostics/binance-yield-work/native_dayfile_burst.py')
print('LOCAL OFFLINE STUB SMOKE; not native dependency/transport evidence', file=sys.stderr)
exec(compile(path.read_bytes(), str(path), 'exec'), {'__name__':'__main__'})
