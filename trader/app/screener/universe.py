"""Scan universe: ~200 liquid, well-known US equities across sectors.

A curated static list keeps the daily scan fast and avoids junky illiquid names.
The strategy editor lets the user add/remove symbols (params key: universe_extra /
universe_exclude). Liquidity and price filters are applied at scan time on top.
"""

SECTOR_MAP: dict[str, list[str]] = {
    "megacap-tech": ["AAPL", "MSFT", "GOOGL", "AMZN", "META", "NVDA", "TSLA", "AVGO", "ORCL", "CRM"],
    "semis": ["AMD", "INTC", "MU", "QCOM", "TXN", "ADI", "LRCX", "AMAT", "KLAC", "MRVL",
              "ON", "NXPI", "SMCI", "ARM", "TSM"],
    "software": ["ADBE", "NOW", "SNOW", "PLTR", "PANW", "CRWD", "ZS", "DDOG", "NET", "MDB",
                 "TEAM", "WDAY", "HUBS", "SHOP", "INTU", "SNPS", "CDNS", "FTNT", "OKTA", "TWLO"],
    "internet": ["NFLX", "UBER", "ABNB", "DASH", "PINS", "SNAP", "SPOT", "RBLX", "COIN", "HOOD",
                 "PYPL", "SQ", "EBAY", "ETSY", "ZM", "DKNG", "TTD", "ROKU"],
    "financials": ["JPM", "BAC", "WFC", "GS", "MS", "C", "SCHW", "BLK", "AXP", "V", "MA",
                   "COF", "DFS", "USB", "PNC", "KEY", "SOFI"],
    "healthcare": ["LLY", "UNH", "JNJ", "ABBV", "MRK", "PFE", "TMO", "ABT", "AMGN", "GILD",
                   "ISRG", "VRTX", "REGN", "MRNA", "BMY", "CVS", "HCA", "MDT", "SYK"],
    "consumer": ["WMT", "COST", "TGT", "HD", "LOW", "NKE", "SBUX", "MCD", "CMG", "LULU",
                 "TJX", "ROST", "DG", "DLTR", "KO", "PEP", "PG", "CL", "MDLZ", "EL"],
    "industrials": ["CAT", "DE", "BA", "GE", "HON", "MMM", "LMT", "RTX", "NOC", "UNP",
                    "UPS", "FDX", "ETN", "EMR", "PH", "URI", "PWR", "CMI"],
    "energy": ["XOM", "CVX", "COP", "SLB", "EOG", "OXY", "PSX", "VLO", "MPC", "DVN",
               "HAL", "FANG", "HES", "KMI", "WMB"],
    "materials": ["LIN", "APD", "SHW", "FCX", "NEM", "NUE", "STLD", "DOW", "ALB", "CF"],
    "autos-evs": ["GM", "F", "RIVN", "LCID", "NIO"],
    "airlines-travel": ["DAL", "UAL", "AAL", "LUV", "CCL", "RCL", "NCLH", "MAR", "HLT", "EXPE"],
    "telecom-media": ["T", "VZ", "TMUS", "DIS", "CMCSA", "WBD", "PARA", "LYV"],
    "utilities-reits": ["NEE", "DUK", "SO", "AMT", "PLD", "SPG", "O", "VICI"],
}


def sector_of(symbol: str) -> str:
    for sector, symbols in SECTOR_MAP.items():
        if symbol in symbols:
            return sector
    return "other"


def base_universe() -> list[str]:
    seen: dict[str, None] = {}
    for symbols in SECTOR_MAP.values():
        for s in symbols:
            seen[s] = None
    return list(seen)


def build_universe(params: dict) -> list[str]:
    symbols = set(base_universe())
    symbols.update(s.strip().upper() for s in params.get("universe_extra", []) if s.strip())
    symbols -= {s.strip().upper() for s in params.get("universe_exclude", []) if s.strip()}
    return sorted(symbols)
