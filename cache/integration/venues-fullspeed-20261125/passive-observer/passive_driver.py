import hashlib,json,sys
N = 10033
EXPECTED_SHA256 = '919b9ef9b21ba3ac5e9f364f0e4b1074d21b6744236baf3c92a83d3c7028f96f'
print(json.dumps({'passive_frame':'PYTHON_BEGIN'}),file=sys.stderr,flush=True)
source=sys.stdin.buffer.read(N)
actual=hashlib.sha256(source).hexdigest()
print(json.dumps({'passive_frame':'STDIN_N','N':len(source),'sha256':actual}),file=sys.stderr,flush=True)
extra=sys.stdin.buffer.read(1)
print(json.dumps({'passive_frame':'STDIN_EOF','eof':extra==b''}),file=sys.stderr,flush=True)
if len(source)!=N or actual!=EXPECTED_SHA256 or extra:
    raise SystemExit('passive exactstdin/N/SHA/EOF refused')
exec(compile(source,'<passive-data-readonly>','exec'),{'__name__':'__main__'})
