"""Simulated broker: orders fill against real quotes, cash/positions tracked in memory + DB settings.

Used while DRY_RUN=true so the whole pipeline (scan -> approve -> buy -> stop/limit exits)
can be exercised with zero real-money risk.
"""
import itertools
import json
import time

from .base import AccountState, BrokerAdapter, BrokerPosition, OrderResult, Quote
from .. import db

STATE_KEY = "dry_run_state"
STARTING_CASH = 4000.0


class DryRunBroker(BrokerAdapter):
    name = "dry-run"

    def __init__(self, quote_fn=None):
        # quote_fn allows tests to inject deterministic prices.
        self._quote_fn = quote_fn
        self._seq = itertools.count(int(time.time()))

    # ---- state ----------------------------------------------------------
    def _load(self) -> dict:
        raw = db.get_setting(STATE_KEY)
        if raw:
            return json.loads(raw)
        return {"cash": STARTING_CASH, "positions": {}, "orders": {}}

    def _save(self, state: dict) -> None:
        db.set_setting(STATE_KEY, json.dumps(state))

    def reset(self) -> None:
        self._save({"cash": STARTING_CASH, "positions": {}, "orders": {}})

    # ---- adapter --------------------------------------------------------
    def is_connected(self) -> bool:
        return True

    def get_quote(self, symbol: str) -> Quote:
        if self._quote_fn:
            return self._quote_fn(symbol)
        from ..screener.data import latest_quote
        return latest_quote(symbol)

    def get_account(self) -> AccountState:
        s = self._load()
        equity = s["cash"]
        for sym, pos in s["positions"].items():
            try:
                equity += pos["qty"] * self.get_quote(sym).price
            except Exception:
                equity += pos["qty"] * pos["avg_price"]
        return AccountState(equity=equity, cash=s["cash"], buying_power=s["cash"])

    def get_positions(self) -> list[BrokerPosition]:
        s = self._load()
        return [BrokerPosition(symbol=sym, qty=p["qty"], avg_price=p["avg_price"])
                for sym, p in s["positions"].items() if p["qty"] > 0]

    # ---- orders ---------------------------------------------------------
    def _new_order(self, state, symbol, side, order_type, qty, limit_price=None, stop_price=None) -> dict:
        oid = f"dry-{next(self._seq)}"
        order = {"order_id": oid, "symbol": symbol, "side": side, "order_type": order_type,
                 "qty": qty, "limit_price": limit_price, "stop_price": stop_price,
                 "status": "submitted", "filled_price": None}
        state["orders"][oid] = order
        return order

    def _fill_buy(self, state, order, price):
        cost = price * order["qty"]
        if cost > state["cash"] + 1e-6:
            order["status"] = "rejected"
            return
        state["cash"] -= cost
        pos = state["positions"].setdefault(order["symbol"], {"qty": 0, "avg_price": 0.0})
        total = pos["avg_price"] * pos["qty"] + cost
        pos["qty"] += order["qty"]
        pos["avg_price"] = total / pos["qty"]
        order["status"] = "filled"
        order["filled_price"] = price

    def _fill_sell(self, state, order, price):
        pos = state["positions"].get(order["symbol"])
        if not pos or pos["qty"] < order["qty"]:
            order["status"] = "rejected"
            return
        pos["qty"] -= order["qty"]
        state["cash"] += price * order["qty"]
        if pos["qty"] == 0:
            del state["positions"][order["symbol"]]
        order["status"] = "filled"
        order["filled_price"] = price

    def place_limit_buy(self, symbol: str, qty: int, limit_price: float) -> OrderResult:
        state = self._load()
        order = self._new_order(state, symbol, "buy", "limit", qty, limit_price=limit_price)
        price = self.get_quote(symbol).price
        if price <= limit_price:
            self._fill_buy(state, order, price)
        self._save(state)
        return self._result(order)

    def place_limit_sell(self, symbol: str, qty: int, limit_price: float) -> OrderResult:
        state = self._load()
        order = self._new_order(state, symbol, "sell", "limit", qty, limit_price=limit_price)
        self._save(state)
        return self._result(order)

    def place_stop_sell(self, symbol: str, qty: int, stop_price: float) -> OrderResult:
        state = self._load()
        order = self._new_order(state, symbol, "sell", "stop", qty, stop_price=stop_price)
        self._save(state)
        return self._result(order)

    def place_market_sell(self, symbol: str, qty: int) -> OrderResult:
        state = self._load()
        order = self._new_order(state, symbol, "sell", "market", qty)
        self._fill_sell(state, order, self.get_quote(symbol).price)
        self._save(state)
        return self._result(order)

    def get_order_status(self, order_id: str) -> OrderResult:
        state = self._load()
        order = state["orders"].get(order_id)
        if not order:
            return OrderResult(order_id=order_id, symbol="?", side="?", order_type="?",
                               qty=0, status="unknown")
        # Resting sell orders trigger when the live price crosses their level.
        if order["status"] == "submitted" and order["side"] == "sell":
            price = self.get_quote(order["symbol"]).price
            if order["order_type"] == "limit" and price >= order["limit_price"]:
                self._fill_sell(state, order, order["limit_price"])
            elif order["order_type"] == "stop" and price <= order["stop_price"]:
                self._fill_sell(state, order, price)
            self._save(state)
        elif order["status"] == "submitted" and order["side"] == "buy":
            price = self.get_quote(order["symbol"]).price
            if order["order_type"] == "limit" and price <= order["limit_price"]:
                self._fill_buy(state, order, price)
                self._save(state)
        return self._result(order)

    def cancel_order(self, order_id: str) -> bool:
        state = self._load()
        order = state["orders"].get(order_id)
        if order and order["status"] == "submitted":
            order["status"] = "cancelled"
            self._save(state)
            return True
        return False

    @staticmethod
    def _result(order: dict) -> OrderResult:
        return OrderResult(order_id=order["order_id"], symbol=order["symbol"], side=order["side"],
                           order_type=order["order_type"], qty=order["qty"],
                           status=order["status"], filled_price=order["filled_price"], raw=order)
