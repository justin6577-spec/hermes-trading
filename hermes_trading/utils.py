"""
Hermes Trading Bot - Utilities.
"""

import os
import json
import logging
from datetime import datetime, timezone

log = logging.getLogger("hermes.utils")


def format_usd(value: float) -> str:
    """Format a USD value for display."""
    if value >= 1000:
        return f"${value:,.2f}"
    return f"${value:.4f}"


def format_pct(value: float) -> str:
    """Format a percentage for display."""
    return f"{value:+.2f}%"


def now_utc() -> str:
    """Get current UTC timestamp as ISO string."""
    return datetime.now(timezone.utc).isoformat()


def safe_float(value, default=0.0) -> float:
    """Safely convert to float."""
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def load_state_file(path: str) -> dict:
    """Load a JSON state file, returning empty dict if not found."""
    if os.path.exists(path):
        with open(path, "r") as f:
            return json.load(f)
    return {}


def save_state_file(path: str, data: dict):
    """Save data to a JSON state file."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        json.dump(data, f, indent=2, default=str)
