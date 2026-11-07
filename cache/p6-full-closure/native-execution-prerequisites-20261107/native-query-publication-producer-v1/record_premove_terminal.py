from pathlib import Path
import hashlib
import json

q = Path('C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/native-execution-prerequisites-20261107/native-query-publication-producer-v1')
short = Path('C:/Users/NSDAA/CRYPTO/.cache/hist227/query-h1')
result = json.loads((short/'h/RESULT.json').read_text(encoding='utf-8'))
summary_path = Path(result['summary_path'])
summary = json.loads(summary_path.read_text(encoding='utf-8'))
report = summary['steps']['pytest-A']['report']
guards = result['checks']['source'] == [] and result['checks']['own_containers'] == '' and not result['check_errors']
assert guards, 'Record original guard failure separately; never edit held source here.'
assert result['source_head'] == 'd6dc7bc9c48623dbc7c449dc8eae9ee572d73826'
assert summary['steps']['snapshot']['files'] == 2478 and summary['steps']['snapshot']['skipped'] == 0
assert report['skips'] == {} and report['deselected'] == 0
expected = json.loads((q/'CURRENT_HARDENING_COUNT_RELATION.json').read_text(encoding='utf-8'))['expected_current_total']
total = sum(report['outcomes'].values())
green = result['qualified_bounded_observation'] and report['outcomes'] == {'passed':expected} and not report['failures']
status = 'GREEN' if green else 'RED' if total == expected and report['failures'] else 'UNQUALIFIED_COUNT_OR_COLLECTION'
qualification = {
    'actual_scope':'Whole current H1-H5, exact original CLI tests/hardening, 34 modules before any OMS algorithm extraction.',
    'source_head':result['source_head'],'status':status,'outcomes':report['outcomes'],
    'expected_total_from_original1324_plus_one_new_H3':expected,'actual_total':total,
    'source_zip_sha256':hashlib.sha256((short/'current.zip').read_bytes()).hexdigest(),
    'raw_path':str(short/'h/run.log'),'raw_sha256':result['log_sha256'],
    'summary_path':str(summary_path),'summary_sha256':hashlib.sha256(summary_path.read_bytes()).hexdigest(),
    'platform':summary['machine'],'python':summary['python'],
    'source_index_ALLphysical_archive_caller_image_held':True,'own_container_retired':True,
    'failures':report['failures'],'pre_move_ready':green,
    'original77_RED_and516f23_andGuard9_27_7_retained':True,
    'not_a_whole_phase_or_source_adoption_acceptance':True,
    'quiet_TRAIN6E':'No new Docker/native after this baseline until Root/Claude terminal release. Source/statics only.',
}
dest = q/'ACTUAL_CURRENT_PREMOVE_H1H5_QUALIFICATION.json'
dest.write_text(json.dumps(qualification,indent=2)+'\n',encoding='utf-8')
p = Path('docs/HANDOFF.md')
text = p.read_text(encoding='utf-8')
start = 'CLAIM BEFORE SOURCE: Root01a187fc coordinator / E11 e11_integrated_review author / win-naji.'
new = ('E11 owns the native reservation-bound normal-order QUERY producer on codex/p5-native-query-publication, with Root coordination and P6 as the actual Source consumer. '
       'Only OMS and the new whole native-query test are leased. Effective plan a370c679, E1/E3/E13/E17 and Amendment 5 remain unchanged. '
       'Before product extraction, the actual current whole H1-H5 baseline on d6dc7bc9c finished '+status+' with '+str(report['outcomes'])+'. '
       'Expected count '+str(expected)+' and actual '+str(total)+'. Raw '+result['log_sha256'][:12]+', full2478 and ZIPeecfda34. '
       'Source, index, all physical files, archive, caller and image held; owned container retired. No skips or deselections. '
       'Evidence: native-query-publication-producer-v1/ACTUAL_CURRENT_PREMOVE_H1H5_QUALIFICATION.json. '
       'Original 77e9 RED, control23 and Guard9/27/7 remain separate historical evidence. '
       'The two-method preparation/pending ABI is agreed with P6. Actual QUERY evidence and original VenueFill receptions are retained without fabricated STREAM. '
       'OMS writes inside the existing Source FULL transaction; financial completion precedes the same original OMS machine advancement and final pass marker. '
       'SYSTEM/ALGO, PAPER schedules and absence require their genuine separate producers; no global reduction gate or fabricated reservation is added. '
       +('Next: implement the coherent OMS producer and whole tests, then source/statics only while Claude TRAIN6E runs. ' if green else 'Next: diagnose the actual retained failures or count concern and obtain their owned disposition before any algorithm extraction. ')
       +'No new native until explicit quiet-turn release. Full Source integration, required final gates, ARM, MAIN and Phases 5/6 remain open.')
lines = text.splitlines(keepends=True)
count = 0
for i,line in enumerate(lines):
    if start in line:
        at = line.index(start)
        lines[i] = line[:at]+new+(' |\n' if line.rstrip().endswith('|') else '\n')
        count += 1
assert count == 2, count
text = ''.join(lines)
heading = '## Summary for the user\n'
assert text.count(heading) == 1
text = text.replace(heading,heading+'\n- The current pre-move H1-H5 baseline for the QUERY OMS producer is '+status+' on d6dc7bc9c: '+str(report['outcomes'])+'. All original guards held and the test container retired. This is the prerequisite before changing the product algorithm, not full phase acceptance. Next is the actual owned source or failure repair. New native work is held for Claude TRAIN6E; source and static work continue.\n',1)
p.write_text(text,encoding='utf-8',newline='\n')
print(json.dumps({k:v for k,v in qualification.items() if k!='failures'},indent=2))
