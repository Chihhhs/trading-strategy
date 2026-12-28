"""Paper positions run the strategy exits used in backtests; live stays unwired."""

import time
from datetime import datetime, timedelta

from tests.live_test_support import cli, live, market, patch, unittest, update_positions


DAY = 24 * 60 * 60 * 1000


def _bars(closes):
    last = int(time.time() * 1000) // DAY * DAY
    return [
        {"time": last - (len(closes) - 1 - i) * DAY, "open": c, "high": c + 1, "low": c - 1, "close": c, "volume": 1.0}
        for i, c in enumerate(closes)
    ]


# A decline that recovers, so EMA20 crosses above EMA50 only on the last bar.
REVERSAL_CLOSES = [100.0] * 50 + [95.0] * 9 + [170.0]


class PaperExitTest(unittest.TestCase):
    def setUp(self):
        old_mode, old_strategy = live.config.MODE, dict(live.config.STRATEGY)
        self.addCleanup(lambda: (live.config.STRATEGY.clear(), live.config.STRATEGY.update(old_strategy)))
        self.addCleanup(live.config.set_mode, old_mode)
        live.config.STRATEGY.update({"derivatives_crowding_exit_enabled": False, "signal_observation_enabled": False})

    def _state(self):
        return {
            "balance": 1000.0,
            "_perp_account_value": 1000.0,
            "positions": [
                {
                    "coin": "BTC", "direction": "short", "entry": 180.0, "size": 1.0, "sl": 200.0, "tp": None,
                    "initial_risk": 20.0, "sig": "TREND_SELL", "strategy_name": "trend",
                    "entry_time": time.strftime("%Y-%m-%dT%H:%M:%S"), "protection_status": "protected",
                }
            ],
            "history": [],
            "stats": {"total_trades": 0, "wins": 0, "losses": 0, "total_pnl": 0.0},
        }

    def _run(self, mode, klines):
        live.config.set_mode(mode)
        with (
            patch("trading_strategy.live.cli.load_state", return_value=self._state()),
            patch("trading_strategy.live.cli.save_state"),
            patch("trading_strategy.live.cli.print_report"),
            patch("trading_strategy.live.cli.load_coin_list", return_value=[{"name": "BTC", "symbol": "BTCUSDT"}]),
            patch("trading_strategy.live.cli.get_current_prices", return_value={"BTC": 170.0}),
            patch("trading_strategy.live.cli.get_klines", return_value=klines) as get_klines,
            patch("trading_strategy.live.cli.check_entries", return_value={"top_blockers": []}),
            patch("trading_strategy.live.cli.sync_state_with_hl_balance", side_effect=lambda s: {**s, "_reconciled_at": "x"}),
            patch("trading_strategy.live.cli.ensure_position_protection", return_value={"unprotected_positions_count": 0}),
            patch("trading_strategy.live.engine.positions.close_hl_position") as close,
        ):
            return cli.run_once(), get_klines, close

    def test_paper_closes_on_trend_reversal(self):
        state, _, _ = self._run("paper", _bars(REVERSAL_CLOSES))
        self.assertEqual(state["positions"], [])
        self.assertEqual(state["history"][0]["exit_reason"], "REVERSAL")
        self.assertEqual(state["history"][0]["pnl"], 10.0)

    def test_paper_ignores_stale_offline_bars(self):
        stale = [{**bar, "time": bar["time"] - 5 * DAY} for bar in _bars(REVERSAL_CLOSES)]
        state, _, _ = self._run("paper", stale)
        self.assertEqual(len(state["positions"]), 1)

    def test_live_strategy_exits_remain_unwired(self):
        state, get_klines, close = self._run("live", _bars(REVERSAL_CLOSES))
        get_klines.assert_not_called()
        close.assert_not_called()
        self.assertEqual(len(state["positions"]), 1)

    def _paper_position(self, direction="long", **fields):
        sl = 90.0 if direction == "long" else 110.0
        return {
            "coin": "BTC", "direction": direction, "entry": 100.0, "size": 1.0, "sl": sl, "tp": None,
            "initial_risk": 10.0, "sl_stage": 0, "sig": "TREND_BUY", "strategy_name": "trend",
            "entry_time": datetime.now().isoformat(), **fields,
        }

    def _step(self, position, *prices):
        live.config.set_mode("paper")
        state = {"balance": 1000.0, "positions": [position], "history": []}
        for price in prices:
            update_positions(state, {"BTC": price}, {})
        return state

    def test_paper_stop_advances_through_stages_and_never_loosens(self):
        for direction, sign in (("long", 1), ("short", -1)):
            pos = self._paper_position(direction)
            for move, expected_sl, stage in ((9, -10, 0), (10, 0, 1), (15, 5, 2), (6, 5, 2)):
                state = self._step(pos, 100.0 + sign * move)
                self.assertEqual(state["positions"], [pos])
                self.assertEqual((pos["sl"], pos["sl_stage"]), (100.0 + sign * expected_sl, stage))

    def test_paper_closes_at_advanced_stop(self):
        state = self._step(self._paper_position(), 110.0, 99.0)
        self.assertEqual(state["positions"], [])
        self.assertEqual(state["history"][0]["exit_reason"], "SL")

    def test_paper_fixed_tpsl_stop_does_not_move(self):
        policy = {"name": "fixed_tpsl", "requires_tp": True, "requires_sl": True}
        pos = self._paper_position(tp=200.0, exit_policy=policy)
        self._step(pos, 150.0)
        self.assertEqual(pos["sl"], 90.0)

    def test_paper_closes_after_max_hold_days(self):
        days = live.config.STRATEGY["max_hold_days"]
        fresh = (datetime.now() - timedelta(days=days - 1)).isoformat()
        expired = (datetime.now() - timedelta(days=days + 1)).isoformat()
        self.assertEqual(self._step(self._paper_position(entry_time=fresh), 101.0)["history"], [])
        trade = self._step(self._paper_position(entry_time=expired), 101.0)["history"][0]
        self.assertEqual((trade["exit_reason"], trade["pnl"]), ("TIME", 1.0))
        trade = self._step(self._paper_position(entry_time=expired), 80.0)["history"][0]
        self.assertEqual(trade["exit_reason"], "SL")

    def test_paper_bar_age_follows_timestamps(self):
        from trading_strategy.live.engine.positions import _update_paper_bar_age

        bars = _bars([100.0] * 60)
        pos = {"entry_bar_time": bars[-4]["time"]}
        _update_paper_bar_age(pos, bars)
        self.assertEqual(pos["bars_since_entry"], 3)

    def test_funding_is_averaged_per_bar(self):
        bars = _bars([100.0, 101.0])
        rows = [(bars[0]["time"] + h * DAY // 24, rate) for h, rate in ((0, 0.1), (8, 0.2), (16, 0.6))]
        rows.append((bars[1]["time"], 0.5))
        context = {
            "funding_history": [{"time": t, "funding_rate": r} for t, r in rows],
            "funding_rate": 0.9,
            "basis_pct": 0.04,
        }
        with patch("trading_strategy.live.market.get_derivatives_context", return_value=context) as fetch:
            enriched = market.enrich_klines_with_derivatives_context("BTC", bars, lookback=31)
        self.assertAlmostEqual(enriched[0]["funding_rate"], 0.3)
        self.assertEqual(enriched[1]["funding_rate"], 0.5)
        self.assertEqual(enriched[1]["basis_pct"], 0.04)
        self.assertEqual(fetch.call_args.kwargs["lookback"], 31 * 24)


if __name__ == "__main__":
    unittest.main()
