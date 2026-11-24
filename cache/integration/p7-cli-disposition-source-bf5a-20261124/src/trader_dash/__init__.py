"""Linux portal satellite: L12 device custody; the HTTP service is not composed yet.

Owner documents: .cache/linux-design/PLAN.md L12 and .cache/brain-design/PLAN.md B11.
The native custody factory requires actual portal uid1002 and separate device
state under /data/portal. Pair-socket/operator authentication, HTTPS/request/Core
adapters and full Phase17 frontend remain unimplemented. No SafeBox or trading
authority is imported here.
"""
