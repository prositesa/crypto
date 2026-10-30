from pathlib import Path

base=Path("C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure")
original=(base/"qualify_actual_context25_976.py").read_text(encoding="utf-8")
text=original.replace("import sys\n","import sys\nimport zipfile\n").replace('source=frozen/"source"\n','').replace('image-context-v2/actual-25-976"','image-context-v2/actual-25-976-clean"')
text=text.replace('report.mkdir()\n','''report.mkdir()
source=report/"input"
source.mkdir()
with zipfile.ZipFile(frozen/"frozen.zip") as archive:
    assert archive.comment.decode("ascii")==manifest["head"]
    assert {i.filename for i in archive.infolist() if not i.is_dir()}==set(manifest["files"])
    archive.extractall(source)
assert {p.relative_to(source).as_posix() for p in source.rglob("*") if p.is_file()}==set(manifest["files"])
''')
text=text.replace('def identity():\n','''def identity():
    assert {p.relative_to(source).as_posix() for p in source.rglob("*") if p.is_file()}==set(manifest["files"])
''')
text=text.replace('"runs":[]}','"previous_failure":"actual-25-976/result.json remains RED: native run left ignored cache log files under reused frozen source; strict inventory correctlyrefused, no source/bounds changes", "runs":[]}')
(base/"qualify_actual_context25_976_clean.py").write_text(text,encoding="utf-8",newline="\n")
