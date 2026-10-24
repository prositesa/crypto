from pathlib import Path
import hashlib
import subprocess
import sys
root=Path('C:/Users/NSDAA/CRYPTO');cache=root/'.cache/continuation-20261024';h4=cache/'h4-execution';out=h4/'packs/indep02-native-mapping-v2'
assert not out.exists();out.mkdir()
old=h4/'packs/indep02-native-59ac/prepare_catalogue.py';text=old.read_text(encoding='utf-8')
archive=cache/'linux-archives/P4-INDEP-MAPPING-V2'
text=text.replace('P4-INDEP-BASELINE','P4-INDEP-MAPPING-V2').replace('INDEP02-NATIVE-59AC','INDEP02-NATIVE-MAPPING-V2')
text=text.replace('734ca39ea3440ba233c93efc56ed031593c0514b081596baf92f2dd8f8660d86',hashlib.sha256((archive/'manifest.json').read_bytes()).hexdigest())
text=text.replace('59ac6ae2515365fbd17cb19191cd3c356742e8d4','350995e3060415e017a86645f4e0f2365b8ff7e2')
text=text.replace("native_log = ARCHIVE / 'P4-INDEP-NATIVE/run.log'","native_log = ROOT / '.cache/continuation-20261024/linux-archives/P4-INDEP-BASELINE/P4-INDEP-NATIVE/run.log'")
text=text.replace("pin(ARCHIVE / 'P4-INDEP-NATIVE/result.json')","pin(ROOT / '.cache/continuation-20261024/linux-archives/P4-INDEP-BASELINE/P4-INDEP-NATIVE/result.json')")
text=text.replace('on59ac.','on350995e3 after exact baseline assertion move only.')
generator=out/'prepare_catalogue.py';generator.write_text(text,encoding='utf-8',newline='\n')
subprocess.run([sys.executable,'-I',str(generator)],cwd=root,check=True)
