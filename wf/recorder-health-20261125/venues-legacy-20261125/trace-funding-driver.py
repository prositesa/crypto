import datetime as dt, hashlib, json, sys, time
def marker(stage, **values):
    print(json.dumps({'trace_frame': stage, 'utc': dt.datetime.now(dt.UTC).isoformat(),
                      'monotonic_ns': time.monotonic_ns(), **values}), file=sys.stderr, flush=True)
marker('PYTHON_BEGIN')
N = 44742
EXPECTED_SHA256 = '2fc3a9d1ea9288c6b851a823f2720446fab382573b62320f4af66774d143d196'
chunks = []
received = 0
progress = 0
while received < N:
    chunk = sys.stdin.buffer.read(min(16384, N - received))
    if not chunk:
        break
    chunks.append(chunk)
    received += len(chunk)
    if progress < 4:
        marker('STDIN_PROGRESS', received=received, expected=N)
        progress += 1
payload = b''.join(chunks)
marker('STDIN_N', received=len(payload), expected=N, sha256=hashlib.sha256(payload).hexdigest())
extra = sys.stdin.buffer.read(1)
marker('STDIN_EOF', extra_bytes=len(extra), eof=(extra == b''))
if len(payload) != N or extra or hashlib.sha256(payload).hexdigest() != EXPECTED_SHA256:
    raise RuntimeError('Diagnostic stdin framing/hash differs; original reader not executed')
exec(compile(payload, '<venues-funding-substage-trace>', 'exec'), {'__name__': '__main__'})
