from pathlib import Path
import subprocess
root=Path(r"C:/Users/NSDAA/CRYPTO");base=root/".cache/continuation-20261024"
text=(base/"checkpoint_p5_userevent_native_source.py").read_text()
text=text.replace('out=base/"phase5-continuation/E1/userevent-native-source-checkpoint"','out=base/"phase5-continuation/E1/userevent-native-source-checkpoint-v2"')
old='    assert newtext.count("## Now (")==1'
new='''    lines=newtext.splitlines()
    seen_now=seen_board=seen_summary=0
    for i,line in enumerate(lines):
        if line.startswith("## Now ("):
            seen_now+=1
            if seen_now>1:lines[i]=line.replace("## Now (","## Historical checkpoint (former Now; ",1)
        if line.startswith("## Work board ("):
            seen_board+=1
            if seen_board>1:lines[i]=line.replace("## Work board (","## Historical work board (",1)
        if line.startswith("## ملخص للمستخدم"):
            seen_summary+=1
            if seen_summary>1:lines[i]="## Historical Arabic summary (superseded)"
    newtext="\\n".join(lines)+"\\n"
    assert sum(line.startswith("## Now (") for line in newtext.splitlines())==1'''
assert text.count(old)==1;text=text.replace(old,new)
p=base/"checkpoint_p5_userevent_native_source_v2.py";assert not p.exists();p.write_text(text,encoding="utf-8",newline="\n")
raise SystemExit(subprocess.run([r"C:/Python314/python.exe","-I",str(p)],cwd=root).returncode)