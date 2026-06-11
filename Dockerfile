# Hermes Trading Bot
# Free crypto trading bot for Kraken (BTC, ETH, SOL)
# Uses technical analysis (EMA, RSI, MACD, Bollinger Bands) for signals

# Build: docker build -t hermes-trading .
# Run: docker run -e KRAKEN_API_KEY=xxx -e KRAKEN_SECRET=xxx hermes-trading

FROM docker.io/library/python:3.11-slim

WORKDIR /app

# Install system deps
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# Install uv (fast Python package manager)
RUN curl -LsSf https://astral.sh/uv/install.sh | sh

# Copy project files
COPY pyproject.toml README.md uv.lock* ./
COPY hermes_trading ./hermes_trading
COPY state ./state_seed

# Install Python dependencies
RUN uv sync

# Create state directory for persistent data
RUN mkdir -p /app/state

# Default: paper trading mode (safe)
ENV PAPER_TRADING=true
ENV LOG_LEVEL=INFO
ENV TICK_INTERVAL_SECONDS=60

# Run the bot
CMD ["uv", "run", "python", "-m", "hermes_trading"]
