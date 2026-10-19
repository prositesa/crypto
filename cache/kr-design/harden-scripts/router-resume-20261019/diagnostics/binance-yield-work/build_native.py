"""Build a standalone stdin diagnostic; writes only this local shadow tool."""
import ast
from pathlib import Path

HERE = Path(__file__).resolve().parent
support = (HERE / 'yield_controls.py').read_text()
diagnostic = (HERE / 'dayfile_burst.py').read_text()
def section(text, name):
    node = next(node for node in ast.parse(text).body if getattr(node, 'name', None) == name)
    return ast.get_source_segment(text, node)

header = '''"""Read-only production99 load; proposed87 derived in memory. Output only bounded/tmp."""
import asyncio, contextlib, hashlib, json, os, sys, tempfile, time, types
from pathlib import Path
from unittest import mock
import websockets
assert websockets.__version__ == '17.2'
BASELINE_SHA = '99d986e02fecef0dcc49c4fed6473d4c6035b452059a637bbda32a2f0a290b2a'
CANDIDATE_SHA = '87ed3190102123f274ac01da09b30b684f5547de73307fc0ddb9d8e6055e4d03'
BUNDLE_SHA = '00b256ff8626431c1b7fac00c90cef3513b10e6d16d3e31bac5cb7a3ce1e8c7f'
source_path = Path('/data/recorder/xv_tops.py')
assert source_path.stat().st_size <= 524288
SOURCE = source_path.read_bytes()
assert hashlib.sha256(SOURCE).hexdigest() == BASELINE_SHA
def load(candidate):
    source = SOURCE.decode()
    if candidate:
        old = '    counts = COUNTS.setdefault(venue, [0, 0])\\n'
        assert source.count(old) == 1
        source = source.replace(old, old + '    yield_every = 16 if venue == "binance" else 64\\n')
        old = '                        if received_since_yield >= 64:\\n'
        assert source.count(old) == 1
        source = source.replace(old, '                        if received_since_yield >= yield_every:\\n')
    expected = CANDIDATE_SHA if candidate else BASELINE_SHA
    assert hashlib.sha256(source.encode()).hexdigest() == expected
    name = 'diagnostic_candidate16' if candidate else 'diagnostic_baseline64'
    module = types.ModuleType(name)
    module.__file__ = '/tmp/' + name + '.py'  # virtual compiler name; never written
    sys.modules[name] = module
    exec(compile(source, module.__file__, 'exec'), module.__dict__)
    def refused(*args, **kwargs): raise AssertionError('live lock/log/REST forbidden')
    module.take_lock = module.take_legacy_guard = module.setup_logging = refused
    return module
def audit(event, args):
    if event in {'socket.connect','socket.bind','socket.sendto','socket.getaddrinfo','fcntl.flock'}:
        raise AssertionError('network/live locks forbidden')
    if event == 'open':
        path, mode, flags = args
        if isinstance(path, (str, bytes)) and flags & (os.O_WRONLY|os.O_RDWR|os.O_CREAT|os.O_TRUNC|os.O_APPEND):
            if not os.fsdecode(path).startswith('/tmp/binance-yield-'):
                raise AssertionError('write outside diagnostic scratch forbidden')
    if event in {'os.mkdir','os.remove','os.rmdir'}:
        path = os.fsdecode(args[0])
        dir_fd = args[2] if event == 'os.mkdir' else args[1]
        if not os.path.isabs(path) and dir_fd not in (None, -1):
            path = str((Path('/proc/self/fd') / str(dir_fd)).readlink() / path)
        if not path.startswith('/tmp/binance-yield-'):
            raise AssertionError('mutation outside diagnostic scratch forbidden')
'''
main = '''
bundle_path = Path('/data/recorder/xv_replay_frames.json')
assert bundle_path.stat().st_size <= 25*1024*1024
raw = bundle_path.read_bytes()
assert hashlib.sha256(raw).hexdigest() == BUNDLE_SHA
frames = [row['raw'] for row in json.loads(raw)['venues']['binance']['frames']]
sys.addaudithook(audit)
results = [asyncio.run(case(candidate, frames, 120000, Path('/tmp'), Path('/data/tape'))) for candidate in (False, True)]
assert results[0]['semantic_top_calls'] == results[1]['semantic_top_calls']
assert results[0]['semantic_top_sha256'] == results[1]['semantic_top_sha256']
print(json.dumps({'schema':1,'python':sys.version,'websockets':websockets.__version__,
  'bundle_sha256':BUNDLE_SHA,'cases':results,
  'scope':'Actual source99 read-only; proposed87 exact transform in memory. Real Sink/DayFile/fsync/flusher/lag, observational top count/digest subclass (CPU included), genuine ready-only frames. Production reserve constants unchanged and real public /data/tape statvfs checked; writes only/tmp/binance-yield-*. No REST/WebSocket transport/main/live lock/log/maintenance. Lag reporting shortened to .25s; /tmp storage differs from NVMe. Diagnostic does not replace native paced/live acceptance.'}, indent=2))
'''
text = header + '\n\n' + '\n\n'.join(section(support, name) for name in ('ReadyWire', 'names'))
text += '\n\n' + section(diagnostic, 'case') + '\n' + main
compile(text, '<native-diagnostic>', 'exec')
(HERE / 'native_dayfile_burst.py').write_text(text, encoding='utf-8', newline='')
