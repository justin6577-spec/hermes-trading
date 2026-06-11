"""
Hermes Trading Bot - Database models (peewee ORM).
"""

import os
from datetime import datetime, timezone
from peewee import (
    Model,
    SqliteDatabase,
    CharField,
    FloatField,
    DateTimeField,
    IntegerField,
    BooleanField,
    TextField,
)

DB_PATH = os.getenv("DB_PATH", "/app/state/hermes.db")
db = SqliteDatabase(DB_PATH)


class BaseModel(Model):
    class Meta:
        database = db


class Trade(BaseModel):
    symbol = CharField()
    side = CharField()  # buy / sell
    amount = FloatField()
    price = FloatField()
    total_usd = FloatField()
    fee = FloatField(default=0)
    order_id = CharField(null=True)
    status = CharField(default="filled")  # filled, pending, cancelled, error
    paper_trade = BooleanField(default=False)
    created_at = DateTimeField(default=lambda: datetime.now(timezone.utc))
    notes = TextField(null=True)


class Signal(BaseModel):
    symbol = CharField()
    recommendation = CharField()  # BUY, SELL, HOLD
    score = FloatField()
    price_at_signal = FloatField()
    rsi = FloatField(null=True)
    macd_histogram = FloatField(null=True)
    executed = BooleanField(default=False)
    created_at = DateTimeField(default=lambda: datetime.now(timezone.utc))


class Balance(BaseModel):
    currency = CharField()
    free = FloatField()
    used = FloatField()
    total = FloatField()
    usd_value = FloatField(null=True)
    fetched_at = DateTimeField(default=lambda: datetime.now(timezone.utc))


def init_db():
    """Initialize database tables."""
    db.connect(reuse_if_open=True)
    db.create_tables([Trade, Signal, Balance], safe=True)
    db.close()
