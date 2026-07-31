"""Default v1 strategy: short-term momentum, 1-3 day holds, +3% target / ~-2% stop.

Every value is editable in the strategy editor; changes apply from the next scan.
"""

DEFAULT_STRATEGY_NAME = "Momentum swing v1 (1-3 day)"

DEFAULT_PARAMS = {
    # Universe filters
    "price_min": 10.0,
    "price_max": 200.0,
    "min_avg_dollar_volume": 20_000_000,
    "universe_extra": [],
    "universe_exclude": [],

    # Entry filters
    "rsi_min": 55.0,
    "rsi_max": 75.0,
    "gap_min": 1.0,           # % gap considered constructive
    "gap_max": 6.0,           # above this = too extended, skip
    "require_trend": True,     # price > EMA20 > SMA50
    "require_positive_5d": True,
    "earnings_blackout_days": 5,
    "one_per_sector": True,

    # Composite score weights (sum ~1.0)
    "weights": {
        "gap": 0.15,
        "volume": 0.20,
        "rsi": 0.10,
        "trend": 0.20,
        "macd": 0.10,
        "momentum": 0.15,
        "news": 0.10,
    },

    # Selection & sizing
    "top_n": 4,
    "max_open_positions": 4,
    "position_dollars": 1000.0,
    "max_risk_per_trade": 50.0,   # ~1.25% of $4,000

    # Exits
    "target_pct": 3.0,
    "stop_pct_min": 1.5,          # ATR-adjusted between these bounds
    "stop_pct_max": 2.5,
    "max_hold_days": 3,

    # Account guards
    "daily_loss_halt_pct": 3.0,   # no new buys if account down this much today
    "pdt_guard": True,            # block a 4th same-day round trip in 5 business days
}


def validate_params(params: dict) -> list[str]:
    """Returns a list of human-readable problems; empty list = valid."""
    errors = []
    for key in DEFAULT_PARAMS:
        if key not in params:
            errors.append(f"missing parameter: {key}")
    if errors:
        return errors
    if params["price_min"] <= 0 or params["price_max"] <= params["price_min"]:
        errors.append("price range invalid (need 0 < min < max)")
    if not (0 < params["rsi_min"] < params["rsi_max"] <= 100):
        errors.append("RSI range invalid (need 0 < min < max <= 100)")
    if params["gap_max"] <= params["gap_min"]:
        errors.append("gap range invalid (need max > min)")
    if params["top_n"] < 1 or params["top_n"] > 10:
        errors.append("top_n must be between 1 and 10")
    if params["position_dollars"] < 100:
        errors.append("position_dollars must be at least $100")
    if params["target_pct"] <= 0:
        errors.append("target_pct must be positive")
    if not (0 < params["stop_pct_min"] <= params["stop_pct_max"]):
        errors.append("stop range invalid (need 0 < min <= max)")
    if params["max_hold_days"] < 1:
        errors.append("max_hold_days must be at least 1")
    missing_weights = set(DEFAULT_PARAMS["weights"]) - set(params.get("weights", {}))
    if missing_weights:
        errors.append(f"missing weights: {', '.join(sorted(missing_weights))}")
    return errors
