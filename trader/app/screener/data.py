"""Market data via yfinance (free, delayed-OK for a pre-market daily scan)."""
import logging

import pandas as pd

from ..broker.base import Quote

log = logging.getLogger(__name__)


def fetch_history(symbols: list[str], period: str = "6mo") -> dict[str, pd.DataFrame]:
    """Daily OHLCV per symbol. Symbols that fail to download are skipped."""
    import yfinance as yf
    out: dict[str, pd.DataFrame] = {}
    data = yf.download(symbols, period=period, interval="1d", group_by="ticker",
                       auto_adjust=True, threads=True, progress=False)
    if data is None or data.empty:
        return out
    if len(symbols) == 1:
        frame = data.dropna(how="all")
        if not frame.empty:
            out[symbols[0]] = frame
        return out
    for sym in symbols:
        try:
            frame = data[sym].dropna(how="all")
            if len(frame) >= 60:
                out[sym] = frame
        except KeyError:
            continue
    return out


def latest_quote(symbol: str) -> Quote:
    """Best-effort near-real-time quote (pre/post market aware when available)."""
    import yfinance as yf
    t = yf.Ticker(symbol)
    info = t.fast_info
    price = None
    for attr in ("last_price", "lastPrice"):
        price = getattr(info, attr, None) or price
    prev = getattr(info, "previous_close", None) or getattr(info, "previousClose", None)
    if price is None:
        hist = t.history(period="2d", interval="1d")
        if hist.empty:
            raise RuntimeError(f"no quote for {symbol}")
        price = float(hist["Close"].iloc[-1])
        prev = float(hist["Close"].iloc[-2]) if len(hist) > 1 else None
    return Quote(symbol=symbol.upper(), price=float(price),
                 prev_close=float(prev) if prev else None)


def premarket_price(symbol: str) -> float | None:
    """Pre-market trade price if the market hasn't opened; None if unavailable."""
    import yfinance as yf
    try:
        t = yf.Ticker(symbol)
        pre = getattr(t.fast_info, "pre_market_price", None)
        return float(pre) if pre else None
    except Exception:
        return None


def upcoming_earnings_days(symbol: str) -> int | None:
    """Days until the next earnings date, or None if unknown."""
    import yfinance as yf
    try:
        cal = yf.Ticker(symbol).calendar
        dates = cal.get("Earnings Date") if isinstance(cal, dict) else None
        if dates:
            next_date = min(dates)
            return (pd.Timestamp(next_date) - pd.Timestamp.now().normalize()).days
    except Exception as exc:
        log.debug("earnings lookup failed for %s: %s", symbol, exc)
    return None
