from dataclasses import dataclass

@dataclass(frozen=True)
class Instrument:
    asset: str
    native: str
    reference: str
    kind: str
    cost_bps: float  # illustrative round trip; actual broker fees required
    duka: str = ""

ASSETS = {
    "BTC": Instrument("BTC","BTCUSDT","BTC-USD","crypto_spot",10),
    "ETH": Instrument("ETH","ETHUSDT","ETH-USD","crypto_spot",10),
    "NQ": Instrument("NQ","NQ","NQ=F","continuous_futures_proxy",4,"USATECHIDXUSD"),
    "SPX": Instrument("SPX","ES","ES=F","continuous_futures_proxy",4,"USA500IDXUSD"),
    "BRENT": Instrument("BRENT","ICE B","BZ=F","continuous_futures_proxy",8,"BRENTCMDUSD"),
    "XAU": Instrument("XAU","GC","GC=F","continuous_futures_proxy",6,"XAUUSD"),
    "XAG": Instrument("XAG","SI","SI=F","continuous_futures_proxy",10,"XAGUSD"),
}
FRAMES = {"5m":300,"15m":900,"30m":1800,"1h":3600,"4h":14400,"1d":86400,"1w":604800}
RESEARCH_FRAMES = ("1d","1h","4h","15m","5m","30m","1w")
MIN_BARS = 600
# Weekly crypto history cannot reach 600 weeks on younger venues. Shorter weekly
# history is diagnostic only; it cannot qualify a forward candidate.
def minimum_bars(frame): return 320 if frame == '1w' else MIN_BARS
MIN_TRADES = 25
MAX_BARS = 20000
MAX_TRIALS_PER_CELL = 72
MAX_CELLS = 7
MAX_HTTP_REQUESTS = 72
MAX_RESPONSE_BYTES = 16*1024*1024
MAX_SNAPSHOT_BYTES = 512*1024
MAX_STATE_BYTES = 96*1024*1024
MAX_GIT_BYTES = 768*1024*1024
GATE = {"dsr": .95,"pbo": .5,"forward_min_days":90,"forward_min_trades":30}
