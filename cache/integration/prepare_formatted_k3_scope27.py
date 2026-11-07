from pathlib import Path
import ast
import subprocess
R=Path('C:/Users/NSDAA/CRYPTO')
p=R/'.cache/integration/prepare_async_k3_focused27.py'
text=p.read_text(encoding='utf-8')
old="HEAD='dd36aa7c840664c53e135b49692234f25c907d0e'"
assert text.count(old)==1
text=text.replace(old,"HEAD='8476f08b4cd730b1ad08fa0c5a35ba1c0e48ba75'")
text=text.replace("Q=R/'.cache/async-dd3-k3-27'","Q=R/'.cache/async847-k3-27'")
text=text.replace('P5-ASYNC-DD3-K3-NEW15-AFFECTED12-X86','P5-ASYNC-847-K3-NEW15-AFFECTED12-X86')
ast.parse(text)
out=R/'.cache/integration/prepare_async_k3_focused27_formatted.py'
assert not out.exists();out.write_text(text,encoding='utf-8',newline='\n')
subprocess.run(['C:/Python314/python.exe','-I','-B','-X','utf8',str(out)],cwd=R,check=True)
