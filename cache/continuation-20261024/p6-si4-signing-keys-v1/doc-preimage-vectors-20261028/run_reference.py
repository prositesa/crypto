from pathlib import Path
import hashlib,json,subprocess,sys
out=Path(__file__).resolve().parent
inputs=out/"prepared-static.json"
assert hashlib.sha256(inputs.read_bytes()).hexdigest()=="813f04ecffe65e968c604d9e637361cfcc6683497107046b9c4ef3ee05221a91"
expected_image="sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba"
def image():
 return subprocess.check_output(["docker","image","inspect","trader-linux-test:c4c2f8cdce5c","--format","{{.Id}}"],text=True).strip()
assert image()==expected_image
script=(out/"reference_in_container.template.py").read_text(encoding="utf-8").replace("__PINNED_INPUT_JSON__",repr(inputs.read_text(encoding="utf-8")))
(out/"reference_in_container.actual.py").write_text(script,encoding="utf-8",newline="\n")
command=["docker","run","--rm","--network","none","--read-only","--tmpfs","/tmp:rw,nosuid,nodev,size=16777216","-i","--entrypoint","/opt/venv/bin/python",expected_image,"-I","-X","utf8","-"]
done=subprocess.run(command,input=script,capture_output=True,text=True,encoding="utf-8")
(out/"reference.stdout.json").write_text(done.stdout,encoding="utf-8",newline="\n")
(out/"reference.stderr.log").write_text(done.stderr,encoding="utf-8",newline="\n")
record={"status":"REFERENCE_EXECUTED","root_idle_release":"explicit ROOT NEW_TASK after successful P5 profile; no timing credit","command":command,"exit":done.returncode,"image_before":expected_image,"image_after":image(),"input_sha256":hashlib.sha256(inputs.read_bytes()).hexdigest(),"script_sha256":hashlib.sha256(script.encode("utf-8")).hexdigest(),"stdout_sha256":hashlib.sha256(done.stdout.encode("utf-8")).hexdigest(),"stderr_sha256":hashlib.sha256(done.stderr.encode("utf-8")).hexdigest()}
record["qualified"]=done.returncode==0 and record["image_after"]==expected_image and record["input_sha256"]=="813f04ecffe65e968c604d9e637361cfcc6683497107046b9c4ef3ee05221a91"
(out/"reference-execution.json").write_text(json.dumps(record,indent=2),encoding="utf-8",newline="\n")
print(json.dumps(record),flush=True)
if not record["qualified"]:
 print(done.stderr[-8000:]); print(done.stdout[-3000:]); raise SystemExit(done.returncode or 1)
r=json.loads(done.stdout); assert r["status"]=="INDEPENDENT_OPENSSL_REFERENCE_VERIFIED" and len(r["vectors"])==5
print("OPENSSL",r["openssl_version"].splitlines()[0],"PYTHON",r["python"],"LENGTHS",[v["raw_signature_bytes"] for v in r["vectors"]],flush=True)
