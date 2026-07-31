"""Composite momentum scan: filters + weighted score -> ranked picks with entry/stop/target."""
import logging

import pandas as pd

from . import data as md
from . import indicators as ta
from . import news as news_mod
from .universe import build_universe, sector_of

log = logging.getLogger(__name__)


def score_symbol(df: pd.DataFrame, params: dict, premarket: float | None = None,
                 news_score: float = 0.0) -> dict | None:
    """Pure scoring of one symbol's daily OHLCV frame. Returns None if filtered out."""
    if df is None or len(df) < 60:
        return None
    close = df["Close"]
    price = float(premarket if premarket else close.iloc[-1])
    prev_close = float(close.iloc[-1]) if premarket else float(close.iloc[-2])

    # --- hard filters ---------------------------------------------------
    if not (params["price_min"] <= price <= params["price_max"]):
        return None
    avg_dollar_vol = float((close * df["Volume"]).tail(20).mean())
    if avg_dollar_vol < params["min_avg_dollar_volume"]:
        return None
    rsi_val = float(ta.rsi(close).iloc[-1])
    if not (params["rsi_min"] <= rsi_val <= params["rsi_max"]):
        return None
    ema20 = float(ta.ema(close, 20).iloc[-1])
    sma50 = float(ta.sma(close, 50).iloc[-1])
    if params.get("require_trend", True) and not (price > ema20 > sma50):
        return None
    ret5 = ta.pct_return(close, 5)
    if params.get("require_positive_5d", True) and ret5 <= 0:
        return None
    gap = ta.gap_pct(price, prev_close)
    if gap > params["gap_max"]:   # too extended — chase risk
        return None
    rel_vol = ta.relative_volume(df["Volume"])

    # --- weighted score (each component normalized to ~[0,1]) -----------
    w = params["weights"]
    gap_score = max(0.0, min(1.0, (gap - params["gap_min"]) / max(params["gap_max"] - params["gap_min"], 0.1))) \
        if gap >= params["gap_min"] else 0.0
    vol_score = max(0.0, min(1.0, (rel_vol - 1.0) / 2.0))
    rsi_mid = (params["rsi_min"] + params["rsi_max"]) / 2
    rsi_score = max(0.0, 1.0 - abs(rsi_val - rsi_mid) / max(rsi_mid - params["rsi_min"], 1))
    trend_score = 1.0 if price > ema20 > sma50 else 0.0
    _, _, hist = ta.macd(close)
    macd_score = 1.0 if len(hist) >= 2 and hist.iloc[-1] > hist.iloc[-2] and hist.iloc[-1] > 0 else \
        (0.5 if hist.iloc[-1] > hist.iloc[-2] else 0.0)
    mom_score = max(0.0, min(1.0, ret5 / 10.0))
    news_component = max(-1.0, min(1.0, news_score))

    score = (w["gap"] * gap_score + w["volume"] * vol_score + w["rsi"] * rsi_score +
             w["trend"] * trend_score + w["macd"] * macd_score + w["momentum"] * mom_score +
             w["news"] * news_component)

    atr_val = float(ta.atr(df["High"], df["Low"], close).iloc[-1])
    stop_pct = min(max(params["stop_pct_min"], (atr_val / price) * 100 * 0.9), params["stop_pct_max"])
    entry = round(price, 2)
    return {
        "score": round(score, 4),
        "entry_price": entry,
        "stop_price": round(entry * (1 - stop_pct / 100), 2),
        "target_price": round(entry * (1 + params["target_pct"] / 100), 2),
        "breakdown": {
            "gap_pct": round(gap, 2), "rel_volume": round(rel_vol, 2), "rsi": round(rsi_val, 1),
            "ema20": round(ema20, 2), "sma50": round(sma50, 2), "ret_5d_pct": round(ret5, 2),
            "atr": round(atr_val, 2), "stop_pct": round(stop_pct, 2),
            "avg_dollar_vol_m": round(avg_dollar_vol / 1e6, 1), "news_score": round(news_component, 2),
            "scores": {"gap": round(gap_score, 2), "volume": round(vol_score, 2),
                       "rsi": round(rsi_score, 2), "trend": trend_score,
                       "macd": macd_score, "momentum": round(mom_score, 2)},
        },
    }


def run_scan(params: dict) -> list[dict]:
    """Full market scan. Returns ranked candidate dicts (unsized, not yet persisted)."""
    symbols = build_universe(params)
    log.info("scanning %d symbols", len(symbols))
    history = md.fetch_history(symbols)

    candidates = []
    for sym, df in history.items():
        try:
            pre = md.premarket_price(sym)
            result = score_symbol(df, params, premarket=pre)
            if result:
                result["symbol"] = sym
                result["sector"] = sector_of(sym)
                candidates.append(result)
        except Exception as exc:
            log.debug("scoring failed for %s: %s", sym, exc)
    candidates.sort(key=lambda c: c["score"], reverse=True)

    # Enrich the short list only (news + earnings calls are per-symbol requests).
    shortlist = candidates[: max(params["top_n"] * 4, 12)]
    finals = []
    for cand in shortlist:
        days = md.upcoming_earnings_days(cand["symbol"])
        if days is not None and 0 <= days <= params["earnings_blackout_days"]:
            cand["breakdown"]["excluded"] = f"earnings in {days}d"
            continue
        n_score, headlines = news_mod.sentiment_for(cand["symbol"])
        if n_score:
            # Re-score with the news component now known.
            cand["score"] = round(cand["score"] + params["weights"]["news"] * n_score, 4)
            cand["breakdown"]["news_score"] = round(n_score, 2)
        if headlines:
            cand["breakdown"]["headlines"] = headlines
        finals.append(cand)
    finals.sort(key=lambda c: c["score"], reverse=True)

    # Max one pick per sector per day to avoid concentrated risk.
    picked, sectors_used = [], set()
    for cand in finals:
        if params.get("one_per_sector", True) and cand["sector"] in sectors_used:
            continue
        picked.append(cand)
        sectors_used.add(cand["sector"])
        if len(picked) >= params["top_n"]:
            break
    return picked
