"""Undo exactly one accidental Windows-locale read of five UTF-8 test sources."""
from pathlib import Path
OUT=Path(__file__).with_name('format-key-candidate')/'source/tests/unit/vault'
for name in ['test_subkeys.py','test_index_codec.py','test_file_composition.py','test_entry_payload.py','test_authenticated_payload.py']:
    p=OUT/name
    text=p.read_bytes().decode('utf-8')
    restored=text.encode('cp1256').decode('utf-8')
    p.write_bytes(restored.encode('utf-8'))
