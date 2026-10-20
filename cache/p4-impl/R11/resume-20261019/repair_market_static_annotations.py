from pathlib import Path
import subprocess,json,collections
base=Path('.cache/p4-impl/R11/resume-20261019')
files=list(json.loads((base/'market-source-statics-first.json').read_text())['before'])
out=base/'market-source-static-annotations'
out.mkdir(exist_ok=False)
command=['.venv/Scripts/python.exe','-I','-m','ruff','check','--output-format','json',*files]
result=subprocess.run(command,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=90)
(out/'before.stdout').write_bytes(result.stdout);(out/'before.stderr').write_bytes(result.stderr)
diagnostics=json.loads(result.stdout)
grouped={}
reasons={
 'SLF001':'fixed native producer/controller private protocol',
 'TRY300':'return evaluation remains inside the producer failure fence',
 'TRY301':'original validation is inside the producer failure fence',
}
for row in diagnostics:
    if row['code'] in reasons:
        grouped.setdefault(row['filename'],{}).setdefault(row['location']['row'],set()).add(row['code'])
for filename,rows in grouped.items():
    p=Path(filename);lines=p.read_text(encoding='utf-8').splitlines(True)
    for line,codes in rows.items():
        assert 'noqa' not in lines[line-1],(filename,line)
        reason='; '.join(reasons[code] for code in sorted(codes))
        lines[line-1]=lines[line-1].rstrip()+f'  # noqa: {", ".join(sorted(codes))} - {reason}\n'
    p.write_text(''.join(lines),encoding='utf-8',newline='\n')
(out/'receipt.json').write_text(json.dumps({'command':command,'exit':result.returncode,'diagnostics':dict(collections.Counter(r['code'] for r in diagnostics)),'annotations':{f:len(rows) for f,rows in grouped.items()},'runtime':False},indent=2))
print((out/'receipt.json').read_text())
