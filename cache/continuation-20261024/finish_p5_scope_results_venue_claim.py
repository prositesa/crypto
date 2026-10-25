from pathlib import Path
import subprocess
root=Path("C:/Users/NSDAA/CRYPTO");old=root/".cache/continuation-20261024/checkpoint_p5_scope_results_claim_venue.py";new=old.with_name("checkpoint_p5_scope_results_claim_venue_v2.py");assert not new.exists()
s=old.read_text();s=s.replace("assert not out.exists();out.mkdir()","assert out.exists() and not (out/'receipt.json').exists()")
a='subprocess.run(["git","-c","core.fsmonitor=false","apply","--check",str(patch)],cwd=p5,check=True)'
b='subprocess.run(["git","-c","core.fsmonitor=false","apply","--check","-"],cwd=p5,input=patch.read_bytes().replace(b"\\r\\n",b"\\n"),check=True)'
assert s.count(a)==1;s=s.replace(a,b,1)
needle='"qualification":"Sourceproposal peer only;'
assert needle in s;s=s.replace(needle,'"patch_transport":"OriginalCRLFpatchretained; drycheckstdin normalizesCRLFtoLF only, originalSHA014625 unchanged. Firstrawgitapplycheckfailedbeforeanytrackedwrites. Independenthunks/AST checks use normalizedtext andmustmatchproposal candidateSHA.",'+needle)
new.write_text(s,encoding="utf-8",newline="\n")
subprocess.run(["C:/Python314/python.exe","-I",str(new)],cwd=root,check=True)