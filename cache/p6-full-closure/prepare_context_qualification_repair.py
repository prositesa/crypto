from pathlib import Path

base = Path("C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure")
text = (base / "qualify_arm_context.py").read_text(encoding="utf-8")
text = text.replace("import sys\n", "import sys\nimport zipfile\n")
text = text.replace('frozen = base / "native-first"\nsource = frozen / "source"', 'frozen = base / "repair-direntry-v1/native-repair"')
text = text.replace('report = base / "actual-arm-context-first"\nreport.mkdir()', '''report = base / "actual-arm-context-repair"
report.mkdir()
source = report / "clean-source"
source.mkdir()
with zipfile.ZipFile(frozen / "frozen.zip") as archive:
    actual_names = {name for name in archive.namelist() if not name.endswith("/")}
    assert actual_names == set(manifest["files"])
    archive.extractall(source)
assert {p.relative_to(source).as_posix() for p in source.rglob("*") if p.is_file()} == set(manifest["files"])''')
(base / "qualify_arm_context_repair.py").write_text(text, encoding="utf-8", newline="\n")
