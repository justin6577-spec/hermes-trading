# Hermes Trading Bot v0.2.0

Free crypto trading bot for Kraken exchange. Supports BTC, ETH, and SOL.

## What's New in v0.2.0

- FIXED: CryptoCompare news adapter 401 error (replaced with free CoinGecko + CryptoPanic sources)
- FIXED: Insufficient funds error (added balance check before every order)
- Added: Proper risk management (max position size, minimum balance)
- Added: Reduced-order retry on insufficient funds
- Added: Paper trading mode (default: enabled)
- Added: Rich logging with color output
- Added: SQLite state persistence via peewee

## Architecture

```
hermes_trading/
  __init__.py      - Package init
  __main__.py      - Entry point
  bot.py           - Main bot engine (analysis + trading)
  adapters.py      - Free news/sentiment adapters
  models.py        - Database models (peewee)
  utils.py         - Utility functions
```

## Configuration (Environment Variables)

| Variable | Default | Description |
|---|---|---|
| SYMBOL | BTC/USD | Trading pair |
| EXCHANGE | kraken | Exchange name |
| TIMEFRAME | 1h | Candle timeframe |
| KRAKEN_API_KEY | (empty) | Kraken API key |
| KRAKEN_SECRET | (empty) | Kraken API secret |
| PAPER_TRADING | true | Paper trading mode |
| TRADE_AMOUNT_USD | 0 | Fixed trade amount (0 = auto 5%) |
| NEWS_ENABLED | false | Enable news sentiment |
| TICK_INTERVAL_SECONDS | 60 | Seconds between analysis cycles |

## Deployment

Railway auto-detects the Dockerfile. Set env vars in Railway dashboard.

## Risk Management

- Max 5% of portfolio per trade
- Minimum $10 balance required to trade
- Automatic position sizing based on balance
- Automatic order size reduction on insufficient funds
