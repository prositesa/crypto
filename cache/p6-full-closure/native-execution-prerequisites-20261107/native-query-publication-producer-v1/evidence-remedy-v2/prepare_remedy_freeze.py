from pathlib import Path
import subprocess

q = Path(__file__).parent
source = (q.parent / 'freeze_source_checkpoint.py').read_text(encoding='utf-8')
source = source.replace('facd48c5de2951c92dd6a4a835c0df3ad2056482', 'd7cbc1f704ffb8eec262ffd9b3822f509f669a06')
source = source.replace("'whole2 Ruff/check+format+strict mypy PASS'", "'whole changed9 Ruff/check+format+strict mypy PASS'")
source = source.replace("'new_literal_cases': 17", "'new_literal_cases': 18")
source = source.replace("'P6 development binding pending'", "'coherent comparator dependency integrated; P6 actual full publisher binding pending'")
target = q / 'freeze_remedy_source.py'
target.write_text(source, encoding='utf-8')
subprocess.run(['C:/Python314/python.exe', '-I', '-B', str(target)], check=True)
