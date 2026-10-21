import cryptography,inspect,json,os,platform
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
assert cryptography.__version__=="50.0.2"
assert os.getuid()==os.getgid()==1000 and os.path.expanduser("~")=="/home/tester"
key=memoryview(bytes(range(32))); target=bytearray(32)
written=HKDF(hashes.SHA256(),32,salt=None,info=b"public API probe").derive_into(key,target)
assert type(written)is int and written==32
a=AESGCM(target);key.release()
for i in range(len(target)):target[i]=0
print(json.dumps({"cryptography":cryptography.__version__,"HKDF_signature":str(inspect.signature(HKDF)),"derive_into_signature":str(inspect.signature(HKDF.derive_into)),"AESGCM_signature":str(inspect.signature(AESGCM)),"derive_into_accepts_readonly_memoryview_mutable_target":True,"AESGCM_accepts_mutable_target":True,"Python":platform.python_version(),"machine":platform.machine(),"uid":os.getuid(),"HOME":os.path.expanduser("~")},sort_keys=True))
