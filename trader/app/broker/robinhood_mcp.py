"""Robinhood Agentic Trading (official MCP server) adapter.

Connects to https://agent.robinhood.com/mcp/trading over streamable HTTP with
OAuth 2.0 (dynamic client registration). Tokens live in an owner-read-only JSON
file and refresh automatically; the user's Robinhood password is never seen.

The beta's exact tool names/schemas may evolve, so on connect we list the
server's tools and map them to the capabilities we need by name matching, and
adapt argument names to each tool's declared input schema. If a capability is
missing or auth fails, callers get BrokerUnavailable and the engine falls back
to suggest-only mode (picks still generated, no orders placed).
"""
import asyncio
import json
import os
import re
import threading
from pathlib import Path
from typing import Any

from .base import AccountState, BrokerAdapter, BrokerPosition, OrderResult, Quote
from .. import db
from ..config import config


class BrokerUnavailable(Exception):
    pass


AUTH_URL_SETTING = "rh_auth_url"       # pending OAuth authorization URL for the UI
AUTH_STATUS_SETTING = "rh_auth_status"  # disconnected | pending | connected | error:<msg>

# Capability -> regexes tried in order against tool names (case-insensitive).
TOOL_HINTS: dict[str, list[str]] = {
    "quote": [r"stock.*quote", r"equity.*quote", r"\bquote"],
    "account": [r"account", r"portfolio", r"buying_power"],
    "positions": [r"position", r"holding"],
    "place_order": [r"place.*(stock|equity).*order", r"place.*order", r"(create|submit).*order"],
    "order_status": [r"(get|order).*status", r"get.*order\b", r"orders"],
    "cancel_order": [r"cancel.*order"],
}

# Canonical arg name -> synonyms seen across trading APIs, matched against each
# tool's inputSchema properties so we speak whatever dialect the server declares.
ARG_SYNONYMS: dict[str, list[str]] = {
    "symbol": ["symbol", "ticker", "instrument", "stock_symbol"],
    "side": ["side", "action", "direction", "transaction_type"],
    "order_type": ["order_type", "type", "orderType", "trigger_type"],
    "qty": ["quantity", "qty", "shares", "amount_shares"],
    "limit_price": ["limit_price", "limitPrice", "price", "limit"],
    "stop_price": ["stop_price", "stopPrice", "stop", "trigger_price"],
    "time_in_force": ["time_in_force", "timeInForce", "tif", "duration"],
    "session": ["trading_session", "session", "market_hours", "extended_hours"],
    "order_id": ["order_id", "orderId", "id"],
}


class FileTokenStorage:
    """mcp.client.auth.TokenStorage backed by a chmod-600 JSON file."""

    def __init__(self, path: Path):
        self.path = path

    def _read(self) -> dict:
        try:
            return json.loads(self.path.read_text())
        except (FileNotFoundError, json.JSONDecodeError):
            return {}

    def _write(self, data: dict) -> None:
        self.path.write_text(json.dumps(data))
        os.chmod(self.path, 0o600)

    async def get_tokens(self):
        from mcp.shared.auth import OAuthToken
        raw = self._read().get("tokens")
        return OAuthToken.model_validate(raw) if raw else None

    async def set_tokens(self, tokens) -> None:
        data = self._read()
        data["tokens"] = tokens.model_dump(mode="json")
        self._write(data)

    async def get_client_info(self):
        from mcp.shared.auth import OAuthClientInformationFull
        raw = self._read().get("client_info")
        return OAuthClientInformationFull.model_validate(raw) if raw else None

    async def set_client_info(self, client_info) -> None:
        data = self._read()
        data["client_info"] = client_info.model_dump(mode="json")
        self._write(data)


class RobinhoodMCPBroker(BrokerAdapter):
    name = "robinhood-mcp"

    def __init__(self):
        self._loop = asyncio.new_event_loop()
        self._thread = threading.Thread(target=self._loop.run_forever, daemon=True,
                                        name="rh-mcp-loop")
        self._thread.start()
        self._session = None
        self._session_ctx = []
        self._tools: dict[str, Any] = {}       # tool name -> tool object
        self._capmap: dict[str, str] = {}      # capability -> tool name
        self._oauth_code: asyncio.Queue = None
        self._lock = threading.Lock()

    # ---- sync/async bridge ----------------------------------------------
    def _run(self, coro, timeout: float = 60):
        fut = asyncio.run_coroutine_threadsafe(coro, self._loop)
        return fut.result(timeout=timeout)

    # ---- OAuth plumbing --------------------------------------------------
    async def _redirect_handler(self, authorization_url: str) -> None:
        # Headless server: surface the URL in the UI/DB for the user to open.
        db.set_setting(AUTH_URL_SETTING, authorization_url)
        db.set_setting(AUTH_STATUS_SETTING, "pending")
        db.log_event("Robinhood OAuth: authorization required — open the link in Settings.")

    async def _callback_handler(self) -> tuple[str, str | None]:
        # Waits until the web app's /oauth/callback delivers the code.
        self._oauth_code = asyncio.Queue(maxsize=1)
        code, state = await asyncio.wait_for(self._oauth_code.get(), timeout=600)
        return code, state

    def deliver_oauth_code(self, code: str, state: str | None) -> bool:
        """Called from the FastAPI /oauth/callback route."""
        if self._oauth_code is None:
            return False
        asyncio.run_coroutine_threadsafe(self._oauth_code.put((code, state)), self._loop).result(10)
        return True

    # ---- connection ------------------------------------------------------
    async def _connect(self):
        if self._session is not None:
            return
        from mcp import ClientSession
        from mcp.client.auth import OAuthClientProvider
        from mcp.client.streamable_http import streamablehttp_client
        from mcp.shared.auth import OAuthClientMetadata

        redirect_uri = f"{config.BASE_URL.rstrip('/')}/oauth/callback"
        oauth = OAuthClientProvider(
            server_url=config.RH_MCP_URL,
            client_metadata=OAuthClientMetadata.model_validate({
                "client_name": "Personal Trading Assistant",
                "redirect_uris": [redirect_uri],
                "grant_types": ["authorization_code", "refresh_token"],
                "response_types": ["code"],
            }),
            storage=FileTokenStorage(config.token_path()),
            redirect_handler=self._redirect_handler,
            callback_handler=self._callback_handler,
        )
        http_ctx = streamablehttp_client(config.RH_MCP_URL, auth=oauth)
        read, write, _ = await http_ctx.__aenter__()
        session_ctx = ClientSession(read, write)
        session = await session_ctx.__aenter__()
        await session.initialize()
        tools = (await session.list_tools()).tools
        self._session_ctx = [http_ctx, session_ctx]
        self._session = session
        self._tools = {t.name: t for t in tools}
        self._capmap = self._map_capabilities(list(self._tools))
        db.set_setting(AUTH_STATUS_SETTING, "connected")
        db.set_setting(AUTH_URL_SETTING, "")
        db.log_event(f"Robinhood MCP connected; tools: {', '.join(sorted(self._tools))}")

    async def _disconnect(self):
        for ctx in reversed(self._session_ctx):
            try:
                await ctx.__aexit__(None, None, None)
            except Exception:
                pass
        self._session = None
        self._session_ctx = []

    @staticmethod
    def _map_capabilities(tool_names: list[str]) -> dict[str, str]:
        capmap = {}
        for cap, patterns in TOOL_HINTS.items():
            for pat in patterns:
                hits = [n for n in tool_names if re.search(pat, n, re.IGNORECASE)]
                if hits:
                    capmap[cap] = sorted(hits, key=len)[0]
                    break
        return capmap

    # ---- tool invocation -------------------------------------------------
    def _adapt_args(self, tool_name: str, canonical: dict) -> dict:
        """Rename canonical args to whatever the tool's inputSchema declares."""
        schema = getattr(self._tools.get(tool_name), "inputSchema", None) or {}
        props = set((schema.get("properties") or {}).keys())
        if not props:
            return {k: v for k, v in canonical.items() if v is not None}
        out = {}
        for key, value in canonical.items():
            if value is None:
                continue
            for candidate in ARG_SYNONYMS.get(key, [key]):
                if candidate in props:
                    out[candidate] = value
                    break
        return out

    async def _acall(self, capability: str, canonical_args: dict) -> Any:
        await self._connect()
        tool = self._capmap.get(capability)
        if not tool:
            raise BrokerUnavailable(
                f"Robinhood MCP has no tool for '{capability}' "
                f"(available: {', '.join(sorted(self._tools)) or 'none'})")
        args = self._adapt_args(tool, canonical_args)
        result = await self._session.call_tool(tool, args)
        return self._parse_result(result)

    def _call(self, capability: str, canonical_args: dict | None = None) -> Any:
        with self._lock:
            try:
                return self._run(self._acall(capability, canonical_args or {}))
            except BrokerUnavailable:
                raise
            except Exception as exc:
                # Drop the session so the next call reconnects/re-auths cleanly.
                try:
                    self._run(self._disconnect(), timeout=15)
                except Exception:
                    pass
                db.set_setting(AUTH_STATUS_SETTING, f"error:{exc}")
                raise BrokerUnavailable(str(exc)) from exc

    @staticmethod
    def _parse_result(result) -> Any:
        if getattr(result, "structuredContent", None):
            return result.structuredContent
        texts = [c.text for c in result.content if getattr(c, "text", None)]
        joined = "\n".join(texts)
        try:
            return json.loads(joined)
        except (json.JSONDecodeError, ValueError):
            return {"text": joined}

    # ---- helpers to dig values out of loosely-known payloads -------------
    @staticmethod
    def _find_number(data: Any, *keys: str) -> float | None:
        if isinstance(data, dict):
            for k, v in data.items():
                if k.lower().replace("-", "_") in keys:
                    try:
                        return float(v)
                    except (TypeError, ValueError):
                        pass
            for v in data.values():
                found = RobinhoodMCPBroker._find_number(v, *keys)
                if found is not None:
                    return found
        elif isinstance(data, list):
            for item in data:
                found = RobinhoodMCPBroker._find_number(item, *keys)
                if found is not None:
                    return found
        return None

    @staticmethod
    def _find_str(data: Any, *keys: str) -> str | None:
        if isinstance(data, dict):
            for k, v in data.items():
                if k.lower().replace("-", "_") in keys and isinstance(v, str):
                    return v
            for v in data.values():
                found = RobinhoodMCPBroker._find_str(v, *keys)
                if found:
                    return found
        elif isinstance(data, list):
            for item in data:
                found = RobinhoodMCPBroker._find_str(item, *keys)
                if found:
                    return found
        return None

    # ---- BrokerAdapter ---------------------------------------------------
    def is_connected(self) -> bool:
        return db.get_setting(AUTH_STATUS_SETTING) == "connected"

    def connect(self) -> None:
        """Kick off connection (and the OAuth dance if needed) in the background."""
        def _bg():
            try:
                self._call("account")
            except BrokerUnavailable:
                pass
        threading.Thread(target=_bg, daemon=True, name="rh-connect").start()

    def get_account(self) -> AccountState:
        data = self._call("account")
        equity = self._find_number(data, "equity", "portfolio_value", "total_value", "market_value")
        cash = self._find_number(data, "cash", "cash_balance", "available_cash") or 0.0
        bp = self._find_number(data, "buying_power", "available_buying_power") or cash
        return AccountState(equity=equity if equity is not None else cash, cash=cash, buying_power=bp)

    def get_positions(self) -> list[BrokerPosition]:
        data = self._call("positions")
        items = data if isinstance(data, list) else \
            next((v for v in (data or {}).values() if isinstance(v, list)), [])
        out = []
        for item in items:
            sym = self._find_str(item, "symbol", "ticker")
            qty = self._find_number(item, "quantity", "qty", "shares")
            avg = self._find_number(item, "average_buy_price", "avg_price", "average_price", "cost_basis")
            if sym and qty:
                out.append(BrokerPosition(symbol=sym.upper(), qty=qty, avg_price=avg or 0.0))
        return out

    def get_quote(self, symbol: str) -> Quote:
        data = self._call("quote", {"symbol": symbol})
        price = self._find_number(data, "last_trade_price", "price", "last_price", "mark_price", "ask_price")
        prev = self._find_number(data, "previous_close", "prev_close", "adjusted_previous_close")
        if price is None:
            raise BrokerUnavailable(f"no price in quote payload for {symbol}")
        return Quote(symbol=symbol.upper(), price=price, prev_close=prev)

    def _place(self, symbol: str, side: str, order_type: str, qty: int,
               limit_price: float | None = None, stop_price: float | None = None) -> OrderResult:
        data = self._call("place_order", {
            "symbol": symbol, "side": side, "order_type": order_type, "qty": qty,
            "limit_price": limit_price, "stop_price": stop_price,
            "time_in_force": "gtc", "session": "regular_hours",
        })
        oid = self._find_str(data, "order_id", "id") or ""
        status = (self._find_str(data, "status", "state") or "submitted").lower()
        filled = self._find_number(data, "average_price", "filled_price", "executed_price")
        db.log_event(f"Robinhood order {side} {qty} {symbol} ({order_type}) -> {status} [{oid}]")
        return OrderResult(order_id=oid, symbol=symbol.upper(), side=side, order_type=order_type,
                           qty=qty, status=status, filled_price=filled,
                           raw=data if isinstance(data, dict) else {"data": data})

    def place_limit_buy(self, symbol, qty, limit_price):
        return self._place(symbol, "buy", "limit", qty, limit_price=limit_price)

    def place_limit_sell(self, symbol, qty, limit_price):
        return self._place(symbol, "sell", "limit", qty, limit_price=limit_price)

    def place_stop_sell(self, symbol, qty, stop_price):
        return self._place(symbol, "sell", "stop", qty, stop_price=stop_price)

    def place_market_sell(self, symbol, qty):
        return self._place(symbol, "sell", "market", qty)

    def get_order_status(self, order_id: str) -> OrderResult:
        data = self._call("order_status", {"order_id": order_id})
        status = (self._find_str(data, "status", "state") or "unknown").lower()
        filled = self._find_number(data, "average_price", "filled_price", "executed_price")
        sym = self._find_str(data, "symbol", "ticker") or "?"
        side = self._find_str(data, "side", "action") or "?"
        qty = int(self._find_number(data, "quantity", "qty", "shares") or 0)
        otype = self._find_str(data, "order_type", "type") or "?"
        return OrderResult(order_id=order_id, symbol=sym, side=side, order_type=otype,
                           qty=qty, status=status, filled_price=filled,
                           raw=data if isinstance(data, dict) else {"data": data})

    def cancel_order(self, order_id: str) -> bool:
        try:
            self._call("cancel_order", {"order_id": order_id})
            return True
        except BrokerUnavailable:
            return False
