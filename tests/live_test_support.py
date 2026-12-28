import os
import sys
import tempfile
import time
import unittest
from unittest.mock import patch


ROOT = os.path.dirname(os.path.dirname(__file__))
SRC = os.path.join(ROOT, "src")
if SRC not in sys.path:
    sys.path.insert(0, SRC)

from trading_strategy import live
from trading_strategy.hyperliquid import choose_limit_price
from trading_strategy.live import account, cli, config, io, market, orders
from trading_strategy.live.engine import helpers
from trading_strategy.live.engine.entries import check_entries
from trading_strategy.live.engine.positions import update_positions
from trading_strategy.live.engine.protection import cancel_orphan_orders, ensure_position_protection
from trading_strategy.live.engine.reconcile import sync_state_with_exchange_positions


TEST_TRADE_HISTORY_DIR = tempfile.mkdtemp(prefix="trading_strategy_test_events_")
config.TRADE_HISTORY_DIR = TEST_TRADE_HISTORY_DIR

DAY_MS = 24 * 60 * 60 * 1000


def completed_bars(count=61, close=100.0, forming=None):
    """Daily bars ending with yesterday's, plus today's unfinished one when given."""
    today = int(time.time() * 1000) // DAY_MS * DAY_MS
    bars = [
        {
            "time": today - (count - index) * DAY_MS,
            "open": close, "high": close + 0.5, "low": close - 0.5, "close": close, "volume": 1.0,
        }
        for index in range(count)
    ]
    return bars + [{**bars[-1], "time": today, **forming}] if forming is not None else bars


__all__ = [
    "DAY_MS",
    "account",
    "cancel_orphan_orders",
    "check_entries",
    "choose_limit_price",
    "cli",
    "completed_bars",
    "config",
    "ensure_position_protection",
    "helpers",
    "io",
    "live",
    "market",
    "orders",
    "os",
    "patch",
    "sync_state_with_exchange_positions",
    "TEST_TRADE_HISTORY_DIR",
    "tempfile",
    "unittest",
    "update_positions",
]
