import hashlib
from pathlib import Path
root=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-order-machine')
target=root/'src/trader/store/repos/system_orders.py'
assert hashlib.sha256(target.read_bytes()).hexdigest()=='8801193443212f659fc9294956ef627348c00b9021a832ede01aa003f6433c54'
source=Path(__file__).parent/'system_orders.partial.py'
assert hashlib.sha256(source.read_bytes()).hexdigest()=='7ab3625c993a367cb21c3b972f1d24d38cd9158a6a055fb90b7bdb16a7675b1a'
target.write_bytes(source.read_bytes())
