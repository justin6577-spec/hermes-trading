"""
Hermes Trading Bot - Adapters for data sources.
"""

import logging
import aiohttp

log = logging.getLogger("hermes.adapters")


async def fetch_market_data(session: aiohttp.ClientSession, symbol: str) -> dict:
    """Fetch current market data from CoinGecko (free, no API key)."""
    coin_map = {"BTC": "bitcoin", "ETH": "ethereum", "SOL": "solana"}
    base = symbol.split("/")[0]
    coin_id = coin_map.get(base, base.lower())

    url = f"https://api.coingecko.com/api/v3/simple/price"
    params = {"ids": coin_id, "vs_currencies": "usd", "include_24hr_change": "true"}

    async with session.get(url, params=params, timeout=aiohttp.ClientTimeout(total=10)) as resp:
        if resp.status == 200:
            data = await resp.json()
            return data.get(coin_id, {})
    return {}


async def fetch_news_sentiment(session: aiohttp.ClientSession, symbol: str) -> dict:
    """
    Fetch news sentiment from free sources.
    Returns a sentiment score from -1 (bearish) to +1 (bullish).
    """
    base = symbol.split("/")[0]

    # Try CryptoPanic free API
    try:
        url = "https://cryptopanic.com/api/v1/posts/"
        params = {
            "currencies": base,
            "public": "true",
            "kind": "news",
        }
        async with session.get(url, params=params, timeout=aiohttp.ClientTimeout(total=10)) as resp:
            if resp.status == 200:
                data = await resp.json()
                results = data.get("results", [])
                if results:
                    # Simple sentiment: count positive vs negative keywords
                    positive_words = ["bullish", "surge", "pump", "moon", "buy", "long", "up"]
                    negative_words = ["bearish", "dump", "crash", "sell", "short", "down", "fear"]

                    pos_count = 0
                    neg_count = 0
                    for r in results[:10]:
                        title = r.get("title", "").lower()
                        if any(w in title for w in positive_words):
                            pos_count += 1
                        if any(w in title for w in negative_words):
                            neg_count += 1

                    total = pos_count + neg_count
                    if total > 0:
                        sentiment = (pos_count - neg_count) / total
                        return {"score": sentiment, "positive": pos_count, "negative": neg_count, "total": len(results)}
    except Exception as e:
        log.debug(f"News sentiment fetch failed: {e}")

    return {"score": 0, "positive": 0, "negative": 0, "total": 0}
