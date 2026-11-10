import sys,json
m=sys.monitoring;before=tuple(m.get_tool(i) for i in range(6));t=next(i for i,v in enumerate(before) if v is None)
def target():return None
m.use_tool_id(t,"global-prestate-owner")
try:
 m.set_events(t,m.events.PY_START)
 pre=m.get_events(t)
 m.free_tool_id(t);freed=m.get_events(t)
 m.use_tool_id(t,"global-prestate-reclaim");reclaimed=m.get_events(t)
finally:
 if m.get_tool(t) is None:m.use_tool_id(t,"global-prestate-cleanup")
 m.set_events(t,0);m.free_tool_id(t)
assert tuple(m.get_tool(i) for i in range(6))==before
print(json.dumps({"scope":"HOST_STDLIB_API_METADATA_ONLY","python":sys.version.split()[0],"pre_global":pre,"free_global":freed,"reclaim_global":reclaimed,"all_tools_restored":True,"no_project_imports":True}))
