"""Entry signals use enough completed candles; exits keep their own K-line window."""

from tests.live_test_support import DAY_MS, check_entries, cli, completed_bars, live, market, patch, unittest
from trading_strategy.live.engine import entries


COINS = [{"name": "BTC", "symbol": "BTCUSDT"}]
LONG = {"direction": "long", "score": 4, "sl": 95.0, "tp": 110.0, "reason": "TREND_BUY"}
SHORT = {"direction": "short", "score": -4, "sl": 105.0, "tp": 90.0, "reason": "TREND_SELL"}


class LiveEntryKlinesTest(unittest.TestCase):
    def setUp(self):
        old_mode, old_strategy = live.config.MODE, dict(live.config.STRATEGY)
        self.addCleanup(lambda: (live.config.STRATEGY.clear(), live.config.STRATEGY.update(old_strategy)))
        self.addCleanup(live.config.set_mode, old_mode)
        live.config.set_mode("paper")
        live.config.STRATEGY.update(
            {
                "timeframe": "1d", "paper_execution_enabled": True, "signal_observation_enabled": False,
                "derivatives_monitor_enabled": False, "max_positions": 2, "min_score": 3,
            }
        )

    def _check(self, bars, *, signal=LONG, price=100.0, mode="paper", state=None):
        live.config.set_mode(mode)
        state = state if state is not None else {"balance": 1000.0, "positions": [], "history": []}
        module = "trading_strategy.live.engine.entries."
        with (
            patch(module + "get_klines", side_effect=lambda symbol, limit: bars[-limit:]) as get_klines,
            patch(module + "get_current_prices", return_value={"BTC": price}),
            patch(module + "get_btc_direction", return_value="neutral"),
            patch(module + "record_trade_event"),
            patch(module + "record_l2_observation", return_value=None),
            patch(module + "evaluate_microstructure_guard", return_value={"allowed": True}),
            patch(module + "generate_signal", return_value=signal) as generate_signal,
            patch(module + "place_hl_order", return_value={"status": "error", "message": "x"}) as place_order,
        ):
            summary = check_entries(state, COINS)
        self.place_order = place_order
        self.window = generate_signal.call_args.args[0] if generate_signal.called else None
        return state, summary, get_klines

    def test_signal_window_is_long_enough_and_excludes_forming_bar(self):
        bars = completed_bars(200, forming={"close": 500.0, "high": 500.0})
        for mode in ("paper", "live"):
            with self.subTest(mode=mode):
                self._check(bars, mode=mode)
                self.assertEqual(self.window, bars[-151:-1])

    def test_live_ignores_forming_bars_left_in_shared_cache(self):
        bars = completed_bars(200, forming={"close": 500.0})
        state = {"balance": 1000.0, "positions": [], "history": [], "_data_cache": {"BTC": bars[-60:]}}
        self._check(bars, mode="live", state=state)
        self.assertEqual(self.window, bars[-151:-1])

    def test_too_few_completed_bars_blocks_instead_of_disabling_filters(self):
        _, summary, _ = self._check(completed_bars(60, forming={}))
        self.assertIsNone(self.window)
        self.assertEqual(summary["top_blockers"], [{"reason": "insufficient_klines", "count": 1}])
        self._check(completed_bars(61, forming={}))
        self.assertEqual(len(self.window), 61)

    def test_price_position_filter_is_active_on_entry_window(self):
        from trading_strategy.strategies.trend import generate_raw_trend_candidate

        bars = completed_bars(200, forming={})
        for index, bar in enumerate(bars):
            close = 100.0 + index
            bar.update(open=close - 1, high=close + 1, low=close - 2, close=close)
        self._check(bars)
        candidate = generate_raw_trend_candidate(self.window, min_score=0)
        self.assertGreater(candidate["price_position_60"], 0.85)
        self.assertGreater(candidate["roc60"], 0)

    def test_price_already_through_stop_is_skipped(self):
        for signal, price in ((LONG, 95.0), (LONG, 90.0), (SHORT, 105.0), (SHORT, 110.0)):
            for mode in ("paper", "live"):
                with self.subTest(direction=signal["direction"], price=price, mode=mode):
                    state, summary, _ = self._check(completed_bars(), signal=signal, price=price, mode=mode)
                    self.assertEqual(state["positions"], [])
                    self.place_order.assert_not_called()
                    self.assertEqual(summary["top_blockers"], [{"reason": "price_beyond_stop", "count": 1}])

    def test_price_near_stop_does_not_inflate_size(self):
        at_close, _, _ = self._check(completed_bars(), price=100.0)
        near_stop, _, _ = self._check(completed_bars(), price=95.5)
        self.assertGreater(at_close["positions"][0]["size"], 0)
        self.assertLessEqual(near_stop["positions"][0]["size"], at_close["positions"][0]["size"])

    def test_paper_position_age_still_starts_at_the_entry_bar(self):
        bars = completed_bars(200, forming={})
        state, _, _ = self._check(bars)
        self.assertEqual(state["positions"][0]["entry_bar_time"], bars[-1]["time"])

    def test_completed_klines_drops_forming_and_untimed_bars(self):
        bars = completed_bars(2, forming={})
        self.assertEqual(market.completed_klines([{"close": 1.0}, *bars]), bars[:-1])
        self.assertEqual(market.completed_klines(None), [])
        with patch("trading_strategy.live.market.time.time", return_value=(bars[-1]["time"] + DAY_MS) / 1000):
            self.assertEqual(market.completed_klines(bars), bars)

    def test_btc_filter_ignores_forming_bar(self):
        bars = completed_bars(29, forming={"close": 200.0})
        with patch("trading_strategy.live.market.get_klines", return_value=bars):
            self.assertEqual(market.get_btc_direction(), "neutral")

    def test_observation_outcome_waits_for_completed_bar(self):
        live.config.STRATEGY["signal_observation_enabled"] = True
        bars = completed_bars(3, forming={"close": 130.0})

        def pending(anchor):
            return {
                "coin": "BTC", "direction": "long", "entry_bar_time": anchor["time"], "entry_close": 100.0,
                "horizons": [1], "completed_horizons": [],
            }

        state = {"_signal_observations_pending": [pending(bars[-2])], "_data_cache": {"BTC": bars}}
        self.assertEqual(cli.advance_paper_signal_observations(state, COINS), [])
        state["_signal_observations_pending"] = [pending(bars[-3])]
        self.assertEqual(len(cli.advance_paper_signal_observations(state, COINS)), 1)

    def test_entry_window_constant_covers_filters(self):
        self.assertGreater(entries.ENTRY_KLINE_BARS, entries._min_entry_bars())


if __name__ == "__main__":
    unittest.main()
