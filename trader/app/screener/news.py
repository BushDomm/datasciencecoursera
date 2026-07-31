"""News sentiment via Finnhub free tier (optional — scan works without a key).

Scores recent company headlines with a small keyword lexicon; returns a value in
[-1, 1] used as a bonus/penalty in the composite score, never a hard filter.
"""
import logging
import time

import httpx

from ..config import config

log = logging.getLogger(__name__)

POSITIVE = {
    "beats", "beat", "surges", "surge", "soars", "soar", "jumps", "jump", "rallies", "rally",
    "upgrade", "upgraded", "outperform", "record", "strong", "growth", "profit", "wins", "win",
    "approval", "approved", "raises", "raise", "boosts", "boost", "breakout", "bullish",
    "expands", "partnership", "contract", "buyback", "dividend",
}
NEGATIVE = {
    "misses", "miss", "plunges", "plunge", "sinks", "sink", "falls", "fall", "drops", "drop",
    "downgrade", "downgraded", "underperform", "weak", "loss", "losses", "lawsuit", "probe",
    "investigation", "recall", "cuts", "cut", "warns", "warning", "bankruptcy", "layoffs",
    "fraud", "halt", "delisting", "bearish", "guidance cut",
}


def headline_score(headline: str) -> int:
    words = set(headline.lower().replace(",", " ").replace(":", " ").split())
    return sum(1 for w in words if w in POSITIVE) - sum(1 for w in words if w in NEGATIVE)


def sentiment_for(symbol: str, lookback_days: int = 3) -> tuple[float, list[str]]:
    """Returns (score in [-1,1], sample headlines). (0, []) when no key/data."""
    if not config.FINNHUB_API_KEY:
        return 0.0, []
    end = time.strftime("%Y-%m-%d")
    start = time.strftime("%Y-%m-%d", time.localtime(time.time() - lookback_days * 86400))
    try:
        resp = httpx.get(
            "https://finnhub.io/api/v1/company-news",
            params={"symbol": symbol, "from": start, "to": end, "token": config.FINNHUB_API_KEY},
            timeout=10,
        )
        resp.raise_for_status()
        articles = resp.json()[:25]
    except Exception as exc:
        log.debug("news fetch failed for %s: %s", symbol, exc)
        return 0.0, []
    if not articles:
        return 0.0, []
    raw = sum(headline_score(a.get("headline", "")) for a in articles)
    score = max(-1.0, min(1.0, raw / 5.0))
    headlines = [a.get("headline", "") for a in articles[:3]]
    return score, headlines
