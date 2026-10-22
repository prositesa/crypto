"""New two-case original-source RED only; preserve prior72 epochs."""
from pathlib import Path
here = Path(__file__).resolve().parent
path = here / "run_linux.py"
text = path.read_bytes().decode()
text = text.replace("foreign_type_hash", "known_cell_scope_flags_survive_ambiguous_prediction")
path.write_bytes(text.encode())
