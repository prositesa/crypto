import sys, os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rest, time
from datetime import datetime, timezone
t_before = time.time()*1000
st,h,j = rest.get('d','time','/dapi/v1/time', show=True)
t_after = time.time()*1000
print('dapi serverTime', j, 'local mid', (t_before+t_after)/2, 'offset ms', j['serverTime']-(t_before+t_after)/2)
rest.get('f','time','/fapi/v1/time')
rest.get('d','ping','/dapi/v1/ping')
rest.get('f','ping','/fapi/v1/ping')
