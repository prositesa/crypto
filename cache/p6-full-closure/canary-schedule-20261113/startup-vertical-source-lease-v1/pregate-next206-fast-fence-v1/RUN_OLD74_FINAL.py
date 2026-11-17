from pathlib import Path
import subprocess,sys
E=Path(__file__).parent
old=E/'CONTROLS_RESULT.json';(E/'CONTROLS_RESULT_historical811c.json').write_bytes(old.read_bytes())
script=(E/'controls/check_private_history_policy.py').read_text(encoding='utf-8').replace('control-public-scratch-v2','control-public-scratch-final')
p=E/'controls/check_private_history_policy_final.py';p.write_text(script,encoding='utf-8')
run=subprocess.run([sys.executable,'-I','-B','-X','utf8',str(p)],capture_output=True)
(E/'OLD74_FINAL.stdout').write_bytes(run.stdout);(E/'OLD74_FINAL.stderr').write_bytes(run.stderr)
print(run.stdout.decode());print(run.stderr.decode());raise SystemExit(run.returncode)
