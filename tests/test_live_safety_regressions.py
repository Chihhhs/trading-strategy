"""Regression tests for live-safety defects: each one silently disabled a safeguard."""

from datetime import datetime, timedelta

from tests.live_test_support import account, live, orders, patch, sync_state_with_exchange_positions, unittest
from trading_strategy.shared.risk import check_circuit_breaker, is_cooldown
from trading_strategy.shared.trade_history import apply_closed_trade


CIRCUIT = {"max_daily_loss_pct": 15.0, "max_consecutive_losses": 3, "cooldown_hours": 24}
SL_ONLY = {"name": "trend_sl_only", "requires_tp": False, "requires_sl": True, "protection_event_prefix": "sl"}


def _exchange(coin="ETH", szi="1.0", entry="100.0"):
    return {"assetPositions": [{"position": {"coin": coin, "entryPx": entry, "szi": szi}}]}


def _position(**fields):
    return {"coin": "ETH", "direction": "long", "entry": 100.0, "size": 1.0, "sl": 90.0,
            "sig": "TREND_BUY", "exit_policy": dict(SL_ONLY), **fields}


class ClosedTradeRiskTest(unittest.TestCase):
    def test_closed_trade_without_exit_time_feeds_cooldown_and_daily_loss(self):
        state = {"balance": 1000.0, "history": []}
        apply_closed_trade(state, _position(size=20.0), 90.0, "SL")
        self.assertTrue(state["history"][0]["exit_time"])
        self.assertTrue(is_cooldown(state, "ETH", CIRCUIT))
        self.assertEqual(check_circuit_breaker(state, CIRCUIT), (False, "daily_loss"))

    def test_simulated_unknown_exit_time_stays_empty(self):
        trade = apply_closed_trade({"balance": 1.0}, _position(), 90.0, "SL", exit_time="")
        self.assertEqual(trade["exit_time"], "")

    def test_consecutive_losses_is_a_streak(self):
        when = (datetime.now() - timedelta(days=1)).isoformat()
        history = [{"pnl": pnl, "exit_time": when} for pnl in (-1, -1, 1, -1, -1)]
        state = {"balance": 1000.0, "history": history}
        self.assertTrue(check_circuit_breaker(state, CIRCUIT)[0])
        history.append({"pnl": -1, "exit_time": when})
        self.assertEqual(check_circuit_breaker(state, CIRCUIT), (False, "consecutive_losses"))


@patch("trading_strategy.live.engine.reconcile.record_trade_event")
class ReconcileSafetyTest(unittest.TestCase):
    def setUp(self):
        self.addCleanup(live.config.set_mode, live.config.MODE)
        live.config.set_mode("live")

    def test_failed_exchange_read_never_closes_tracked_positions(self, _event):
        for perp, open_orders in ((None, []), (_exchange(), None)):
            state = {"positions": [_position()], "history": []}
            with (
                patch("trading_strategy.live.engine.reconcile.get_hl_perp_user_state", return_value=None),
                patch("trading_strategy.live.engine.reconcile.get_hl_frontend_open_orders", return_value=None),
                self.assertRaises(RuntimeError),
            ):
                sync_state_with_exchange_positions(state, perp, open_orders)
            self.assertEqual(len(state["positions"]), 1)
            self.assertEqual(state["history"], [])

    def test_stop_market_order_type_is_recognized_as_sl(self, _event):
        state = sync_state_with_exchange_positions(
            {"positions": [_position(sl=None)]},
            _exchange(),
            [{"oid": 1, "coin": "ETH", "reduceOnly": True, "orderType": "Stop Market", "triggerPx": "88.0"}],
        )
        self.assertEqual(state["positions"][0]["sl_order"]["oid"], 1)

    def test_reduce_only_limit_or_take_profit_is_not_mistaken_for_sl(self, _event):
        for order in (
            {"orderType": "Limit", "triggerPx": "0.0", "limitPx": "120"},
            {"orderType": "Take Profit Market", "triggerPx": "120.0"},
        ):
            state = sync_state_with_exchange_positions(
                {"positions": [_position()]}, _exchange(), [{"oid": 1, "coin": "ETH", "reduceOnly": True, **order}]
            )
            self.assertIsNone(state["positions"][0].get("sl_order"))
            self.assertEqual(state["_orphan_orders"], [])

    def test_reversed_exchange_position_is_adopted_instead_of_keeping_old_side(self, _event):
        state = sync_state_with_exchange_positions({"positions": [_position()]}, _exchange(szi="-2.0"), [])
        self.assertEqual([pos["direction"] for pos in state["positions"]], ["short"])
        self.assertEqual(state["positions"][0]["size"], 2.0)
        self.assertEqual(state["history"][0]["direction"], "long")

    def test_close_pending_is_cleared_when_position_is_still_open(self, event):
        state = sync_state_with_exchange_positions(
            {"positions": [_position(close_pending=True, pending_exit_reason="TIME")]}, _exchange(szi="0.4"), []
        )
        self.assertNotIn("close_pending", state["positions"][0])
        self.assertIn("position_close_incomplete", [call.args[0] for call in event.call_args_list])


class OrderResponseTest(unittest.TestCase):
    def test_order_status_response_is_unwrapped(self):
        for status, expected in (("filled", "filled"), ("open", "open"), ("marginCanceled", "canceled")):
            response = {"status": "order", "order": {"order": {"oid": 1}, "status": status}}
            self.assertEqual(orders.classify_verified_order(response)["verify_status"], expected)

    def test_fill_price_and_size_come_from_the_exchange(self):
        summary = orders.summarize_single_order_status({"filled": {"oid": 1, "avgPx": "99.5", "totalSz": "0.3"}})
        self.assertEqual((summary["avg_price"], summary["filled_size"]), (99.5, 0.3))

    def test_open_orders_read_failure_is_not_an_empty_list(self):
        with (
            patch("trading_strategy.live.account.get_hl_account_address", return_value="0x0"),
            patch("trading_strategy.live.account.get_hl_info_client") as client,
        ):
            client.return_value.frontend_open_orders.side_effect = OSError("offline")
            self.assertIsNone(account.get_hl_frontend_open_orders())


if __name__ == "__main__":
    unittest.main()
