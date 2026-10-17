# Throwaway in-memory keys, no network. Does an RSA-2048 sign on a worker thread block the main thread (GIL)?
import threading, time, statistics
from cryptography.hazmat.primitives.asymmetric import rsa, padding, ed25519
from cryptography.hazmat.primitives import hashes
k = rsa.generate_private_key(public_exponent=65537, key_size=2048)
msg = b"x" * 300
# baseline single sign
ts = []
for _ in range(200):
    t = time.perf_counter(); k.sign(msg, padding.PKCS1v15(), hashes.SHA256()); ts.append(time.perf_counter() - t)
print("rsa sign p50 ms", round(statistics.median(ts)*1e3, 3))
stop = False
def worker():
    while not stop:
        k.sign(msg, padding.PKCS1v15(), hashes.SHA256())
# main thread: a pure-Python tick loop measuring how long each 0.1 ms of work takes
def ticks(n=3000):
    out = []
    for _ in range(n):
        t = time.perf_counter()
        s = 0
        for i in range(300): s += i
        out.append(time.perf_counter() - t)
    out.sort()
    return out[len(out)//2], out[int(len(out)*0.99)], out[-1]
print("main tick alone p50/p99/max us", [round(x*1e6,1) for x in ticks()])
th = threading.Thread(target=worker); th.start()
time.sleep(0.05)
print("main tick with RSA worker p50/p99/max us", [round(x*1e6,1) for x in ticks()])
stop = True; th.join()
