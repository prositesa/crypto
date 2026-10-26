"""Independent E6 synthetic exchange truth; no reducer, risk or database imports.

Executions are explicit fake state; RV switches are fixture assumptions, never
verified vendor behaviour. Request logs are independent wire oracles, no runtime
outcome/permission. Every monetary operation uses exact Fraction arithmetic.
"""

import copy
import hashlib
import hmac
from collections import deque
from dataclasses import dataclass
from fractions import Fraction

from tests.contract.venue.faults import Fault, FaultKind, FaultSchedule, WireFault
from tests.contract.venue.wire_facts import (
    CID, CONDITIONAL, OPEN_STATUSES, Clock, ModelRefusal, RequestLog, Switches,
    SymbolRules, WireReply, WireRequest, encoded, json_bytes, number, text,
)


@dataclass(slots=True)
class Order:
    identity: int
    segment: str
    symbol: str
    client_id: str
    side: str
    kind: str
    tif: str
    quantity: Fraction
    price: Fraction
    reduce_only: bool
    created_ms: int
    updated_ms: int
    status: str = "NEW"
    executed: Fraction = Fraction(0)
    quote: Fraction = Fraction(0)
    modify_id: int | None = None
    queue_revision: int = 0
    algo_id: int | None = None

    def body(self, *, place: bool = False) -> dict[str,object]:
        result: dict[str,object] = {"orderId":self.identity,"symbol":self.symbol,
            "clientOrderId":self.client_id,"side":self.side,"type":self.kind,
            "origType":self.kind,"timeInForce":self.tif,"origQty":text(self.quantity,8),
            "executedQty":text(self.executed,8),"price":text(self.price,8),
            "status":self.status,"reduceOnly":self.reduce_only,"positionSide":"BOTH",
            "updateTime":self.updated_ms,"time":self.created_ms}
        if not place:
            result.update({"avgPrice":text(self.quote/self.executed,8) if self.executed else "0.00000000",
                "cumQuote":text(self.quote,8)})
        if self.modify_id is not None: result["modifyId"]=self.modify_id
        return result


@dataclass(slots=True)
class Algo:
    identity: int
    segment: str
    symbol: str
    client_id: str
    side: str
    kind: str
    tif: str
    quantity: Fraction
    price: Fraction
    trigger: Fraction
    working: str
    reduce_only: bool
    close_position: bool
    price_protect: bool
    callback_rate: Fraction
    activation: Fraction
    extreme: Fraction
    created_ms: int
    updated_ms: int
    status: str = "NEW"
    child_id: int | None = None
    trigger_ms: int = 0

    def body(self) -> dict[str,object]:
        return {"algoId":self.identity,"clientAlgoId":self.client_id,"algoType":"CONDITIONAL",
            "symbol":self.symbol,"side":self.side,"orderType":self.kind,"timeInForce":self.tif,
            "quantity":text(self.quantity,8),"price":text(self.price,8),"triggerPrice":text(self.trigger,8),
            "workingType":self.working,"reduceOnly":self.reduce_only,"closePosition":self.close_position,
            "priceProtect":self.price_protect,"algoStatus":self.status,
            "actualOrderId":"" if self.child_id is None else self.child_id,
            "actualPrice":"0","actualQty":"0","createTime":self.created_ms,
            "updateTime":self.updated_ms,"triggerTime":self.trigger_ms}


class FakeBinance:
    def __init__(self, clock: Clock, *, switches: Switches, rules: tuple[SymbolRules,...],
                 wallet: str, signature_key: bytes, api_key: str, require_signatures: bool,
                 initial_leverage: int, bracket_notional: str,
                 ip_limit: int, order_limit_10s: int, order_limit_1m: int) -> None:
        if type(switches) is not Switches or not rules or any(type(row) is not SymbolRules for row in rules):
            raise ValueError("explicit native synthetic world facts required")
        switches.__post_init__()
        if type(signature_key) is not bytes or not signature_key or type(api_key) is not str or not api_key or type(require_signatures) is not bool:
            raise ValueError("explicit synthetic auth fixture required")
        for count in (initial_leverage,ip_limit,order_limit_10s,order_limit_1m):
            if type(count) is not int or count<=0:raise ValueError("native fixture bounds required")
        self.clock,self.switches=clock,switches
        self.rules={(row.segment,row.symbol):row for row in rules}
        if len(self.rules)!=len(rules):raise ValueError("duplicate captured symbol")
        self.wallet=number(wallet);self.bracket_notional=number(bracket_notional)
        self._signature_key,self._api_key=signature_key,api_key
        self.require_signatures=require_signatures
        self.initial_leverage=initial_leverage
        self.ip_limit,self.order_limit_10s,self.order_limit_1m=ip_limit,order_limit_10s,order_limit_1m
        self.orders: dict[int,Order]={};self.algos: dict[int,Algo]={}
        self.positions: dict[tuple[str,str],Fraction]={}
        self.leverages: dict[tuple[str,str],int]={}
        self.margin: dict[tuple[str,str],str]={}
        self.mark: dict[tuple[str,str],Fraction]={};self.contract: dict[tuple[str,str],Fraction]={}
        self.log: list[RequestLog]=[]
        self.faults=FaultSchedule()
        self.events: dict[str,list[dict[str,object]]]={"fapi":[],"dapi":[]}
        self.history: dict[int,list[dict[str,object]]]={}
        self.fills: list[dict[str,object]]=[]
        self._requests: deque[tuple[int,int,int]]=deque()
        self._order_id=self._algo_id=self._trade_id=self._listen_id=0
        self.listenkeys: dict[str,tuple[str,int]]={}
        self.server_offset_ms=0
        self.permissions=True
        self._ban_until_ns=0
        self._last_mono=-1

    def __repr__(self) -> str:
        return f"FakeBinance(symbols={len(self.rules)},orders={len(self.orders)},algos={len(self.algos)})"

    def _time(self) -> tuple[int,int]:
        utc,mono=self.clock.now_utc_ns(),self.clock.monotonic_ns()
        if type(utc) is not int or utc<0 or type(mono) is not int or mono<self._last_mono:
            raise ValueError("native nonregressing synthetic clock required")
        self._last_mono=mono
        return utc//1_000_000+self.server_offset_ms,mono

    def set_prices(self,segment: str,symbol: str,*,mark: str,contract: str) -> None:
        self._rule(segment,symbol)
        self.mark[segment,symbol],self.contract[segment,symbol]=number(mark),number(contract)

    def seed_position(self,segment: str,symbol: str,quantity: str) -> None:
        self._rule(segment,symbol)
        self.positions[segment,symbol]=number(quantity)

    def _rule(self,segment: str,symbol: str) -> SymbolRules:
        if (segment,symbol) not in self.rules:raise ModelRefusal(-1121,"Invalid symbol")
        return self.rules[segment,symbol]

    def _params(self,request: WireRequest) -> dict[str,str]:
        request.__post_init__()
        return dict(request.params)

    @staticmethod
    def _required(params: dict[str,str],name: str) -> str:
        if not params.get(name):raise ModelRefusal(-1102,"Mandatory parameter missing")
        return params[name]

    @staticmethod
    def _flag(params: dict[str,str],name: str) -> bool:
        value=params.get(name,"false")
        if value not in {"true","false"}:raise ModelRefusal(-1100,"Illegal boolean text")
        return value=="true"

    @staticmethod
    def _number(params: dict[str,str],name: str,*,optional: bool = False) -> Fraction:
        if name not in params and optional:return Fraction(0)
        try:value=number(FakeBinance._required(params,name))
        except ValueError:raise ModelRefusal(-1111,"Precision or number format invalid") from None
        if value<0:raise ModelRefusal(-4003,"Quantity or price less than zero")
        return value

    @staticmethod
    def _cid(value: str) -> str:
        if not value:raise ModelRefusal(-1118,"Empty new client order id")
        if len(value)>36:raise ModelRefusal(-4015,"Client order id length should not be more than 36 chars")
        if CID.fullmatch(value) is None:raise ModelRefusal(-1100,"Illegal client id")
        return value

    def _auth(self,request: WireRequest,params: dict[str,str]) -> None:
        if not self.require_signatures:return
        if request.header("X-MBX-APIKEY")!=self._api_key:raise ModelRefusal(-2015,"Invalid API-key or permissions")
        if not self.permissions:raise ModelRefusal(-2015,"Permissions changed")
        if request.path.endswith("/listenKey"):return
        timestamp=self._required(params,"timestamp")
        if not timestamp.isascii() or not timestamp.isdigit():raise ModelRefusal(-1021,"Invalid timestamp")
        window=params.get("recvWindow","5000")
        if not window.isascii() or not window.isdigit():raise ModelRefusal(-1021,"Invalid recvWindow")
        now,_=self._time()
        if int(timestamp)>now+1000 or now-int(timestamp)>int(window):raise ModelRefusal(-1021,"Timestamp outside recvWindow")
        payload=encoded(tuple((k,v) for k,v in request.params if k!="signature")).encode("utf-8")
        expected=hmac.new(self._signature_key,payload,hashlib.sha256).hexdigest()
        if not hmac.compare_digest(params.get("signature",""),expected):raise ModelRefusal(-1022,"Invalid signature")
