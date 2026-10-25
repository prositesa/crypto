from pathlib import Path
root=Path('C:/Users/NSDAA/CRYPTO')
p=root/'.cache/continuation-20261024/check_actual_linux_integration47_mypy.py'
assert not p.exists()
text=(root/'.cache/continuation-20261024/check_actual_linux_metadata39_mypy.py').read_text(encoding='utf-8')
text=text.replace("out=base/'metadata8-and-cli-alias-checkpoint'","out=base/'focused-l6-integration-source-checkpoint-v2'")
text=text.replace("'metadata8-and-cli-alias-checkpoint']:","'metadata8-and-cli-alias-checkpoint','focused-l6-integration-source-checkpoint-v2']:")
text=text.replace('assert len(pins)==39','assert len(pins)==47')
text=text.replace("'source39_unchanged'","'source47_unchanged'")
text=text.replace('af5bcd0896be8c0aebe480d8317aef4f9e71900c','74b613d9da0bf599b8462924914008a602a1db39')
p.write_text(text,encoding='utf-8',newline='\n')
print(str(p),flush=True)