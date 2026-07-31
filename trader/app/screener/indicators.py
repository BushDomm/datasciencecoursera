"""Technical indicators as pure pandas functions (no network), unit-tested."""
import numpy as np
import pandas as pd


def sma(series: pd.Series, window: int) -> pd.Series:
    return series.rolling(window).mean()


def ema(series: pd.Series, span: int) -> pd.Series:
    return series.ewm(span=span, adjust=False).mean()


def rsi(close: pd.Series, period: int = 14) -> pd.Series:
    delta = close.diff()
    gain = delta.clip(lower=0).ewm(alpha=1 / period, adjust=False).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1 / period, adjust=False).mean()
    rs = gain / loss.replace(0, np.nan)
    out = 100 - 100 / (1 + rs)
    return out.fillna(100.0)  # all-gains series -> RSI 100


def macd(close: pd.Series, fast: int = 12, slow: int = 26, signal: int = 9):
    macd_line = ema(close, fast) - ema(close, slow)
    signal_line = ema(macd_line, signal)
    histogram = macd_line - signal_line
    return macd_line, signal_line, histogram


def atr(high: pd.Series, low: pd.Series, close: pd.Series, period: int = 14) -> pd.Series:
    prev_close = close.shift(1)
    tr = pd.concat([high - low, (high - prev_close).abs(), (low - prev_close).abs()], axis=1).max(axis=1)
    return tr.ewm(alpha=1 / period, adjust=False).mean()


def relative_volume(volume: pd.Series, window: int = 20) -> float:
    """Latest day's volume vs the average of the prior `window` days."""
    if len(volume) < window + 1:
        return 1.0
    avg = volume.iloc[-(window + 1):-1].mean()
    if not avg or np.isnan(avg):
        return 1.0
    return float(volume.iloc[-1] / avg)


def gap_pct(open_price: float, prev_close: float) -> float:
    if not prev_close:
        return 0.0
    return (open_price - prev_close) / prev_close * 100.0


def pct_return(close: pd.Series, days: int) -> float:
    if len(close) < days + 1:
        return 0.0
    base = close.iloc[-(days + 1)]
    if not base:
        return 0.0
    return float((close.iloc[-1] - base) / base * 100.0)
