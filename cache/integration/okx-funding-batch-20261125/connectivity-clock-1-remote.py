import json,time
print(json.dumps({"clock_only":True,"remote_utc_epoch_ms":time.time_ns()//1000000,"remote_monotonic_ns":time.monotonic_ns()}),flush=True)
