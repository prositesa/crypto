import sys,json
sys.stdout.reconfigure(encoding="utf-8")
m=sys.monitoring
before=tuple(m.get_tool(i) for i in range(6))
t=next(i for i,v in enumerate(before) if v is None)
def target():return None
def callback(*args):return None
m.use_tool_id(t,"owned-host-api-prestate")
try:
 m.set_local_events(t,target.__code__,m.events.PY_START)
 previous=m.register_callback(t,m.events.PY_START,callback)
 assert previous is None
 pre={"global":m.get_events(t),"local":m.get_local_events(t,target.__code__)}
 m.free_tool_id(t)
 freed={"tool_absent":m.get_tool(t) is None,"global":m.get_events(t),"local":m.get_local_events(t,target.__code__)}
 m.use_tool_id(t,"owned-host-api-reclaim")
 reclaimed={"global":m.get_events(t),"local":m.get_local_events(t,target.__code__)}
 restored_callback=m.register_callback(t,m.events.PY_START,None)
 callback_preserved=restored_callback is callback
finally:
 if m.get_tool(t) is None:m.use_tool_id(t,"owned-host-api-cleanup")
 m.set_local_events(t,target.__code__,0)
 m.set_events(t,0)
 m.register_callback(t,m.events.PY_START,None)
 m.free_tool_id(t)
assert tuple(m.get_tool(i) for i in range(6))==before
assert m.get_local_events(t,target.__code__)==0 and m.get_events(t)==0
print(json.dumps({"grade":"HOST_STDLIB_API_METADATA_ONLY","python":sys.version.split()[0],"pre":pre,"freed":freed,"reclaimed":reclaimed,"callback_preserved_on_free":callback_preserved,"tools_restored":True,"no_project_imports":True,"no_native_authority":True}))
