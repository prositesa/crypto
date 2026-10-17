import zipfile, hashlib, base64, sys, io, csv, collections, datetime as d
for p in sys.argv[1:]:
    b = open(p, 'rb').read()
    print('==', p, len(b), 'md5hex', hashlib.md5(b).hexdigest().upper(), 'md5b64', base64.b64encode(hashlib.md5(b).digest()).decode())
    z = zipfile.ZipFile(io.BytesIO(b))
    for i in z.infolist():
        print('  member', i.filename, i.file_size, 'compressed', i.compress_size, i.date_time)
    name = z.infolist()[0].filename
    raw = z.read(name)
    txt = raw.decode('utf-8', errors='replace')
    lines = txt.splitlines()
    print('  rows', len(lines))
    for l in lines[:4]: print('  |', l[:300])
    print('  last |', lines[-1][:300])
