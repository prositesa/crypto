from pathlib import Path
import json

Q=Path(__file__).resolve().parent
(Q/'ROOT_56_REVIEW_HOST_PREPARER_FAILURE.json').write_text(json.dumps({'state':'FAILED_BEFORE_PROOF_OR_RELEASE_OR_TARGET','cause':'PowerShell rejected nested quoting in the host preparer; dependent missing-file attempt also failed. No source/evidence was written and no native call occurred.','correction':'Use this literal file with checked native exit instead of composing nested shell/Python string code.'},indent=2)+'\n',encoding='utf-8')
t=(Q/'root_coherent_review_25242.py').read_text(encoding='utf-8')
before="HEAD='25242376052d3adaa63b7fa4918c9b5525645a02'"
assert t.count(before)==1
t=t.replace(before,"HEAD='56dc0bb0edeed822e3e54732cf77e7acbd966e71'")
t=t.replace('current25242','current56dc')
marker="out=Q/'ROOT_COHERENT_SOURCE_REVIEW_25242.json'"
assert t.count(marker)==1
extra="""
census=Q/'child-census-remedy-v1/ROOT_CENSUS_SOURCE_REVIEW.json'
assert hashlib.sha256(census.read_bytes()).hexdigest()=='5847998c9b1c48405207c53150f5df58283659a2a5bc2d65a8396e50cdeda40a'
assert hashlib.sha256(raw(HEAD,'scripts/linux_si9_root_control.py')).hexdigest()=='9911ab69801d453fd330f0674c2a3a802251a1cf603689b7f0d30b2ce683043a'
assert subprocess.check_output(['git','diff','--name-only','0ee9d5b22',HEAD],cwd=ROOT).decode().splitlines()==['docs/HANDOFF.md']
assert subprocess.check_output(['git','diff','--name-only','252423760',HEAD],cwd=ROOT).decode().splitlines()==['docs/HANDOFF.md','scripts/linux_si9_root_control.py','tests/unit/scaffold/test_linux_si9_root_control.py']
arm=json.loads((Q/'child-census-remedy-v1/native-arm-current-17e86-v1/RESULT.json').read_text(encoding='utf-8'))
assert arm['exit']==0 and arm['findings']==[] and arm['source_before']==arm['source_after'] and arm['projection_before']==arm['projection_after']
assert arm['summary']['steps']['pytest-B']['report']['outcomes']=={'passed':9} and arm['summary']['router']['removed'] is True
result['census_review_sha256']=hashlib.sha256(census.read_bytes()).hexdigest()
result['census_native_evidence']='Actual strict9 each on x86 original0ee and ARM17e86, raw46c0bd75/ab0e2932; current56 differs from source0ee only in HANDOFF. Native selection changed only in this reviewed census; original waitpid-before-signal/finalECHILD/subreaper/timer/pidfd/ownedretirement remain exact. No Root/Role acceptance from ordinary evidence.'
result['source_pins']['scripts/linux_si9_root_control.py']=hashlib.sha256(raw(HEAD,'scripts/linux_si9_root_control.py')).hexdigest()
result['source_pins']['tests/unit/scaffold/test_linux_si9_root_control.py']=hashlib.sha256(raw(HEAD,'tests/unit/scaffold/test_linux_si9_root_control.py')).hexdigest()
result['historical_25242_relation']='17c87b9b retained only as the old252 relation, never relabelled current56. This receipt independently rederives actual current Git ZIP/ordered inventory/164inputs/seven payloads and relates new census through dedicated review plus native9each.'
"""
t=t.replace(marker,extra+"out=Q/'ROOT_COHERENT_SOURCE_REVIEW_56DC.json';assert not out.exists()")
p=Q/'root_coherent_review_56dc.py'; assert not p.exists(); p.write_bytes(t.encode('utf-8'))
print(p)
