"""
Hermes Trading Bot - Core Engine
Supports BTC, ETH, SOL on Kraken exchange via ccxt.
Features: technical analysis, news sentiment, risk management, paper trading mode.
"""

import os
import sys
import time
import json
import logging
import asyncio
from datetime import datetime, timezone
from typing import Optional

import ccxt.async_support as ccxt
import pandas as pd
import numpy as np
import yaml
import aiohttp
from rich.console import Console
from rich.logging import RichHandler

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
console = Console()
logging.basicConfig(
    level=logging.INFO,
    format="%(message)s",
    datefmt="[%X]",
    handlers=[RichHandler(console=console, rich_tracebacks=True)],
)
log = logging.getLogger("hermes")

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

def load_config() -> dict:
    """Load configuration from environment variables."""
    # Support both old and new env var names
    return {
        "exchange": os.getenv("EXCHANGE", "kraken"),
        "symbol": os.getenv("TRADING_ASSET") or os.getenv("SYMBOL", "BTC/USD"),
        "timeframe": os.getenv("TIMEFRAME", "1h"),
        "lookback": int(os.getenv("LOOKBACK", "100")),
        "ema_fast": int(os.getenv("EMA_FAST", "12")),
        "ema_slow": int(os.getenv("EMA_SLOW", "26")),
        "rsi_period": int(os.getenv("RSI_PERIOD", "14")),
        "rsi_overbought": float(os.getenv("RSI_OVERBOUGHT", "70")),
        "rsi_oversold": float(os.getenv("RSI_OVERSOLD", "30")),
        "macd_signal": int(os.getenv("MACD_SIGNAL", "9")),
        "trade_amount_usd": float(os.getenv("TRADE_USDT") or os.getenv("TRADE_AMOUNT_USD", "0")),
        "paper_trading": os.getenv("LIVE_TRADING", "false").lower() != "true",
        "news_enabled": os.getenv("NEWS_ENABLED", "false").lower() == "true",
        "news_api_key": os.getenv("NEWS_API_KEY", ""),
        "kraken_api_key": os.getenv("KRAKEN_API_KEY", ""),
        "kraken_secret": os.getenv("KRAKEN_API_SECRET") or os.getenv("KRAKEN_SECRET", ""),
        "kraken_passphrase": os.getenv("KRAKEN_PASSPHRASE", ""),
        "telegram_token": os.getenv("TELEGRAM_BOT_TOKEN", ""),
        "telegram_chat_id": os.getenv("TELEGRAM_CHAT_ID", ""),
        "state_dir": os.getenv("STATE_DIR", "/app/state"),
        "log_level": os.getenv("LOG_LEVEL", "INFO"),
    }


# ---------------------------------------------------------------------------
# Technical Analysis
# ---------------------------------------------------------------------------

def compute_ema(series: pd.Series, period: int) -> pd.Series:
    return series.ewm(span=period, adjust=False).mean()


def compute_rsi(series: pd.Series, period: int = 14) -> pd.Series:
    delta = series.diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    avg_gain = gain.ewm(span=period, adjust=False).mean()
    avg_loss = loss.ewm(span=period, adjust=False).mean()
    rs = avg_gain / avg_loss.replace(0, np.nan)
    return 100 - (100 / (1 + rs))


def compute_macd(series: pd.Series, fast: int = 12, slow: int = 26, signal: int = 9):
    ema_fast = compute_ema(series, fast)
    ema_slow = compute_ema(series, slow)
    macd_line = ema_fast - ema_slow
    signal_line = compute_ema(macd_line, signal)
    histogram = macd_line - signal_line
    return macd_line, signal_line, histogram


def compute_bollinger(series: pd.Series, period: int = 20, std_dev: float = 2.0):
    sma = series.rolling(window=period).mean()
    std = series.rolling(window=period).std()
    upper = sma + (std * std_dev)
    lower = sma - (std * std_dev)
    return upper, sma, lower


def analyze(df: pd.DataFrame) -> dict:
    """Run full technical analysis on OHLCV dataframe."""
    close = df["close"]

    ema_fast = compute_ema(close, 12)
    ema_slow = compute_ema(close, 26)
    rsi = compute_rsi(close, 14)
    macd_line, signal_line, histogram = compute_macd(close)
    bb_upper, bb_mid, bb_lower = compute_bollinger(close)

    latest = df.index[-1]
    price = close.iloc[-1]

    # Signals
    signals = []

    # EMA crossover
    if ema_fast.iloc[-1] > ema_slow.iloc[-1] and ema_fast.iloc[-2] <= ema_slow.iloc[-2]:
        signals.append(("EMA_BULLISH_CROSS", 2))
    elif ema_fast.iloc[-1] < ema_slow.iloc[-1] and ema_fast.iloc[-2] >= ema_slow.iloc[-2]:
        signals.append(("EMA_BEARISH_CROSS", -2))

    # RSI
    rsi_val = rsi.iloc[-1]
    if rsi_val < 30:
        signals.append(("RSI_OVERSOLD", 1))
    elif rsi_val > 70:
        signals.append(("RSI_OVERBOUGHT", -1))

    # MACD
    if histogram.iloc[-1] > 0 and histogram.iloc[-2] <= 0:
        signals.append(("MACD_BULLISH", 2))
    elif histogram.iloc[-1] < 0 and histogram.iloc[-2] >= 0:
        signals.append(("MACD_BEARISH", -2))

    # Bollinger Bands
    if price < bb_lower.iloc[-1]:
        signals.append(("BB_OVERSOLD", 1))
    elif price > bb_upper.iloc[-1]:
        signals.append(("BB_OVERBOUGHT", -1))

    # Aggregate score
    score = sum(s[1] for s in signals)

    return {
        "timestamp": str(latest),
        "price": price,
        "ema_fast": ema_fast.iloc[-1],
        "ema_slow": ema_slow.iloc[-1],
        "rsi": rsi_val,
        "macd_histogram": histogram.iloc[-1],
        "bb_upper": bb_upper.iloc[-1],
        "bb_lower": bb_lower.iloc[-1],
        "signals": signals,
        "score": score,
        "recommendation": "BUY" if score >= 2 else ("SELL" if score <= -2 else "HOLD"),
    }


# ---------------------------------------------------------------------------
# News Adapter (FREE alternatives - no API key needed)
# ---------------------------------------------------------------------------

async def fetch_news_free(session: aiohttp.ClientSession, symbol: str) -> list:
    """
    Fetch crypto news from FREE sources that don't require API keys.
    Falls back gracefully if sources are unavailable.
    """
    news_items = []
    base_currency = symbol.split("/")[0] if "/" in symbol else symbol

    # Try multiple free sources
    sources_to_try = [
        _fetch_from_coingecko,
        _fetch_from_cryptopanic_free,
    ]

    for fetcher in sources_to_try:
        try:
            items = await fetcher(session, base_currency)
            if items:
                news_items.extend(items)
                break  # Got data, stop trying
        except Exception as e:
            log.debug(f"News source {fetcher.__name__} failed: {e}")
            continue

    return news_items


async def _fetch_from_coingecko(session: aiohttp.ClientSession, coin: str) -> list:
    """Fetch recent news from CoinGecko (free, no API key)."""
    coin_map = {"BTC": "bitcoin", "ETH": "ethereum", "SOL": "solana"}
    coin_id = coin_map.get(coin, coin.lower())
    url = f"https://api.coingecko.com/api/v3/coins/{coin_id}"
    async with session.get(url, timeout=aiohttp.ClientTimeout(total=10)) as resp:
        if resp.status == 200:
            data = await resp.json()
            # CoinGecko doesn't have a free news endpoint, but we can get sentiment
            sentiment = data.get("sentiment_votes_up_percentage", 50)
            return [{"source": "coingecko", "sentiment": sentiment, "title": f"{coin} community sentiment"}]
    return []


async def _fetch_from_cryptopanic_free(session: aiohttp.ClientSession, coin: str) -> list:
    """Fetch news from CryptoPanic (free tier, no API key required for read)."""
    url = f"https://cryptopanic.com/news/{coin.lower()}/"
    # CryptoPanic has a free RSS/JSON feed
    async with session.get(
        f"https://cryptopanic.com/api/v1/posts/?auth_token=&currencies={coin}&public=true&kind=news",
        timeout=aiohttp.ClientTimeout(total=10),
    ) as resp:
        if resp.status == 200:
            data = await resp.json()
            results = data.get("results", [])
            return [
                {"source": "cryptopanic", "title": r.get("title", ""), "url": r.get("url", "")}
                for r in results[:5]
            ]
    return []


# ---------------------------------------------------------------------------
# Exchange Interface
# ---------------------------------------------------------------------------

class TradingExchange:
    """Async wrapper around ccxt for Kraken."""

    def __init__(self, config: dict):
        self.config = config
        self.exchange: Optional[ccxt.Exchange] = None

    async def connect(self):
        exchange_id = self.config["exchange"]
        cls = getattr(ccxt, exchange_id)
        self.exchange = cls({
            "apiKey": self.config["kraken_api_key"],
            "secret": self.config["kraken_secret"],
            "enableRateLimit": True,
            "options": {"defaultType": "spot"},
        })
        log.info(f"Connected to {exchange_id}")

    async def fetch_ohlcv(self, symbol: str, timeframe: str, limit: int) -> pd.DataFrame:
        raw = await self.exchange.fetch_ohlcv(symbol, timeframe, limit=limit)
        df = pd.DataFrame(raw, columns=["timestamp", "open", "high", "low", "close", "volume"])
        df["timestamp"] = pd.to_datetime(df["timestamp"], unit="ms", utc=True)
        df.set_index("timestamp", inplace=True)
        return df

    async def fetch_balance(self) -> dict:
        return await self.exchange.fetch_balance()

    async def fetch_ticker(self, symbol: str) -> dict:
        return await self.exchange.fetch_ticker(symbol)

    async def create_market_order(self, symbol: str, side: str, amount: float):
        return await self.exchange.create_market_order(symbol, side, amount)

    async def create_limit_order(self, symbol: str, side: str, amount: float, price: float):
        return await self.exchange.create_limit_order(symbol, side, amount, price)

    async def close(self):
        if self.exchange:
            await self.exchange.close()


# ---------------------------------------------------------------------------
# Risk Management
# ---------------------------------------------------------------------------

class RiskManager:
    """Pre-trade risk checks."""

    def __init__(self, config: dict):
        self.config = config
        self.max_position_pct = float(os.getenv("MAX_POSITION_PCT", "10"))  # max % of portfolio per trade
        self.min_balance_usd = float(os.getenv("MIN_BALANCE_USD", "10"))  # minimum balance to trade
        self.daily_loss_limit = float(os.getenv("DAILY_LOSS_PCT", "5"))  # max daily loss %

    def can_trade(self, balance_usd: float, trade_amount_usd: float) -> tuple[bool, str]:
        """Check if we should proceed with a trade."""
        if balance_usd < self.min_balance_usd:
            return False, f"Balance ${balance_usd:.2f} below minimum ${self.min_balance_usd:.2f}"

        if trade_amount_usd <= 0:
            return False, "Trade amount is zero"

        if trade_amount_usd > balance_usd * (self.max_position_pct / 100):
            return False, f"Trade ${trade_amount_usd:.2f} exceeds {self.max_position_pct}% of portfolio"

        if trade_amount_usd > balance_usd:
            return False, f"Insufficient funds: need ${trade_amount_usd:.2f}, have ${balance_usd:.2f}"

        return True, "OK"

    def calculate_position_size(self, balance_usd: str, price: float, confidence: float = 1.0) -> float:
        """Calculate safe position size based on balance and confidence."""
        # Use a small percentage of balance, scaled by confidence
        trade_pct = min(self.max_position_pct / 100, 0.05)  # max 5% of portfolio
        amount_usd = float(balance_usd) * trade_pct * confidence
        # Round to a reasonable precision
        return round(amount_usd, 2)


# ---------------------------------------------------------------------------
# State Manager
# ---------------------------------------------------------------------------

class StateManager:
    """Simple JSON-based state persistence."""

    def __init__(self, state_dir: str):
        self.state_dir = state_dir
        os.makedirs(state_dir, exist_ok=True)
        self.state_file = os.path.join(state_dir, "bot_state.json")

    def load(self) -> dict:
        if os.path.exists(self.state_file):
            with open(self.state_file, "r") as f:
                return json.load(f)
        return {
            "positions": {},
            "daily_pnl": 0.0,
            "last_reset": str(datetime.now(timezone.utc).date()),
            "trade_count": 0,
            "win_count": 0,
            "loss_count": 0,
        }

    def save(self, state: dict):
        with open(self.state_file, "w") as f:
            json.dump(state, f, indent=2, default=str)

    def reset_daily_if_needed(self, state: dict) -> dict:
        today = str(datetime.now(timezone.utc).date())
        if state.get("last_reset") != today:
            state["daily_pnl"] = 0.0
            state["last_reset"] = today
        return state


# ---------------------------------------------------------------------------
# Trading Bot
# ---------------------------------------------------------------------------

class HermesBot:
    """Main trading bot orchestrator."""

    def __init__(self):
        self.config = load_config()
        self.exchange = TradingExchange(self.config)
        self.risk = RiskManager(self.config)
        self.state_mgr = StateManager(self.config["state_dir"])
        self.session: Optional[aiohttp.ClientSession] = None
        self._running = True

    async def start(self):
        log.info("=" * 60)
        log.info("  HERMES TRADING BOT v0.2.0")
        log.info(f"  Symbol: {self.config['symbol']}")
        log.info(f"  Exchange: {self.config['exchange']}")
        log.info(f"  Timeframe: {self.config['timeframe']}")
        log.info(f"  Paper Trading: {self.config['paper_trading']}")
        log.info("=" * 60)

        await self.exchange.connect()
        self.session = aiohttp.ClientSession()

        try:
            while self._running:
                await self._tick()
                # Sleep between analysis cycles
                sleep_seconds = int(os.getenv("TICK_INTERVAL_SECONDS", "60"))
                await asyncio.sleep(sleep_seconds)
        except KeyboardInterrupt:
            log.info("Shutting down...")
        finally:
            await self._cleanup()

    async def _tick(self):
        """Single analysis + potential trade cycle."""
        try:
            # 1. Fetch market data
            df = await self.exchange.fetch_ohlcv(
                self.config["symbol"], self.config["timeframe"], self.config["lookback"]
            )
            if len(df) < 30:
                log.warning(f"Insufficient data: {len(df)} candles")
                return

            # 2. Technical analysis
            analysis = analyze(df)
            log.info(
                f"[{self.config['symbol']}] Price: ${analysis['price']:.2f} | "
                f"RSI: {analysis['rsi']:.1f} | Score: {analysis['score']} | "
                f"Signal: {analysis['recommendation']}"
            )

            # 3. News sentiment (if enabled, non-blocking)
            news_score = 0
            if self.config["news_enabled"]:
                try:
                    news = await fetch_news_free(self.session, self.config["symbol"])
                    if news:
                        log.info(f"News: {len(news)} items fetched")
                except Exception as e:
                    log.debug(f"News fetch failed (non-fatal): {e}")

            # 4. Check balance
            if not self.config["paper_trading"]:
                balance = await self.exchange.fetch_balance()
                usd_balance = balance.get("total", {}).get("USD", 0)
                if usd_balance == 0:
                    # Try USD equivalent from other currencies
                    for currency in balance.get("total", {}):
                        if balance["total"][currency] > 0:
                            log.info(f"Available balance: {balance['total'][currency]} {currency}")
            else:
                usd_balance = float(os.getenv("PAPER_BALANCE", "10000"))
                log.info(f"[PAPER] Balance: ${usd_balance:.2f}")

            # 5. Execute if signal is strong
            if analysis["recommendation"] == "BUY":
                await self._execute_buy(analysis, df)
            elif analysis["recommendation"] == "SELL":
                await self._execute_sell(analysis, df)
            else:
                log.info("Signal: HOLD — no action taken")

        except ccxt.InsufficientFunds as e:
            log.error(f"Insufficient funds: {e}")
            log.error("  -> Check your Kraken account balance")
            log.error("  -> Set PAPER_TRADING=true to test without real money")
        except ccxt.AuthenticationError as e:
            log.error(f"Authentication failed: {e}")
            log.error("  -> Check KRAKEN_API_KEY and KRAKEN_SECRET env vars")
        except ccxt.NetworkError as e:
            log.warning(f"Network error (will retry): {e}")
        except Exception as e:
            log.error(f"Unexpected error: {e}", exc_info=True)

    async def _execute_buy(self, analysis: dict, df: pd.DataFrame):
        """Execute a buy order with proper risk checks."""
        price = analysis["price"]

        if self.config["paper_trading"]:
            balance = float(os.getenv("PAPER_BALANCE", "10000"))
            trade_usd = self.config["trade_amount_usd"]
            if trade_usd <= 0:
                trade_usd = balance * 0.05  # 5% of portfolio

            can_trade, reason = self.risk.can_trade(balance, trade_usd)
            if not can_trade:
                log.warning(f"[PAPER] Buy blocked: {reason}")
                return

            amount = trade_usd / price
            log.info(f"[PAPER] BUY {amount:.6f} {self.config['symbol']} @ ${price:.2f} = ${trade_usd:.2f}")
            return

        # Live trading
        balance = await self.exchange.fetch_balance()
        usd_balance = balance.get("total", {}).get("USD", 0)

        trade_usd = self.config["trade_amount_usd"]
        if trade_usd <= 0:
            trade_usd = usd_balance * 0.05

        can_trade, reason = self.risk.can_trade(usd_balance, trade_usd)
        if not can_trade:
            log.warning(f"Live buy blocked: {reason}")
            return

        amount = trade_usd / price
        log.info(f"LIVE BUY {amount:.6f} {self.config['symbol']} @ ${price:.2f}")

        try:
            order = await self.exchange.create_market_order(self.config["symbol"], "buy", amount)
            log.info(f"Order executed: {order['id']}")
        except ccxt.InsufficientFunds:
            log.error("Insufficient funds for buy order — reducing size and retrying")
            # Try with 50% of calculated amount
            amount_small = amount * 0.5
            try:
                order = await self.exchange.create_market_order(self.config["symbol"], "buy", amount_small)
                log.info(f"Reduced order executed: {order['id']}")
            except Exception as e2:
                log.error(f"Reduced order also failed: {e2}")

    async def _execute_sell(self, analysis: dict, df: pd.DataFrame):
        """Execute a sell order with proper risk checks."""
        price = analysis["price"]
        base_currency = self.config["symbol"].split("/")[0]

        if self.config["paper_trading"]:
            log.info(f"[PAPER] SELL signal for {self.config['symbol']} @ ${price:.2f}")
            return

        # Live trading - check if we actually hold the asset
        balance = await self.exchange.fetch_balance()
        available = balance.get("free", {}).get(base_currency, 0)

        if available <= 0:
            log.warning(f"No {base_currency} balance to sell")
            return

        log.info(f"LIVE SELL {available} {base_currency} @ ${price:.2f}")
        try:
            order = await self.exchange.create_market_order(self.config["symbol"], "sell", available)
            log.info(f"Order executed: {order['id']}")
        except Exception as e:
            log.error(f"Sell order failed: {e}")

    async def _cleanup(self):
        if self.session:
            await self.session.close()
        await self.exchange.close()


# ---------------------------------------------------------------------------
# Entry Point
# ---------------------------------------------------------------------------

async def main():
    bot = HermesBot()
    await bot.start()


if __name__ == "__main__":
    asyncio.run(main())
