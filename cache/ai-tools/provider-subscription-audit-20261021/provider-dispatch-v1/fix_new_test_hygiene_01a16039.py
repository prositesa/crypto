"""Limited mechanical hygiene of own unpublished new test only."""
from pathlib import Path

path = Path(__file__).resolve().parent / "source/tests/test_provider_dispatch.py"
raw = path.read_bytes().decode("utf-8")
raw = raw.replace("SeatState(True, ", "SeatState(ready=True, plan=")
raw = raw.replace("SeatState(False, ", "SeatState(ready=False, plan=")
raw = raw.replace("SeatState(True)", "SeatState(ready=True)")
raw = raw.replace("SeatState(False)", "SeatState(ready=False)")
for names in ("role,expected", "field,value", "field,value,code", "started,received"):
    raw = raw.replace('"' + names + '"', repr(tuple(names.split(","))))
path.write_bytes(raw.encode("utf-8"))
