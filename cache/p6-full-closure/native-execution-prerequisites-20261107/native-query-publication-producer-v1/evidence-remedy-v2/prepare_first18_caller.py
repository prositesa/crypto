from pathlib import Path
import subprocess

q = Path(__file__).parent
source = (q.parent / 'prepare_first17_caller.py').read_text(encoding='utf-8')
source = source.replace('facd48c5de2951c92dd6a4a835c0df3ad2056482', 'd7cbc1f704ffb8eec262ffd9b3822f509f669a06')
source = source.replace('SOURCE_CHECKPOINT_PROOF.json', 'SOURCE_DELTA_PROOF.json')
source = source.replace('17', '18').replace('len(selectors) == 10', 'len(selectors) == 11')
source = source.replace('OMS-FACD', 'OMS-D7CBC')
target = q / 'prepare_first18_generated.py'
target.write_text(source, encoding='utf-8')
subprocess.run(['C:/Python314/python.exe', '-I', '-B', str(target)], check=True)
